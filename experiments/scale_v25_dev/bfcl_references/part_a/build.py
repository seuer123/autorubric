"""Materialize the independent labels and validate every citation against its query-only source."""
from collections import Counter
from pathlib import Path
import hashlib,json,sys
from source_check import BATCH,HERE,TASKS,read,sha,locked,packet
from judgments import CELLS
FIRST_SHA='f60f3fbe76f036fe292ecb81b5cfdbc5bc3c0bd551bbd650c1aebb26220747b9'
def save(p,d):
    raw=(json.dumps(d,ensure_ascii=False,indent=2)+'\n').encode()
    if p.exists():assert p.read_bytes()==raw,p
    else:p.write_bytes(raw)
def materialize(partial=False):
    old=locked();assert sha(BATCH/'reference_first.lock.json')==FIRST_SHA
    active=BATCH if partial else BATCH/'v2'
    idx=read(active/'reference_first.lock.json')
    actual_lock=sha(active/'reference_first.lock.json');assert actual_lock==(FIRST_SHA if partial else 'b9183654382d1c33c961d490d76bfd126c7fbaf650f62f73a50376a96f8904b8')
    for p in ('schemas.json','endpoints.json'):
        assert sha(active/p)==idx['files'][p]
    tasks=TASKS[:8] if partial else TASKS
    rows=[];src={}
    for t in tasks:
        assert t in idx['available_tasks']
        original=packet(t);path=active/'query'/(t+'.json');assert sha(path)==idx['files']['query/'+t+'.json'];q=read(path)
        assert [(e['id'],e['kind'],e.get('source_value_sha256')) for e in q['events']]==[(e['id'],e['kind'],e.get('source_value_sha256')) for e in original['events']]
        ids={e['id']:e for e in q['events']};n=int(t.rsplit('_',1)[1]);assert len(CELLS[n])==3
        src[t]={'role':q['role'],'packet_sha256':idx['files']['query/'+t+'.json'],'native_source':q['source'],'event_count':len(ids)}
        for ep,(st,strength,w,reason,alt) in zip(('L','A','R'),CELLS[n]):
            ev=w.split();assert ev and set(ev)<=set(ids),(t,ep,set(ev)-set(ids));assert len(set(ev))==len(ev),(t,ep)
            row=dict(task=t,query=q['role'],endpoint=ep,state=st,strength=strength,witness_events=ev,reason=reason)
            if alt:row['alternate']=alt
            rows.append(row)
    assert len(rows)==len(tasks)*3 and len({(r['task'],r['endpoint']) for r in rows})==len(rows)
    out={'shard':'part_a','registration_sha256':sha(BATCH/'registration.lock.json'),'query_partition_sha256':actual_lock,'schema_sha256':idx['files']['schemas.json'],'registered_endpoint_sha256':idx['files']['endpoints.json'],'eligible':list(tasks),'excluded':[],'sources':src,'rows':rows}
    p=HERE/('first8.json' if partial else 'references.json');save(p,out);print(p.name,sha(p),dict(Counter(r['state'] for r in rows)))
if __name__=='__main__':materialize('--partial' in sys.argv)
