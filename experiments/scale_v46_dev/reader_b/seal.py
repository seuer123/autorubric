"""Attach each judgment to its own exact projected Query, evidence IDs, and input lock."""
from pathlib import Path
import json
from prepare import HERE, ROOT, digest, save

def read(path):
    return json.loads(path.read_bytes())

def main():
    lock=read(HERE/'material.lock.json')
    for name,sha in lock['files'].items():
        assert digest((HERE/name).read_bytes())==sha,name
    material=read(HERE/'manifest.json')['rows']
    expected={(m['task'],m['slot'],e):m for m in material for e in ('task_completion','reports')}
    ref=read(HERE/'reference.json')['rows']
    assert len(ref)==len(expected)==20
    seen=set()
    for r in ref:
        k=r['task'],r['query'],r['endpoint']
        assert k in expected and k not in seen,k
        seen.add(k)
        m=expected[k]
        assert r['state'] in ('satisfied','violated','not_applicable','unknown')
        assert r['strength'] in ('direct','scope_sensitive','unavailable')
        assert r['reason'] and r['scope'] and isinstance(r['witness_events'],list)
        if m['status']=='ready':
            view=read(ROOT/m['packet'])['view']['events']
            ids={event[0] for event in view}
            assert all(event in ids for event in r['witness_events']),k
            assert r['witness_events'] or r['state']=='unknown',k
            assert r['packet_sha256']==m['packet_sha256'],k
        else:
            assert r['state']=='unknown' and r['strength']=='unavailable' and not r['witness_events']
        assert r['source_git_blob']==m['source_git_blob'],k
    assert seen==set(expected)
    files=['reference.json','material.lock.json','reader_protocol.json','seal.py']
    save(HERE/'reference.lock.json',{'files':{n:digest((HERE/n).read_bytes()) for n in files},
        'registration_sha256':lock['registration_sha256'],'reader':'reader_b','rows':len(seen)})
    print(digest((HERE/'reference.lock.json').read_bytes()))

if __name__=='__main__':
    main()
