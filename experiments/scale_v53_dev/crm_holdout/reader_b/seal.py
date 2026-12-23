"""Verify the local independent B reference and sealed public role hashes."""
from native import *
pin=load(HERE/'allowed.json');mat=load(HERE/'materials.json');src=load(HERE/'materials.lock.json')
assert all(h((HERE/k).read_bytes())==v for k,v in src['files'].items())
refs=load(HERE/'reference.json')
assert refs['registration_sha256']==mat['registration_sha256']==src['registration_sha256']==pin['registration_sha256']
assert len(refs['rows'])==8 and {(r['task'],r['endpoint']) for r in refs['rows']}=={(t,ep) for t in pin['tasks'] for ep in ('D','R')}
for r in refs['rows']:
    m=next(x for x in mat['rows'] if x['task']==r['task'])
    assert r['query_role']=='Q1' and r['source_git_blob']==m['source_git_blob']
    assert r['state'] in ['satisfied','violated','unknown','not_applicable'] and r['strength'] in ['direct','scope_sensitive','unavailable'] and r['reason']
    assert r['witness_events'] and set(r['witness_events'])<=set(m['public_event_sha256'])
    if 'alternate_state' in r:assert r['alternate_state'] in ['satisfied','violated','unknown','not_applicable'] and r['alternate_state']!=r['state'] and r['alternate_reason']
names=['native.py','allowed.json','materials.json','materials.lock.json','reference.json','seal.py','fact_check.py','facts.json','scoped_changes.py','scoped_changes.json']
print(encode('delivery.lock.json',{'registration_sha256':pin['registration_sha256'],'files':{name:h((HERE/name).read_bytes()) for name in names},'offline_verify':'python3 -B seal.py --verify','native_replay':['python3 -B native.py --verify','python3 -B fact_check.py --verify','python3 -B scoped_changes.py --verify']}))
