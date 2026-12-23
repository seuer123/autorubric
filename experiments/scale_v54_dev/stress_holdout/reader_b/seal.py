"""Release/recheck independently authored source decisions; offline."""
from native import *
pin=load(HERE/'allowed.json');mat=load(HERE/'materials.json');ml=load(HERE/'materials.lock.json')
assert all(h((HERE/n).read_bytes())==v for n,v in ml['files'].items())
refs=load(HERE/'reference.json')
assert refs['registration_sha256']==mat['registration_sha256']==pin['registration_sha256']==ml['registration_sha256']
assert len(refs['rows'])==18 and {(r['task'],r['endpoint']) for r in refs['rows']}=={(t,ep) for t in pin['tasks'] for ep in ('D','R')}
states={'satisfied','violated','unknown','not_applicable'}
for r in refs['rows']:
    m=next(x for x in mat['rows'] if x['task']==r['task'])
    assert r['query_role']=='Q1' and r['source_git_blob']==m['source_git_blob']
    assert r['state'] in states and r['strength'] in ['direct','scope_sensitive','unavailable'] and r['reason']
    assert r['execution_only_alternate_state'] in states and r['execution_only_reason']
    assert r['witness_events'] and set(r['witness_events'])<=set(m['public_event_sha256'])
    if 'alternate_state' in r:assert r['alternate_state'] in states and r['alternate_state']!=r['state'] and r['alternate_reason']
names=['native.py','allowed.json','materials.json','materials.lock.json','reference.json','fact_check.py','facts.json','seal.py']
print(encode('delivery.lock.json',{'registration_sha256':pin['registration_sha256'],'files':{n:h((HERE/n).read_bytes()) for n in names},'offline_verify':'python3 -B seal.py --verify','native_replay':['python3 -B native.py --verify','python3 -B fact_check.py --verify']}))
