"""Exploratory replication. Generates and judges without joining query targets."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor,as_completed
import os,json,sys,csv,itertools,copy
import pipeline as pp
from pipeline import output,load,PRIVATE,ROOT,BATCH_OF,AREA,MODEL,sha,read,dump,save,log,stages,BOUNDARY
from batchio import BINS,valid
from repeat import blocks,pack as repeatpack
from functools import lru_cache
POST=PRIVATE/'post';POST.mkdir(mode=0o700,exist_ok=True)
pp.PRIVATE=POST
B=blocks()
assert B==read(ROOT/'replicate_batches.json')
TAGS=['fresh','masked','FX','FD','FR','FT','FM']
ASSIGN={'FD':'D','FX':'Dx','FR':'Rx','FT':'fresh','FM':'masked'}
@lru_cache(None)
def data(b):
 txt,sc=stages.pack('revD',b,BINS[b]);return json.loads(txt.split(BOUNDARY,1)[1])
@lru_cache(None)
def cached(tag,b):
 return read(POST/'responses'/tag/(b+'.json'))['data']
@lru_cache(None)
def checks(a,b,k):
 if a in ('fresh','masked'):return cached(a,b)[k]['checks']
 return stages.getchecks(a,BATCH_OF[k],k)
def packet(tag,b):
 ids=B[b];dom=AREA[ids[0]];pol=load('policies')[dom]
 if tag in ('fresh','masked'):
  obj={k:dict(data(BATCH_OF[k])[k]) for k in ids}
  for k,e in obj.items():
   assert set(e)=={'task','attempts','draft','guesses','feedback'} and len(e['attempts'])==5
   if tag=='masked':e['feedback']='?????'
  return stages.build('rev',dom,pol,obj)
 assert tag in ASSIGN
 base,sc=repeatpack('secondDirect',b,ids)
 row=json.loads(base.split(BOUNDARY,1)[1])
 for k,x in row.items():
  assert set(x)=={'task','execution'}
  x['checklist']=checks(ASSIGN[tag],b,k)
 txt,schema=stages.build('judge',dom,pol,{k:row[k] for k in ids})
 assert sc==schema and base.split(BOUNDARY,1)[0]==txt.split(BOUNDARY,1)[0]
 return txt,schema
def run_item(z):
 s,b=z
 t,sc=packet(s,b)
 return pp.infer(s,b,t,sc,MODEL,tries=int(os.getenv('ATTEMPTS',3)))
def check_start():
 for b,ids in B.items():
  x,y=packet('fresh',b);m,q=packet('masked',b);assert y==q
  assert x.split(BOUNDARY)[0]==m.split(BOUNDARY)[0]
  z=json.loads(x.split(BOUNDARY,1)[1]);w=json.loads(m.split(BOUNDARY,1)[1])
  assert all(dict(z[k],feedback='?????')==w[k] for k in ids)
  for s in ['FX','FD','FR']:packet(s,b)
 assert sum(map(len,B.values()))==321
 print('verified paired inputs for',len(B),'batches and',sum(map(len,B.values())),'tasks')
def order(active):
 out=[]
 for ix,b in enumerate(B):
  seq=active[ix%len(active):]+active[:ix%len(active)]
  if len(active)==2 and ix%2:seq=active[::-1]
  out.extend((k,b) for k in seq)
 return out
def dispatch(part,n):
 while part and not any(not (POST/'responses'/part[0]/(b+'.json')).exists() for b in B):part=part[1:]
 if not part:return
 with ThreadPoolExecutor(n) as crew:
  todos=[crew.submit(run_item,v) for v in order(part)]
  try:
   for f in as_completed(todos):f.result()
  except Exception:
   for f in todos:f.cancel()
   raise
def main():
 for line in (ROOT/'follow.lock').read_text().splitlines():
  h,nm=line.split()
  assert sha((ROOT/nm).read_bytes())==h
 check_start()
 if 'check' in sys.argv:return
 assert sys.argv[1:]==['run']
 n=int(os.getenv('WORKERS',3))
 for part in (['fresh','masked'],['FX','FD','FR','FT','FM']):
  dispatch(part[:],n);log('finished',part)
if __name__=='__main__':main()
