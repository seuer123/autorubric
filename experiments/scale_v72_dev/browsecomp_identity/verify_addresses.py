"""Verify candidate byte addresses and the calibration's official row locations."""

from contextlib import ExitStack
from hashlib import sha256

from candidate_index import open_pinned, read_pin
from join import HERE, ROLES, digest, read, seal, verify


def run():
    verify()
    registered=read(HERE/'role_addresses.json')['registered']
    expected={r['question_sha256']:r for r in registered}
    seen=set()
    counts={}
    pins=read_pin()
    with ExitStack() as stack:
        streams={slot:stack.enter_context(open_pinned(slot,pins[slot])) for slot in ROLES}
        for cohort in ('calibration','unopened_reserve'):
            for lane in ('query','support'):
                location=f'{cohort}/{lane}.json'
                data=read(HERE/location)
                assert data['no_candidate_or_reference_bodies_exposed_in_registration']
                for row in data['rows']:
                    question=row['question_sha256']
                    base=expected[question]
                    assert row['official_query_id_sha256']==base['official_query_id_sha256']
                    for slot,pointer in row['roles'].items():
                        key=question,slot
                        assert key not in seen and pointer==base['roles'][slot]
                        seen.add(key)
                        source=streams[slot]
                        source.seek(pointer['offset'])
                        payload=source.read(pointer['bytes'])
                        assert len(payload)==pointer['bytes'] and sha256(payload).hexdigest()==pointer['row_sha256']
                counts[location]=sum(len(row['roles']) for row in data['rows'])
    assert len(seen)==len(registered)*4
    q=read(HERE/'calibration/query.json')['rows']
    refs=read(HERE/'calibration/reference_addresses.json')['rows']
    assert [(r['task_alias'],r['official_query_id_sha256']) for r in q]==[
        (r['task_alias'],r['official_query_id_sha256']) for r in refs]
    assert len({(r['shard_path'],r['row_index']) for r in refs})==len(refs)
    related=[HERE/p for p in counts]+[HERE/'calibration/reference_addresses.json',HERE/'role_addresses.json',HERE/'verify_addresses.py']
    seal(HERE/'verified_addresses.json',{'files':{str(p.relative_to(HERE)):digest(p) for p in related},
           'verified_candidate_row_slices':len(seen),'verified_calibration_reference_row_addresses':len(refs),
           'candidate_slices_by_lane':counts,'decoded_candidate_bodies_during_validation':0,'decoded_reference_answers':0})
    print({'candidate_rows':len(seen),'calibration_reference_rows':len(refs)},flush=True)


if __name__ == '__main__':
    run()
