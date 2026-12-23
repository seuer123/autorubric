"""Bounded identity/header discovery after the one-task registration. No foreign values are rendered."""
from inventory import *
from urllib.error import HTTPError
from urllib.parse import quote
from concurrent.futures import ThreadPoolExecutor
REG=json.loads((H/'registration.lock.json').read_bytes())
assert sha((H/'registration.lock.json').read_bytes())=='0f6baa8cdd032900555309ecebb1f76600d9bcaaa5e0566b032ecdf17645882f'
def part(pair,a=0,take=1024*1024):
 role,spec=pair;z=spec['bytes'];b=min(z-1,a+take-1)
 url=BASE+quote(spec['path'],safe='/')+'?v36range='+str(a)+'-'+str(b)
 for retry in range(3):
  try:
   with urlopen(Request(url,headers={'User-Agent':'registered-metadata-reader','Range':f'bytes={a}-{b}','Accept-Encoding':'identity'}),timeout=24) as f:
    code=f.status;ct=f.headers.get('Content-Range');buf=f.read(b-a+1)
   assert (code==206 and ct==f'bytes {a}-{b}/{z}') or (a==0 and code==200)
   assert len(buf)==b-a+1
   return role,buf
  except (OSError,AssertionError):
   if retry==2:raise
if __name__=='__main__':
 with ThreadPoolExecutor(max_workers=4) as ex:
  for role,b in ex.map(part,REG['roles'].items()):
   print(role,'root',chr(b.lstrip()[0]),'key names',re.findall(rb'(?:\{|,)\s*"([a-z_A-Z]+)"\s*:',b[:7000])[:30], 'target at',b.find(REG['registered_task'].encode()),'ids and byte offsets',[(m.start(),m[1].decode()) for m in list(re.finditer(rb'"task_id"\s*:\s*"(Webmall_[^"]+)"',b))[:4]])
