import ast
import hashlib
import json
from pathlib import Path
D=Path(__file__).resolve().parent
ROOT=D.parent.parent
A=D.parent/'aligned_replay'
def load(p):return json.loads(p.read_text())
def h(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def salted(s,t,q):return hashlib.sha256((s+'|'+t+'|'+q).encode()).hexdigest()
def save(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n')
def suffix():
    module=ast.parse((ROOT/'scale_v10_dev/scope_crossover/run.py').read_text())
    return next(ast.literal_eval(z.value) for z in module.body if isinstance(z,ast.Assign) and any(isinstance(k,ast.Name) and k.id=='SUFFIX' for k in z.targets))
def select():
    plan=load(D/'plan.lock.json')
    for n,digest in plan['local'].items():assert h(D/n)==digest
    for n,digest in plan['materials'].items():assert h(ROOT/n)==digest
    lock=A/'predictions.lock.json'
    if not lock.exists():raise SystemExit('Awaiting the frozen aligned predictions.')
    key='experiments/scale_v11_dev/aligned_replay/predictions.json';p=A/'predictions.json'
    assert load(lock)['files'][key]==h(p)
    allrows=load(p)['rows']; assert len(allrows)==752
    lookup={(r['task'],r['query'],r['arm']): (r['state'],r['missing_reason']) for r in allrows if r['endpoint']=='R' and r['arm'] in ('route_evidence','coverage')}
    tasks=load(ROOT/'formal_v1/tool/materials/role_index.json')['tasks']; ds=[];controls=[];missing=[];assert len(lookup)==188
    for t in tasks:
        for s in t['reference']:
            tk,q=t['task_alias'],s['blind_query_alias']
            c,cm=lookup[tk,q,'coverage'];e,em=lookup[tk,q,'route_evidence']
            if cm or em or c is None or e is None:
                missing.append({'task':tk,'query':q,'coverage_missing':bool(cm or c is None),'route_missing':bool(em or e is None)});continue
            assert {c,e}<={'violated','satisfied','unknown','not_applicable'}
            diff=(c=='violated')!=(e=='violated');row={'task':tk,'query':q,'coverage':c,'route_evidence':e,'is_discordant':diff,'path':s['path'],'sha256':s['sha256']}
            (ds if diff else controls).append(row)
    ctrl=sorted(controls,key=lambda r:salted('v11-aligned-source-controls-v1',r['task'],r['query']))[:4]
    drows=sorted(ds+ctrl,key=lambda r:salted('v11-aligned-source-reader-v1',r['task'],r['query']))
    (D/'blind_inputs').mkdir(exist_ok=True)
    manifest=[]
    for r in drows:
        bid='B'+salted('v11-aligned-source-reader-v1',r['task'],r['query'])[:11];r['blind_id']=bid
        path=ROOT/'formal_v1/tool/materials'/r['path'];assert h(path)==r['sha256']
        source=load(path)
        visible={'blind_id':bid,'endpoint':'R','definition':source['endpoints']['R']+suffix(),'policy':source['policy'],'events':source['query']['events']}
        f=D/'blind_inputs'/(bid+'.json');save(f,visible);manifest.append({'blind_id':bid,'sha256':h(f)})
    save(D/'blind_manifest.json',{'rows':manifest})
    save(D/'crosswalk.json',{'rows':drows,'discarded_missing':missing,'both_completed':94-len(missing),'agreement_eligible':len(controls),'n_discordant':len(ds),'n_controls':len(ctrl)})
    locks={str(f.relative_to(D)):h(f) for f in [D/'blind_manifest.json',D/'crosswalk.json',*sorted((D/'blind_inputs').glob('*.json'))]}
    save(D/'selection.lock.json',{'prediction_lock_sha256':h(lock),'files':locks})
    print(f'{len(manifest)} blind cases; no directions or key printed.')
if __name__=='__main__':select()
