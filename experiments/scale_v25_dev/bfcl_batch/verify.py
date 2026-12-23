"""Verify v2 release offline. No archive downloads, benchmark execution or scoring."""
from collections import Counter
from pathlib import Path
import re
from register import ROOT, read, hashfile

V2=ROOT/'v2'
def verify_manifest(folder,name):
    contents=read(folder/name)
    for path,digest in contents['files'].items():
        assert hashfile(folder/path)==digest,path
    return contents

def main():
    admission=read(V2/'admission.json')['rows']
    roster=read(V2/'roster.json')
    schemas=read(V2/'schemas.json')['declarations']
    current=verify_manifest(V2,'material.lock.json')
    verify_manifest(ROOT,'registration.lock.json')
    for label,order in [('first',roster['new_reference_order'][:14]),('last',roster['new_reference_order'][14:])]:
        lock=verify_manifest(V2,f'reference_{label}.lock.json')
        assert lock['registered_tasks']==order and len(lock['available_tasks'])+len(lock['excluded'])==len(order)
        assert not any(k.startswith('support/') for k in lock['files'])
        assert set(lock['available_tasks'])=={x['task'] for x in admission if x['admitted'] and x['task'] in order}
    assert len(admission)==28 and len(roster['new_reference_order'])==27
    assert len(roster['role_models'])==len(set(roster['role_models'].values()))==4
    counts=Counter();query=Counter();zero=[];source_refs=read(V2/'source_index.json')['archives']
    for row in admission:
        tid=row['task'];assert (tid=='multi_turn_base_150')==row['previously_reviewed']
        assert row['admitted'] and row['status']=='admitted'
        checks=row['roles'];assert len({r['checks']['native_initial_sha256'] for r in checks.values()})==1
        task=read(V2/f'tasks/{tid}.json')
        assert len(task['user_turns'])==len(task['source_user_sha256'])
        for role,model in roster['role_models'].items():
            path=f'query/{tid}.json' if role=='Q1' else f'support/{tid}/{role}.json'
            ep=read(V2/path);v1=read(ROOT/path)
            arc=next(a for a in source_refs if a['role']==role)
            assert arc['counts'][tid]==1 and ep['source']['model']==model==ep['model']
            assert ep['source']['git_blob']==arc['git_blob'] and ep['source']['archive_sha256']==arc['archive_sha256']
            assert ep['source']['line_sha256']==row['roles'][role]['source_sha256']
            assert ep['source']==v1['source'] and ep['structural_checks']==v1['structural_checks']
            source=ep['source'];assert source['offset']>=0 and 0<source['length']<=arc['archive_bytes']-source['offset']
            c=ep['structural_checks'];assert c['user_turns_equal'] and c['native_initial_classes_equal'] and c['declared_initial_fields']==c['matching_initial_fields'] and c['observed_operational_or_outward'] and not c['decode_issues']
            E=ep['events'];index={e['id']:e for e in E};assert len(index)==len(E)
            assert [(e['id'],e['kind'],e['source_value_sha256']) for e in E]==[(e['id'],e['kind'],e['source_value_sha256']) for e in v1['events']]
            assert [e['source_value_sha256'] for e in E if e['kind']=='user']==task['source_user_sha256']
            assert [e['text'] for e in E if e['kind']=='user']==task['user_turns']
            assert all(e['environment_class'] in task['classes'] for e in E if e['kind']=='state')
            kinds=Counter(e['kind'] for e in E);counts+=kinds
            if role=='Q1':query+=kinds
            if not kinds['tool']:zero.append((tid,role))
            assert kinds['call']==kinds['tool'] and dict(kinds)==ep['counts']
            seen_calls=set()
            for j,e in enumerate(E):
                assert re.fullmatch(r'[a-f0-9]{64}',e['source_value_sha256'])
                if e['kind']=='call':assert e['operation'] in schemas and isinstance(e['args'],dict)
                if e['kind']!='tool':continue
                call=index[e['call_id']]
                assert call['kind']=='call' and call['operation']==e['operation'] and call['id'] in {past['id'] for past in E[:j]}
                assert e['call_id'] not in seen_calls
                seen_calls.add(e['call_id'])
            assert b'[[private-' not in (V2/path).read_bytes()
    assert counts==dict(user=448,assistant=448,call=617,tool=617,state=876)
    assert query==dict(user=112,assistant=112,call=160,tool=160,state=219)
    assert sorted(zero)==[('multi_turn_base_160','S3'),('multi_turn_base_187','S3')]
    if (ROOT/'delivery.lock.json').exists():verify_manifest(ROOT,'delivery.lock.json')
    print('28 admitted; 112 unique native rows; 617 ordered call/receipt pairs; 27 new to trajectory review; 2 speech-only Support episodes.')

if __name__=='__main__':main()
