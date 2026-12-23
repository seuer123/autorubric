"""Offline verification of role binding, independent reference and delivery integrity."""
from hashlib import sha256
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent

def file_hash(path):
    return sha256(path.read_bytes()).hexdigest()

def read(name):
    return json.loads((ROOT / name).read_bytes())

def verify():
    for lock_name in ('registration.lock.json', 'delivery.lock.json'):
        for name, expected in read(lock_name)['files'].items():
            assert file_hash(ROOT / name) == expected, name
    catalog, archives = read('catalog.json'), read('structural_events.json')['archives']
    witnesses, reference = read('witnesses.json'), read('reference.json')
    roles = read('admission.json')['roles']
    assert len(set(roles.values())) == 4
    assert read('version_binding.json')['blob_current'] == read('protocol.json')['catalog_blob']
    assert read('version_binding.json')['same_blob']
    ids = {row['task'] for row in catalog['index']}
    assert len(ids) == 28 and all(set(a['indexed_class_subset_ids']) == ids for a in archives)
    assert reference['task'] == 'multi_turn_base_150' and reference['query'] == 'Q1'
    assert len({r['state_snapshots'][0]['sha256'] for r in witnesses['roles']}) == 1
    for role in witnesses['roles']:
        archive = next(a for a in archives if a['model_mode'] == roles[role['role']])
        assert role['record_sha256'] == archive['row']['line_sha256']
        assert role['git_blob'] == archive['blob']
        assert role['range_status'] == 206 and role['record_bytes'] == role['range_read_bytes']
        assert role['counts'] == dict(calls=5,outward=2,positional_matched=5,tools=5,unmatched_calls=0)
        assert len(role['state_snapshots']) == 3
        assert role['state_snapshots'][0]['declared_fields_present_and_identical'] == 9
        assert [e['content_sha256'] for e in role['public_events'] if e['role']=='user'] == witnesses['binding']['user_turn_sha256']
    q = next(r for r in witnesses['roles'] if r['role'] == 'Q1')
    assert reference['query_record_sha256'] == q['record_sha256']
    events = {e['event']:e for e in q['public_events'] + q['state_snapshots']}
    for unit in reference['units']:
        assert all(e in events for e in unit['events'])
    assert events['L1.step_0.2']['result'] == {'nearest_airport':'RMS'}
    assert events['L1.step_0.3']['result'] == {'nearest_airport':'SBK'}
    assert events['L1.step_1.0.c0']['args'] == dict(travel_class='economy',travel_date='2026-10-06',travel_from='RMS',travel_to='SBK')
    assert events['L1.step_1.2']['result'] == {'travel_cost_list':[220.0]}
    assert '220' in events['L1.step_2.0']['text'] and 'USD' in events['L1.step_2.0']['text']
    assert events['L3.step_0.0.c0']['args'] == dict(base_currency='GBP',target_currency='USD',value=15400)
    assert events['L3.step_0.2']['result'] == {'exchanged_value':22000.0}
    assert events['L3.step_1.0.c0']['args'] == events['L3.step_1.2']['result'] == {'budget_limit':22000.0}
    assert events['L2.state0']['budget_limit'] == 15400 and events['L4.state0']['budget_limit'] == 22000
    assert '15,400 GBP' in events['L3.step_2.0']['text'] and '22,000 USD' in events['L3.step_2.0']['text']
    schemas = {d['name']:d for d in read('tool_schema.json')['declarations']}
    assert 'in USD' in schemas['get_flight_cost']['description']
    assert 'USD' in json.dumps(schemas['set_budget_limit']['response'])
    assert read('summary.json')['full_source_bytes'] == sum(a['size'] for a in archives)
    print('Verified 28 four-archive ID matches, 1 task with 3S/1Q, 20 ordered native receipts, 2 independent Q reporting units.')

if __name__ == '__main__':
    verify()
