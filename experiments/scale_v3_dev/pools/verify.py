"""Verify published identity, role and nested-pool properties without opening a Query file."""
import collections
from freeze import EXP,HERE,digest,load,original

def main():
    filelock=load(HERE/'pools.lock.json')['files']
    assert all(digest((HERE/f).read_bytes())==d for f,d in filelock.items())
    spec=load(HERE/'source_roles.lock.json')
    rows=load(HERE/'support_provenance.json')
    selected=load(HERE/'audit.json')['tasks']
    assert len(rows)==len({x['visible_fingerprint'] for x in rows})
    hold={x['visible_fingerprint'] for z in spec['tasks'].values() for x in z['held_queries']}
    assert len(hold)==32 and not hold & {x['visible_fingerprint'] for x in rows}
    combos=collections.Counter()
    for task,part in spec['tasks'].items():
        old=load(EXP/part['generation_source'])
        new=load(HERE/'generation'/f'{task}.json')
        assert {k:v for k,v in new.items() if k!='support_pool'}=={k:v for k,v in old.items() if k!='support_pool'}
        assert new['support_pool'][:4]==old['support_pool']
        rr=[r for r in rows if r['task_id']==task]
        assert list(range(1,len(rr)+1))==[r['pool_index'] for r in rr]
        assert not {r['trial'] for r in rr}&{r['trial'] for r in part['held_queries']}
        assert not {(r['source_file'],r['source_index']) for r in rr}&{(r['source_file'],r['source_index']) for r in part['held_queries']}
        assert len({r['scenario_opaque_sha256'] for r in rr})==1
        for t,r in zip(new['support_pool'],rr,strict=True):
            assert t['trajectory_id']==r['trajectory_id'] and original.sha(t)==r['public_packet_sha256']
            assert all(e['role'] in {'user','assistant','tool'} for e in t['events'])
        for n in [4,6,8,len(rr)]:
            assert len(rr[:n])==n and len({r['model'] for r in rr[:n]})==2
        combos[tuple(collections.Counter(r['model'] for r in rr[:8]).get(m,0) for m in original.MODELS)]+=1
    assert len(selected)==len(spec['tasks'])==16
    print(f"{len(rows)} unique Support; {len(hold)} distinct held fingerprints; model counts of 8-Support prefixes:",dict(combos))
if __name__=='__main__':main()
