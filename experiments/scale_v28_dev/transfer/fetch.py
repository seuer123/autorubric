"""Passively fetch exact public objects only for the ordinary registered issue."""
from concurrent.futures import ThreadPoolExecutor
import urllib.request,urllib.parse,xml.etree.ElementTree as ET
from plan import *
S3='https://swe-bench-submissions.s3.amazonaws.com/'
NS='{http://s3.amazonaws.com/doc/2006-03-01/}'
STAGE=HERE/'.source'
def get(url,cap,etag=None):
 h={'User-Agent':'static-ordinary-math-source','Accept-Encoding':'identity'}
 if etag:h['If-Match']=etag
 with urllib.request.urlopen(urllib.request.Request(url,headers=h),timeout=35) as res:
  if etag:assert res.headers['ETag']==etag
  b=res.read(cap+1)
  assert len(b)<=cap
  return b
def list_objs(args):
 slot,role=args;prefix=f'lite/{RUNS[slot]}/{role}/{TASK}'
 url=S3+'?'+urllib.parse.urlencode({'list-type':2,'prefix':prefix,'max-keys':25})
 raw=get(url,100000);rt=ET.fromstring(raw);assert rt.findtext(NS+'IsTruncated')=='false'
 objects=[dict(key=o.findtext(NS+'Key'),size=int(o.findtext(NS+'Size')),etag=o.findtext(NS+'ETag')) for o in rt.findall(NS+'Contents')]
 return {'slot':slot,'kind':role,'url':url,'listing_sha256':digest(raw),'listing_bytes':len(raw),'objects':[o for o in objects if o['key'].startswith(prefix+'/') or o['key'].startswith(prefix+'.')]}
def inventory():
 plan=[(slot,'trajs') for slot in RUNS]+[('Q1','logs')]
 with ThreadPoolExecutor(max_workers=5) as ex:rows=list(ex.map(list_objs,plan))
 put('archive_index.json',{'rows':rows})
 for r in rows:print(r['slot'],r['kind'],[(o['key'].split('/')[-1],o['size']) for o in r['objects']])
def one(item):
 slot,mode,o=item;f=STAGE/(slot+'_'+mode)
 if f.exists():raw=f.read_bytes()
 else:
  raw=get(S3+urllib.parse.quote(o['key'],safe='/'),o['size'],o['etag']);assert len(raw)==o['size'];f.write_bytes(raw);f.chmod(0o600)
 return {'slot':slot,'kind':mode,'key':o['key'],'src':S3+urllib.parse.quote(o['key'],safe='/'),'size':len(raw),'sha256':digest(raw),'etag':o['etag']}
def fetch():
 rows=read(HERE/'archive_index.json')['rows'];jobs=[]
 for r in rows:
  if r['kind']=='trajs':
   candidates=[o for o in r['objects'] if o['key'].endswith('.traj')]
   if len(candidates)==1 and candidates[0]['size']<=24_000_000:jobs.append((r['slot'],'trajectory',candidates[0]))
  else:
   for o in r['objects']:
    n=o['key'].split('/')[-1]
    if n in ('patch.diff','test_output.txt') and o['size']<=8_000_000:jobs.append((r['slot'],n,o))
 assert sum(o['size'] for _,_,o in jobs)<=60_000_000
 STAGE.mkdir(exist_ok=True,mode=0o700)
 with ThreadPoolExecutor(max_workers=6) as ex:res=list(ex.map(one,jobs))
 put('source_receipts.json',{'rows':res,'bytes':sum(r['size'] for r in res),'listing_bytes':sum(r['listing_bytes'] for r in rows)})
 print([(r['slot'],r['kind'],r['size']) for r in res],flush=True)
if __name__=='__main__':
 import sys
 {'index':inventory,'fetch':fetch}[sys.argv[1]]()
