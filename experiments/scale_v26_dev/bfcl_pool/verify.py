"""Check frozen role, source, event and projection binding offline."""
from collections import Counter
from pathlib import Path
from expand import HERE,OLD,read,hashfile,digest

def verify():
    lock=read(HERE/'material.lock.json')
    assert all(hashfile(HERE/k)==h for k,h in lock['files'].items())
    assert hashfile(HERE.parent/'bfcl_projection/date_alias.py')==lock['shared_date_projection_sha256']
    assert hashfile(OLD/'v2/material.lock.json')==lock['original_v25_role_and_task_data_sha256']
    reg=read(HERE/'roster.json')
    source=reg['roles'];orig=reg['existing_role_models']
    assert len(set(orig.values())|{a['model'] for a in source.values()})==8
    admission=read(HERE/'admission.json');audit=read(HERE/'projection_audit.json');tot=Counter();avail=Counter();excl=Counter()
    assert len(admission['rows'])==28 and sum(len(x['roles']) for x in admission['rows'])==112
    by_tid={r['task']:r for r in reg['tasks']}
    for task in admission['rows']:
        tid=task['task'];registered=by_tid[tid]
        assert task['eligible_slots']==[s for s,a in task['roles'].items() if a['admitted']]
        assert task['combined_pool_count']==3+len(task['eligible_slots'])
        for slot,m in task['roles'].items():
            if not m['admitted']:
                assert m['exclusions'] and not (HERE/f'support/{tid}/{slot}.json').exists()
                excl.update(m['exclusions']);continue
            ep=read(HERE/m['path']);src=source[slot];ev=ep['events']
            assert ep['source']['archive_sha256']==src['archive_sha256'] and ep['source']['line_sha256']==m['source_sha256']
            assert ep['source']['offset']==src['row_start_offsets'][tid][0] and ep['model']==src['model']
            assert m['source_state_sha256']==registered['original_native_start_sha256']
            assert not m['declared_mismatched_field_paths'] and not m['checks']['decode_issues'] and m['checks']['user_turns_equal']
            card=read(OLD/'v2/tasks'/(tid+'.json'))
            assert [e['source_value_sha256'] for e in ev if e['kind']=='user']==card['source_user_sha256']
            assert digest([e['text'] for e in ev if e['kind']=='user'])==audit['common_projected_user_turns_sha256'][tid]
            seen={};bound=set()
            for e in ev:
                assert e['id'] not in seen and len(e['source_value_sha256'])==64
                if e['kind']=='tool':
                    call=seen[e['call_id']];assert call['kind']=='call' and e['operation']==call['operation'] and e['call_id'] not in bound
                    bound.add(e['call_id'])
                seen[e['id']]=e
            assert bound=={e['id'] for e in ev if e['kind']=='call'}
            tot.update(e['kind'] for e in ev);avail[slot]+=1
    assert dict(tot)==audit['native_counts'] and dict(avail)==admission['by_role']
    assert sum(avail.values())==76 and tot['call']==tot['tool']==444
    assert len(list((HERE/'support').rglob('*.json')))==76
    print('28 fixed tasks; 76/112 new Support admitted; 444 native receipts, 36 rejected; no Query reads.')
if __name__=='__main__':verify()
