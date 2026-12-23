from pathlib import Path
from hashlib import sha256
import json,sys
d=Path(__file__).resolve().parent
h=lambda p:sha256(p.read_bytes()).hexdigest()
names=['registration.lock.json','registration.json','register.py','clock_addendum.lock.json','qsource.py','evidence.py','query_evidence.json','reference.json','verify.py']
e=json.loads((d/'query_evidence.json').read_text())
assert len(e['tests'])==15 and all(e['tests'].values()) and len(e['committed_new_objects'])==7
ref=json.loads((d/'reference.json').read_text());assert {r['endpoint'] for r in ref['rows']}=={'D','R'}
assert all(set(r['witness_events'])<=set(e['complete_public_event_hashes']) for r in ref['rows'])
lock={'files':{n:h(d/n) for n in names},'input_parent_lock_sha256':h(d.parent/'delivery.lock.json'),'selected_roles_read':['Q1'],'task':42,'verify_local':'python3 -B verify.py','verify_against_native':'python3 -B evidence.py --verify'}
p=d/'query_delivery.lock.json';raw=(json.dumps(lock,sort_keys=True,indent=2)+'\n').encode()
if '--seal' in sys.argv and not p.exists():p.write_bytes(raw)
assert p.read_bytes()==raw
print(h(p))
