"""Repeat with a task-stable change in companions. No gold file access."""
from pipeline import *
from gate import item
def blocks():
 ans={}
 for group in sorted(set(AREA.values())):
  bins=[b for b in BINS if AREA[BINS[b][0]]==group]
  ids=sorted([k for b in bins for k in BINS[b]],key=lambda k:sha('astra-20-replicate-'+k))
  for i in range(len(bins)):ans[bins[i]]=ids[i::len(bins)]
 assert len(set(k for g in ans.values() for k in g))==321
 return ans
def pack(stage,b,ids):
 group=AREA[ids[0]]; q=load('queries');o={}
 for k in ids:
  assert AREA[k]==group
  x=q[k];e={'task':x['goal'],'execution':x['obs']}
  if stage=='secondD':
   g=load('gate')[k]['D']
   e['checklist']=stages.getchecks('Dx' if g['accept'] else 'D',BATCH_OF[k],k)
  o[k]=e
 return stages.build('judge',group,load('policies')[group],o)
def repeat(s,n):
 batches=blocks()
 def job(b):
  txt,sc=pack(s,b,batches[b])
  return infer(s,b,txt,sc,MODEL)
 with ThreadPoolExecutor(n) as pool:
  jobs=[pool.submit(job,b) for b in batches]
  try:cs={k:z for f in as_completed(jobs) for k,z in f.result()['data'].items()}
  except Exception:
   for f in jobs:f.cancel()
   raise
 assert len(cs)==321
 for b,ids in BINS.items():save(path(s,b),dict(data={k:cs[k] for k in ids}))
if __name__=='__main__':
 save(ROOT/'replicate_batches.json',blocks())
 for s in ('secondDirect','secondD'):repeat(s,int(os.getenv('WORKERS',2)))
