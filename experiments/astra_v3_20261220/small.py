"""Supplementary budget diagnostic, same selector and generation, k=2."""
from pipeline import *
from selectset import choose
from prompts import PROMPTS
from functools import lru_cache
PROMPTS['gen2']=(PROMPTS['gen5'][0].replace('The 5 historical','The 2 historical').replace('5-character string','2-character string'),stages.obj({'checks':stages.checks,'guesses':stages.bits(2,True)}))
@lru_cache(None)
def smaller(b):
 m=output('map',b)
 return {k:{s:e['idx'] for s,e in choose(k,[x['votes'] for x in m[k]['criteria']],2).items() if s in 'DCR'} for k in BINS[b]}
def packet(stage,b):
 hs=load('history');keys=BINS[b];g=hs[keys[0]]['group'];gr=stage[-1];x={}
 mode=stage[:-1]
 for k in keys:
  if mode=='pair':
   h=hs[k];x[k]={'task':h['goal'],'attempts':[h['samples'][j] for j in smaller(b)[k][gr]]}
  else:
   q=load('queries')[k];x[k]={'task':q['goal'],'execution':q['obs'],'checklist':output('pair'+gr,b)[k]['checks']}
 return stages.build('gen2' if mode=='pair' else 'judge',g,load('policies')[g],x)
def run_small(stage,n):
 prior=[stage[:-1]+v for v in 'DRC'[:'DRC'.index(stage[-1])]]
 def work(b):
  text,schema=packet(stage,b)
  pre,x=text.split(BOUNDARY,1);x=json.loads(x)
  kept={};src={};terms={};reuse={s:read(path(s,b)) for s in prior}
  for k,o in x.items():
   sig=keydigest(k,pre+BOUNDARY,o,schema['properties'][k],MODEL);terms[k]=sig
   earlier=next((s for s,v in reuse.items() if v['keys'][k]==sig),None)
   if earlier:
    kept[k]=reuse[earlier]['data'][k];src[k]='reuse:'+earlier
   else:src[k]=b
  x={k:o for k,o in x.items() if k not in kept}
  if x:
   z=infer(stage,b,pre+BOUNDARY+dump(x),stages.obj({k:schema['properties'][k] for k in x}),MODEL)
   kept.update(z['data'])
  assert valid(kept,schema)
  obj=dict(keys=terms,model=MODEL,data=kept,sources=src)
  if path(stage,b).exists():assert read(path(stage,b))==obj
  else:save(path(stage,b),obj)
  return len(x)
 with ThreadPoolExecutor(n) as pool:
  batches=[pool.submit(work,b) for b in BINS]
  try:log(stage,sum(f.result() for f in as_completed(batches)))
  except Exception:
   for f in batches:f.cancel()
   raise
if __name__=='__main__':
 for s in ['pairD','pairR','pairC','shortD','shortR','shortC']:
  if not all(path(s,b).exists() for b in BINS):run_small(s,int(os.getenv('WORKERS',2)))
