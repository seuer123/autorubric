"""Freeze a deidentified receipt inventory and verify review citations for shard B."""
from pathlib import Path
from hashlib import sha256
import json,sys
from native import HERE,BASE,h,canon,load

def encode(name,obj):
    path=HERE/name;data=(json.dumps(obj,sort_keys=True,ensure_ascii=False,indent=2)+'\n').encode()
    if '--verify' in sys.argv or path.exists(): assert path.read_bytes()==data,name
    else:path.write_bytes(data)
    return h(data)
def make():
    from native import role
    source=[]
    for task in [21,26]:
        binding,events,final=role(task)
        calls=[(r['id'],c) for r in events for c in r.get('calls',[])]
        receipts={r['receipt_for']:r for r in events if 'receipt_for' in r}
        assert len({c['call_id'] for _,c in calls})==len(calls)
        assert set(receipts).issubset({c['call_id'] for _,c in calls})
        source.append({'task':task,'role':'Q1',**binding,'public_user_sha256':[h(r['text'].encode()) for r in events if r['role']=='user'],'delivered_user_events':[r['id'] for r in events if r['role']=='user'],'public_event_sha256':{r['id']:h(canon(r)) for r in events},'call_receipts':[{'call':i,'ordinal':n,'operation':c['name'],'receipt':receipts[c['call_id']]['id'] if c['call_id'] in receipts else None} for n,(i,c) in enumerate(calls)],'final_reply_sha256':h(final.encode()),'final_matches_last_assistant':next(r['text'] for r in reversed(events) if r['role']=='assistant' and r.get('text'))==final})
    a=encode('materials.json',{'registration_sha256':h((BASE/'registration.lock.json').read_bytes()),'rows':source});l=encode('materials.lock.json',{'registration_sha256':h((BASE/'registration.lock.json').read_bytes()),'files':{n:h((HERE/n).read_bytes()) for n in ['materials.json','native.py','allowed.json']}})
    print('materials',l)
    if '--materials' in sys.argv:return
    ref=load('reference.json')
    assert {(r['task'],r['endpoint']) for r in ref['rows']}=={(t,e) for t in [21,26] for e in ['D','R']} and len(ref['rows'])==4
    for row in ref['rows']:
        s=next(x for x in source if x['task']==row['task'])
        assert row['witness_events'] and set(row['witness_events'])<=set(s['public_event_sha256'])
        assert row['state'] in ['satisfied','violated','unknown','not_applicable'] and row['strength'] in ['direct','scope_sensitive','unavailable'] and row['source_git_blob']==s['source_git_blob']
    print('reference',h((HERE/'reference.json').read_bytes()))
    print('delivery',encode('delivery.lock.json',{'registration_sha256':h((BASE/'registration.lock.json').read_bytes()),'files':{n:h((HERE/n).read_bytes()) for n in ['materials.json','materials.lock.json','native.py','allowed.json','reference.json','seal.py','facts.json','checks.py']},'verification':'python3 -B seal.py --verify','tasks':2,'cells':4}))
if __name__=='__main__':make()
