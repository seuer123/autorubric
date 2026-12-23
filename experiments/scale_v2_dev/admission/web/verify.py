"""Recount the saved formal admission using opaque fields only; no network required."""
from collections import Counter
from pathlib import Path
import re
from structural_check import CAP, HERE, inputs, joint, read

def verify():
    planned,frozen=inputs(historical=True)
    report=read(HERE/'status.json')
    assert report['inputs_sha256']==frozen and report['limit_bytes']==CAP
    assert 'inflight_rank' not in report
    total=0; submitted=0; complete=0
    for row,spec in zip(report['tasks'],planned):
        for k in spec:
            assert row[k]==spec[k]
        assert len(row['runs'])==4
        if row.get('status')=='pending_budget':
            assert sum(h['bytes'] for h in row['heads'].values())>CAP-total
            assert not row.get('checks')
            continue
        if row.get('status')=='pending_source_size':
            assert any('bytes' not in h for h in row['heads'].values())
            continue
        records=row['checks'];assert set(records)==set(row['runs'])
        assert row['received_bytes']==sum(r['received_bytes'] for r in records.values())
        for role,r in records.items():
            submitted+=1;assert 0<=r['received_bytes']<=row['heads'][role]['bytes']
            if r['status']=='projected':
                complete+=1
                assert r['received_bytes']==row['heads'][role]['bytes']
                assert re.fullmatch('[a-f0-9]{64}',r['raw_sha256'])
                f=r['fingerprints'];assert set(f)=={'steps','actions','goal','seed','start','visible','action_sequence','scope','all_navigation_benchmark_hosts'}
                assert set(f['start'])=={'url','tabs','title','tree'}
                assert all(re.fullmatch('[a-f0-9]{64}',s) for s in [f['goal'],f['seed'],f['visible'],f['action_sequence'],*f['start'].values()])
                assert f['steps']==f['actions']+1
                assert f['scope'] in ('ordinary_rule_match','defer_restricted_scope','pending_scope')
        total+=row['received_bytes'];assert total<=CAP
        status,gates=joint(row['runs'],records)
        assert row['status']==status and row['joint_gates']==gates
    assert report['counts']==dict(Counter(r['status'] for r in report['tasks']))
    assert report['received_bytes']==total and report['remaining_bytes']==CAP-total
    assert report['unattempted_ids']==[r['id'] for r in planned[len(report['tasks']):]]
    print(f'Confirmed {complete}/{submitted} projected records and {total:,} bytes. Counts: {report["counts"]}')
if __name__=='__main__':verify()
