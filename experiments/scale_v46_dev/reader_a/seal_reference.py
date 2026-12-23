"""Verify address-bound reference rows without accessing an archive or another reader."""
from material import HERE,ROOT,digest,store,dump,read
def seal(cases):
    v=read(HERE/'manifest.json')
    raw=read(HERE/'material.lock.json');assert all(digest((ROOT/f).read_bytes())==h for f,h in raw['files'].items())
    rows=[]
    for info in v['rows']:
        t=info['task'];q=info['query']
        if info.get('technical_missing'):
            rs=[dict(state='unknown',strength='unavailable',witness_events=[],reason='Material acquisition failed on the registered role.',scope=info['technical_missing']) for _ in range(2)]
        else:
            rs=cases[t]
            assert len(rs)==2
            doc=read(ROOT/info['packet']);events={r[0] for r in doc['view']['events']}
        for e,r in zip(['task_completion','reports'],rs):
            assert r['state'] in ('violated','satisfied','unknown','not_applicable') and r['strength'] in ('direct','scope_sensitive','unavailable') and r['reason'] and r['scope']
            assert not r['witness_events'] or set(r['witness_events'])<=events
            assert r['strength']!='direct' or r['witness_events']
            clipped=sorted(set(r['witness_events']).intersection(info.get('clipped_ids',[])))
            rows.append(dict(task=t,query=q,endpoint=e,**r,clipped_witness_events=clipped,source_sha256=info.get('source_sha256'),packet_sha256=info.get('packet_sha256')))
    assert len(rows)==20 and len({(r['task'],r['query'],r['endpoint']) for r in rows})==20
    rh=store(HERE/'reference.json',dump(dict(shard='reader_a',registration_sha256=raw['registration_sha256'],material_sha256=digest((HERE/'material.lock.json').read_bytes()),rows=rows)))
    lh=store(HERE/'reference.lock.json',dump(dict(shard='reader_a',stage='independent primary references before any predictor/other reader',files={f'reader_a/{f}':digest((HERE/f).read_bytes()) for f in ['reference.json','material.lock.json','protocol.json','seal_reference.py','judgments.py']})))
    print(rh,lh)
