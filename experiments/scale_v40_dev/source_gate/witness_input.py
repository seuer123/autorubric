"""Read four specifically registered archived messages plus their public text, never a downstream score."""
from pathlib import Path
from hashlib import sha256,sha1
from urllib.request import Request,urlopen
from concurrent.futures import ThreadPoolExecutor
import json,sys
from time import sleep
H=Path(__file__).resolve().parent
CACHE=Path('/tmp/v40-mcpmark-single-approved')
def digest(b):return sha256(b).hexdigest()
def checked():
 p=H/'witness_registration.lock.json';b=p.read_bytes()
 assert digest(b)=='3a9a15902ccf82c25b52a5c07cef19234a6f1049f61d86c518fbb1c01f0da59d'
 j=json.loads(b);assert all(digest((H/n).read_bytes())==v for n,v in j['files'].items())
 assert j['task']=='notion/japan_travel_planner__packing_progress_summary' and set(j['roles'])=={'S1','S2','S3','Q1'}
 return j
def sources():
 j=checked()
 def entry(n,r,repo,rev):
  assert r['path'].endswith('/packing_progress_summary/description.md') if n=='description' else r['path'].endswith('/japan_travel_planner__packing_progress_summary/messages.json')
  return n,(r,'https://raw.githubusercontent.com/'+repo+'/'+rev+'/'+r['path'])
 d=next(r for r in j['public_definition_directory_entries'] if r['path'].endswith('/description.md'))
 return dict([entry(n,r,j['trajectory_repository'],j['trajectory_revision']) for n,r in j['roles'].items()]+
             [entry('description',d,j['definition_repository'],j['definition_revision'])])
def read(n):
 r,url=sources()[n];CACHE.mkdir(mode=0o700,exist_ok=True);p=CACHE/(n+'-'+r['git_blob'])
 if p.exists():b=p.read_bytes()
 else:
  for i in range(3):
   try:
    with urlopen(Request(url,headers={'User-Agent':'registered-source-witness'}),timeout=22) as f:b=f.read(r['bytes']+1)
    break
   except OSError:
    if i==2:raise
    sleep(1)
 assert len(b)==r['bytes'] and sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()==r['git_blob']
 if not p.exists():
  p.write_bytes(b);p.chmod(0o600)
 return b
if __name__=='__main__':
 db=sources()
 def schema(n):
  b=read(n)
  if n=='description': print(n,len(b));return
  j=json.loads(b);v=j.get('messages',[]) if isinstance(j,dict) else j
  print(n,type(j).__name__, list(j)[:8] if isinstance(j,dict) else '',len(v),[(r, sorted(set.union(*[set(x) for x in v if x.get('role')==r]))) for r in dict.fromkeys(x.get('role') for x in v)],flush=True)
 with ThreadPoolExecutor(max_workers=4) as e:list(e.map(schema,db))
