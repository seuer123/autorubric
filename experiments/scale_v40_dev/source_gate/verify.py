import json,hashlib
from pathlib import Path
p=Path(__file__).resolve().parent
j=json.loads((p/'metadata.lock.json').read_bytes())
assert all(hashlib.sha256((p/n).read_bytes()).hexdigest()==v for n,v in j['files'].items())
c=json.loads((p/'candidate_index.json').read_bytes())['tasks'];assert len(c)==127
assert len({x['order_sha256'] for x in c})==127
for x in c:
 if x['structural_four_roles']:
  assert set(x['roles'])=={'S1','S2','S3','Q1'}
  assert len({r['provider'] for r in x['roles'].values()})==4
print('Metadata verified: 127 identities; four-provider rows',sum(r['structural_four_roles'] for r in c))
