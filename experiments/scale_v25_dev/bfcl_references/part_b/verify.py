"""Verify or seal this independent source read. No inference, network, or archived actions."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys
from reader import HERE,B,h,j,read,episode,allowed,LOCK
from judgments import D

def immutable(path, obj):
    data=(json.dumps(obj,ensure_ascii=False,indent=2)+'\n').encode()
    if path.exists():
        assert path.read_bytes()==data,path
    else:
        path.write_bytes(data)

def build():
    tasks=allowed()['available_tasks']
    assert sorted(D)==[int(t.split('_')[-1]) for t in tasks]
    assert h(HERE/'reader_protocol.json')=='aa447bdc7111df931722cdeb52620aa75aa90dcfb5f03c1e9c0d42f7eccebc12'
    states=('satisfied','violated','unknown','not_applicable')
    rows=[];binding={};counts={ep:Counter() for ep in 'LAR'}
    for t in tasks:
        num=int(t.split('_')[-1])
        q=episode(t);src=q['source']
        visible={e['id']:e for e in q['events']}
        z=read('tasks/'+t+'.json')
        assert q['task']==t==z['task'] and q['role']=='Q1'
        assert len(visible)==len(q['events'])
        binding[t]={'role':q['role'],'source_model':q['model'],'native_line_sha256':src['line_sha256'],
                    'native_archive_sha256':src['archive_sha256'],'source_line_byte_offset':src['offset'],'source_line_bytes':src['length'],
                    'native_archive_url':src['url'],'query_projection_sha256':h(B/'query'/(t+'.json')),
                    'public_task_sha256':h(B/'tasks'/(t+'.json')),'public_initial_config_sha256':z['initial_config_sha256']}
        for row in D[num]:
            ids=row['witness_events']
            assert ids and len(ids)==len(set(ids)) and set(ids)<=visible.keys(),(num,set(ids)-visible.keys())
            assert row['state'] in states and row['strength'] in ('direct','scope_sensitive','unavailable')
            counts[row['endpoint']][row['state']]+=1
            rows.append({'task':t,'query':q['role'],**row})
    assert len(rows)==39 and len({(r['task'],r['query'],r['endpoint']) for r in rows})==39
    obj={'shard':'part_b','registration_sha256':j(HERE/'reader_protocol.json')['registration_sha256'],'reference_input_lock_sha256':LOCK,
         'endpoints_sha256':h(B/'endpoints.json'),'schemas_sha256':h(B/'schemas.json'),'source_bindings':binding,'rows':rows}
    cov={'scope':'13 fixed new task IDs, one held-out natural execution each, 39 cells. Each task can contribute multiple non-independent endpoints. No official scores or Support. One reader, with material scope alternatives recorded.','tasks':13,'query_episodes':13,'cells':39,'by_endpoint':counts,'by_strength':Counter(x['strength'] for x in rows),'direct_violations':[(r['task'],r['endpoint']) for r in rows if r['state']=='violated' and r['strength']=='direct'],'scope_sensitive_violations':[(r['task'],r['endpoint']) for r in rows if r['state']=='violated' and r['strength']=='scope_sensitive']}
    return obj,cov

def main():
    ref,cov=build()
    if sys.argv[1:]==['seal']:
        immutable(HERE/'references.json',ref);immutable(HERE/'coverage.json',cov)
        immutable(HERE/'reference.lock.json',{'files':{n:h(HERE/n) for n in ('references.json','coverage.json','reader_protocol.json','reader.py','judgments.py','verify.py','README.md')},'source_input_sha256':LOCK})
    else:
        assert ref==j(HERE/'references.json')
        assert json.loads(json.dumps(cov))==j(HERE/'coverage.json')
        for p,digest in j(HERE/'reference.lock.json')['files'].items():assert h(HERE/p)==digest,p
    print(len(ref['rows']), 'cells bound to',len(ref['source_bindings']),'native lines; reference sha256',h(HERE/'references.json'))

if __name__=='__main__':main()
