"""Acquire only allowlisted source files and the single previously used travel task; verify pinned Git blob IDs."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha1,sha256
import json
from pathlib import Path
import sys,urllib.request

HERE=Path(__file__).resolve().parent
SRC=HERE/'pinned'
EXP=HERE.parents[1]
CACHED=Path('/Users/wangxiangyuan/Documents/Codex/2026-11-30/zhe/work/v17-state-travel-public')
REV='e2c8d7af51ef48fbbea51bb2ce1fb859af36b423'
TASK='91-challenge_intl_gt7d_medical_fee'
DOM='state_bench/domains/travel/'
BASE='state_bench/'
allowed=['pyproject.toml']+[BASE+p for p in ['__init__.py','paths.py','schemas.py','domain.py','environment.py','env_loader.py','simulator.py','protocol.py','orchestrator.py','version.py','client.py','configs/eval_protocols/gpt54.json','agents/base.py','agents/state_bench.py','agents/loader.py','domains/__init__.py','scripts/run_task.py']]+[DOM+p for p in ['__init__.py','config.py','constants.py','environment.py','policies.py','policy_texts.py','schemas.py','simulator.py','tools.py','user_attributes.py','prompts/user_sim_base.md',f'tasks/{TASK}.json',f'task_envs/{TASK}.json']]
def digest(b):return sha256(b).hexdigest()

def main(fetch=False):
    tree=(CACHED/'tree.json').read_bytes()
    sources=json.loads((EXP/'scale_v17_dev/source_candidate/sources.json').read_bytes())
    assert digest(tree)==sources['tree']['sha256']
    entries=json.loads(tree);assert entries['sha']==REV
    files={f['path']:f for f in entries['tree']}
    def one(name):
        spec=files[name];path=SRC/name
        if not path.exists():
            if not fetch:raise FileNotFoundError(name)
            url=f'https://raw.githubusercontent.com/microsoft/STATE-Bench/{REV}/{name}'
            with urllib.request.urlopen(url,timeout=12) as r:raw=r.read()
            assert sha1(f'blob {len(raw)}\0'.encode()+raw).hexdigest()==spec['sha']
            path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(raw)
        raw=path.read_bytes();assert sha1(f'blob {len(raw)}\0'.encode()+raw).hexdigest()==spec['sha']
        return name,{'bytes':len(raw),'sha256':digest(raw),'git_blob':spec['sha']}
    with ThreadPoolExecutor(max_workers=10) as ex:manifest=dict(ex.map(one,allowed))
    out=(json.dumps({'fixed_commit':REV,'paths':manifest,'upstream_tree_sha256':digest(tree)},sort_keys=True,indent=2)+'\n').encode()
    lock=HERE/'sources.lock.json'
    if not lock.exists():lock.write_bytes(out)
    assert lock.read_bytes()==out
    print('Verified',len(manifest),'files from fixed revision',REV)
if __name__=='__main__':main('--fetch' in sys.argv)
