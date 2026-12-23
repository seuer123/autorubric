"""Check each available registration input against its own pre-release binding."""
from pathlib import Path
import hashlib,json
HERE=Path(__file__).resolve().parent
BASE=HERE.parent
EXP=BASE.parents[1]
REG='80ef03bc4540936da838e842cf4ce02400b4f705d7f219139df8d52cc0e6cd04'
def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def put(n,x):
    p=HERE/n;b=(json.dumps(x,sort_keys=True,indent=2,ensure_ascii=False)+'\n').encode()
    if p.exists():assert p.read_bytes()==b,n
    else:p.write_bytes(b)
def registration():
    lock=BASE/'registration.lock.json'
    assert sha(lock)==REG
    hs=read(lock)['files_relative_experiments']
    for f in ('protocol.json','roster.json'):
        p=BASE/f;assert sha(p)==hs[str(p.relative_to(EXP))]
    tasks=read(BASE/'roster.json')['reference_shards']['a']
    assert len(tasks)==len(set(tasks))==3
    proto=read(BASE/'protocol.json')
    assert proto['endpoint']=='goal_state'
    return {'registration_sha256':REG,'tasks':tasks,'public_endpoint':proto['endpoint'],'public_policy':proto['policy'],'reader_contract':proto['reference'],'native_projection':proto['public_view'],'reader_scope_sha256':sha(HERE/'reader_scope.json')}
if __name__=='__main__':put('registration_binding.json',registration())
