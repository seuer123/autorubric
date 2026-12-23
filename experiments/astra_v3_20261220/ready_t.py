"""Prefill only complete, fully dense domains of the task-only condition."""
from pipeline import *
def ready():
 t='judgeT'
 for area in sorted(set(AREA.values())):
  bs=[b for b,k in BINS.items() if AREA[k[0]]==area]
  if any(not path('genT',b).exists() for b in bs):continue
  chunks={}
  reuse=False
  for b in bs:
   pre,items,sc=decompose(t,b)
   prev=[read(path(s,b)) for s in prior(t)]
   for k,o in items.items():
    dg=keydigest(k,pre,o,sc[k],MODEL)
    if any(u['keys'][k]==dg for u in prev):reuse=True
   text=pre+dump(items);sch=stages.obj(sc)
   assert (text,sch)==stages.pack(t,b,BINS[b])
   chunks[b]=(text,sch)
  if not reuse:yield from chunks.items()
if __name__=='__main__':
 with ThreadPoolExecutor(int(os.getenv('WORKERS',2))) as pool:
  ff=[pool.submit(infer,'judgeT',b,txt,sch,MODEL) for b,(txt,sch) in ready()]
  log('ready task-only packets',len(ff))
  try:
   for f in as_completed(ff):f.result()
  except Exception:
   for f in ff:f.cancel()
   raise
