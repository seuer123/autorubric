from collections import defaultdict
from statistics import mean
from audit import *
def compute(rows):
 out={}
 for cohort in ('old18','published47'):
  group=[r for r in rows if r['cohort']==cohort];res={}
  for gate in (0,1,2):
   cuts={}
   for endpoints in [('R',),('C','R')]:
    cells=defaultdict(list)
    for r in group:
     flag=any(x['state']=='contradiction' and r['support_gate'][x['family']]>=gate for x in r['observed'])
     for ep in endpoints:
      b=r[ep+'_baseline'];target=r[ep+'_reference'];score='violated' if ep=='R' and b is not None and flag else b
      cells[r['task']].append((target,b,score))
    a={};pool=[v for vs in cells.values() for v in vs]
    for sign,valid in [('miss',['violated']),('false_penalty',['satisfied','not_applicable'])]:
     def d(ys):
      host=[(r,b,s) for r,b,s in ys if r in valid]
      if not host:return None
      return sum((s=='violated')-(b=='violated') for r,b,s in host)/len(host)
     ds=[val for vs in cells.values() if (val:=d(vs)) is not None]
     a[sign]={'denominator_cells':sum(r in valid for r,b,s in pool),'effective_tasks':len(ds),'pooled_change':d(pool),'task_macro_change':mean(ds) if ds else None,'direction':'positive means miss reduction' if sign=='miss' else 'positive means extra false penalties'}
    cuts['+'.join(endpoints)]=a
   res[str(gate)]=cuts
  out[cohort]=res
 return out
if __name__=='__main__':dump(D/'historical_overlay.json',compute(load(D/'rows.json')))
