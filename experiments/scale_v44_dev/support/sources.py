"""Strict source custody for v44's registered S lane. No API for acquiring Q or evaluator artifacts."""
from hashlib import sha256
from pathlib import Path
import json,re

HERE=Path(__file__).resolve().parent
BASE=HERE.parent
PREVIOUS=BASE.parent/'scale_v43_dev'
V43='cb1b0bb6c1a8eb61e2ea8b44e459aa1ceacf78ebafc80c0a536efd01db94a3b4'
RESCUE='6376a4427b0ce51533dfb171342672561fb3587411a3217fe09b4de37d888d18'
CASE='pm-create-plane-issue'
SOURCE_KEYS=('path','revision','repository','size','blob')

def sha(b):return sha256(b).hexdigest()
def compact(x):return json.dumps(x,ensure_ascii=False,separators=(',',':'),sort_keys=True).encode()
def pretty(x):return (json.dumps(x,ensure_ascii=False,indent=2,sort_keys=True)+'\n').encode()
def store(path,b):
    path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists():assert b==path.read_bytes(),path
    else:path.write_bytes(b)

def prior_support():
    raw=(PREVIOUS/'registration.lock.json').read_bytes();assert sha(raw)==V43
    manifest=(PREVIOUS/'manifest.json').read_bytes();assert sha(manifest)==json.loads(raw)['files']['manifest.json']
    old={t['task']:{**{k:t['roles'][k] for k in ('S1','S2','S3')},'prompt':t['prompt']} for t in json.loads(manifest)['tasks']}
    reg=(PREVIOUS/'pool_rescue/registration.lock.json').read_bytes();assert sha(reg)==RESCUE
    case=json.loads(reg);assert case['task']==CASE
    old[CASE]={'prompt':old[CASE]['prompt'],'S1':old[CASE]['S1'],'S3':old[CASE]['S3'],'S4':case['roles']['S4']}
    return old

def authorize(task,source_role,descriptor,declared,old):
    assert task in declared and source_role in ('prompt','S1','S2','S3','S4') and source_role in old[task]
    expected=old[task][source_role]
    assert all(descriptor[k]==expected[k] for k in SOURCE_KEYS)
    assert all(declared[task][source_role][k]==expected[k] for k in SOURCE_KEYS)
    pinned={k:expected[k] for k in SOURCE_KEYS};p=pinned['path'];assert pinned['size']>0
    if source_role=='prompt':
        assert pinned['repository']=='TheAgentCompany/TheAgentCompany' and p==f'workspaces/tasks/{task}/task.md'
    else:
        assert pinned['repository']=='TheAgentCompany/experiments' and re.fullmatch(r'evaluation/1\.0\.0/20241217_OpenHands-0\.14\.2-[A-Za-z0-9:.\-]+/trajectories/traj_'+re.escape(task)+r'-image\.json\.gz',p)
    assert re.fullmatch(r'[0-9a-f]{40}',pinned['blob']) and re.fullmatch(r'[0-9a-f]{40}',pinned['revision'])
    return pinned
