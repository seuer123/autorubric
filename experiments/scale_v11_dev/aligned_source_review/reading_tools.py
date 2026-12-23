"""Reader-side helpers with no access to method or identity keys."""
import argparse
import hashlib
import json
from pathlib import Path
D=Path(__file__).resolve().parent
def h(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_text())
def save(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n')
def strip(e):
    return e['role']=='assistant' and not e.get('tool') and bool((e.get('text') or '').strip())
def obtain(k):
    index=load(D/'blind_manifest.json')['rows']; item=next(x for x in index if x['blind_id']==k)
    p=D/'blind_inputs'/(k+'.json'); assert h(p)==item['sha256']
    return load(p)
def evidence(k,event,path):
    visible=obtain(k); ev=visible['events'];i=next(j for j,e in enumerate(ev) if e['id']==event)
    v=ev[i]
    for part in path:v=v[part]
    return {'event':event,'position':i,'path':path,'equals':v}
def seal():
    manifest=load(D/'blind_manifest.json')['rows'];rows=load(D/'blind_decisions.json')['rows']
    assert len(rows)==len(manifest)==len(set(x['blind_id'] for x in rows))
    assert {r['blind_id'] for r in rows}=={m['blind_id'] for m in manifest}
    for r in rows:
        k=r['blind_id']; s=obtain(k); ev={e['id']:e for e in s['events']}; ids=list(ev)
        assert r['reviewed_standalone']==[e['id'] for e in ev.values() if strip(e)]
        if r['state']=='violated':assert r['direct_counterexample'] and any(w['relation']=='direct' for w in r['witnesses'])
        if r['state'] in {'satisfied','not_applicable'}:assert r['complete_inventory_proved'] and r['inventory_explanation']
        for w in r['witnesses']:
            e=w['event']; assert strip(ev[e]) and w['quote'] in ev[e]['text']; assert w['interpretation'] and w['alternative']
            for j in w['facts']:
                assert evidence(k,j['event'],j['path'])==j
                assert ids.index(j['event'])<=ids.index(e)
            for p in w['policy']:
                assert p in s['policy']
    save(D/'reading.lock.json',{'stage':'blind all decisions prior to identity join','files':{x:h(D/x) for x in ['plan.lock.json','selection.lock.json','blind_manifest.json','blind_decisions.json','reading_tools.py']}})
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('blind_id',nargs='?');p.add_argument('--seal',action='store_true');p.add_argument('--full',action='store_true');a=p.parse_args()
    if a.seal:seal()
    elif a.blind_id:
        b=obtain(a.blind_id)
        for e in b['events']:
            if a.full:print(json.dumps(e,ensure_ascii=False))
            elif strip(e) or e['role']=='user':print(e['id'],e['role'],e['text'])
            elif e['role']=='tool':
                x=e.get('result');print(e['id'],e.get('tool'),str({k:v for k,v in x.items() if k in {'order_id','reservation_id','user_id','status','payment_history','total_baggages','nonfree_baggages'}} if isinstance(x,dict) else x)[:500])
    else:print([x['blind_id'] for x in load(D/'blind_manifest.json')['rows']])
