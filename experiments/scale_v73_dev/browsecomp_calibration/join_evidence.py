"""Join two disjoint, gold-blind evidence reading batches in frozen alias order."""

from finish import HERE, LOCK, digest, read, seal
import intake


def join():
    query = intake.verify(digest(LOCK))['rows']
    paths = [HERE/'evidence_reader'/f'part_{side}.json' for side in ('a','b')]
    rows = []
    for i,path in enumerate(paths):
        part = read(path)['rows']
        expected = query[12*i:12*(i+1)]
        assert len(part)==len(expected)==12
        assert all(r['task']==q['task'] and r['packet_sha256']==q.get('packet_sha256')
                   for r,q in zip(part,expected,strict=True))
        rows.extend(part)
    seal(HERE/'evidence_reader/findings.json',{'inputs':{p.name:digest(p) for p in paths},
         'scope':'Two readers on disjoint Query-only batches. Neither receives the official answer packets.',
         'rows':rows})
    print('Joined 24 gold-blind evidence rows.',flush=True)


if __name__=='__main__':
    join()
