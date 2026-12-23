"""Restricted to the single signed cross-reader Query."""
from pathlib import Path
import hashlib,json
HERE=Path(__file__).resolve().parent
P=HERE.parent
PLAN_SHA='b654f7b7fff2e0823ce983bbb303453ecf56ab8a299f66964893834744f047ff'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_bytes())
def record():
    path=P/'repeat_plan.json'
    assert sha(path)==PLAN_SHA
    plan=read(path);part=plan['assignments']['pilot'];task=plan['selected'][part]
    assert part=='b' and task=='ALFWorldPickCoolThenPlaceInRecepUnseen__202411065'
    p=P/'query_b'/(task+'.json')
    assert sha(p)==plan['query_sha256'][part]
    data=read(p);assert data['task']==task
    return p,data
if __name__=='__main__':
    _,d=record()
    print('goal',d['goal'])
    ev=d['view']['events']
    print('events',len(ev),'first-last',[ev[0][0],ev[-1][0]])
    print('initial',ev[0][2])
    for a,b in zip(ev[1::2],ev[2::2]):
        if b[2]=='Nothing happens.':continue
        print(a[0],a[2],b[0], b[2][:525])
    print('last',ev[-4:])
