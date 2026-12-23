"""Replay the metadata-only v43 six-provider inventory; restrict remote reads to registered Support roles."""
from hashlib import sha256
from pathlib import Path
import gzip,importlib.util,json,re

HERE=Path(__file__).resolve().parent
BASE=HERE.parent
V44=BASE.parent/'scale_v44_dev'
CAP=BASE.parent/'scale_v43_dev'/'pool_capacity'
ARCHIVE_SHA='4570e5f5c1946601f2a5cd6eafed511561ef388eeb5b961732dca8428b232b6f'
CAP_LOCK='a5881613b5d05162ceb2fd37cee3a2c50f2aee87fdb2b09aa65fdb85ec26e9be'
BENCH='de36f6e74da992b18b877c437d936b7cb64a8105';STORE='f9b1e9411fcb554e76509a0e1bc8fe7f8b0e69d6'
KEYS=('repository','revision','path','blob','size')

def sha(b):return sha256(b).hexdigest()
def compact(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
def pretty(v):return (json.dumps(v,ensure_ascii=False,sort_keys=True,indent=2)+'\n').encode()
def store(file,b):
    file.parent.mkdir(exist_ok=True,parents=True)
    if file.exists():assert file.read_bytes()==b,file
    else:file.write_bytes(b)
def module(name,path,digest):
    assert sha(path.read_bytes())==digest
    spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m

def common():return module('tac_v44_common_projection',V44/'archive_view.py',ARCHIVE_SHA)

def prior_inventory():
    lock=(CAP/'delivery.lock.json').read_bytes();assert sha(lock)==CAP_LOCK
    hashes=json.loads(lock)['files'];tool=module('tac_v43_metadata_audit',CAP/'audit.py',hashes['audit.py']);tree=(CAP/'git_tree_metadata.json.gz').read_bytes();assert sha(tree)==hashes['git_tree_metadata.json.gz']
    _,_,protect,releases,names=tool.inputs();pack=json.loads(gzip.decompress(tree));assert pack['revision']==STORE
    ds={k:[{**e,'path':names[e['name_digest']]} for e in v] for k,v in pack['trees'].items()};assert all(tool.treehash(rs)==k for k,rs in ds.items())
    lookup={}
    for model,root in releases.items():
        treeid=tool.child(ds[root],'trajectories');submission=tool.PREF+model
        for e in ds[treeid]:
            match=re.fullmatch(r'traj_(.+)-image\.json\.gz',e['path'])
            if e['type']=='blob' and match and match[1] in protect and e['size']>0:
                key=f'evaluation/1.0.0/{submission}/trajectories/'+e['path'];lookup[key]={'blob':e['sha'],'size':e['size'],'task':match[1],'provider':tool.FAMILIES[model],'tree':treeid}
    return protect,lookup

def support_source(task,slot,src,allowed,lookup):
    assert slot in ('S1','S2','S3','S4') and task in allowed and all(allowed[task][slot][k]==src[k] for k in KEYS)
    bound=lookup[src['path']];assert src['source_role']==slot and src['provider']==bound['provider'] and src['submission']==src['path'].split('/')[2]
    assert bound['task']==task and bound['size']==src['size'] and bound['blob']==src['blob']
    assert src['revision']==STORE and src['repository']=='TheAgentCompany/experiments';return {k:src[k] for k in KEYS},bound

def prompt_source(task,src,allowed):
    assert task in allowed and all(allowed[task]['prompt'][k]==src[k] for k in KEYS)
    assert src['repository']=='TheAgentCompany/TheAgentCompany' and src['revision']==BENCH and src['path']==f'workspaces/tasks/{task}/task.md' and re.fullmatch('[0-9a-f]{40}',src['blob'])
    return {k:src[k] for k in KEYS}
