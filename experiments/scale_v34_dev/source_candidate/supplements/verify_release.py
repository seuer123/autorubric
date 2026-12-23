"""Replay the original strict checkpoint in isolation, then check the append-only artifacts."""
from pathlib import Path
import hashlib,json,subprocess,sys,tempfile,os
H=Path(__file__).resolve().parents[1]
def dig(p):return hashlib.sha256(p.read_bytes()).hexdigest()
root_lock=H/'delivery.lock.json';assert dig(root_lock)=='e74345bfe36f215ea3076b4f66ff9215730876c3d191e8af287de6902ac47cb3'
with tempfile.TemporaryDirectory(dir=H/'supplements') as temp:
 tmp=Path(temp)
 for name,h in json.loads(root_lock.read_bytes()).items():
  assert dig(H/name)==h;os.link(H/name,tmp/name)
 os.link(root_lock,tmp/root_lock.name)
 subprocess.run([sys.executable,'-B',str(tmp/'verify.py')],cwd=tmp,check=True)
a=json.loads((H/'model_family_map.json').read_bytes());lk=json.loads((H/'q_reader/release.lock.json').read_bytes())
assert not a['ambiguous'] and len(a['model_family_map'])==52 and lk['query_sha256']==dig(H/'q_reader/query.json')
assert a['metadata_sha256']==dig(H/'metadata.json') and a['role_capacity_sha256']==dig(H/'role_capacity.json')
if (H/'supplements/delivery.lock.json').exists():
 frozen=json.loads((H/'supplements/delivery.lock.json').read_bytes())
 assert all(dig(H/f)==sha for f,sha in frozen.items())
print('supplements PASS')
