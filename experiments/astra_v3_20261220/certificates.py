"""Short lower-bound certificates for retaining both observed feature sets.

No labels or predictions are involved. Trajectories and conditions are numbered
from 1. S2=1 is the state "row 2 passes", P1.3 separates rows 1 and 3.
Integer weights divided by capacity give a feasible dual set cover solution.
"""
from itertools import combinations,product
from functools import lru_cache
from collections import Counter
from enumerate_sets import read,save

def supports(votes):
 n=len(votes[0])
 assert n>=2 and all(len(u)==n and set(u)<=set('01?') for u in votes)
 out={}
 for a,u in enumerate(votes,1):
  for b in '01':
   w=tuple(i for i,x in enumerate(u) if x==b)
   if w:out[f'S{a}={b}']=w
 for (a,u),(b,t) in combinations(enumerate(votes,1),2):
  w=tuple(i for i,(x,y) in enumerate(zip(u,t)) if {x,y}=={'0','1'})
  if w:out[f'P{a}.{b}']=w
 return out

def certificate(votes,cap=1):
 assert cap in (1,2)
 cnt=len(votes[0]);all_features=supports(votes)
 # A feature supported by a superset can have its weight moved to the
 # smaller feature without increasing the load on any column.
 unique={}
 for name,w in all_features.items():unique.setdefault(w,name)
 keep=[w for w in unique if not any(set(y)<set(w) for y in unique)]
 feats=[unique[w] for w in sorted(keep,key=lambda w:(len(w),w))]
 @lru_cache(None)
 def best(j,rooms):
  if j==len(feats):return 0,()
  f=feats[j];cols=all_features[f]
  opts=[]
  for unit in range(min(rooms[i] for i in cols)+1):
   more,terms=best(j+1,tuple(x-(unit if i in cols else 0) for i,x in enumerate(rooms)))
   opts.append((unit+more,(((f,unit),)+terms if unit else terms)))
  return max(opts)
 total,terms=best(0,(cap,)*cnt)
 weight=dict(terms)
 load=[sum(weight.get(f,0) for f,w in all_features.items() if i in w) for i in range(cnt)]
 assert total==sum(weight.values()) and 0<=max(load)<=cap
 return total,(total+cap-1)//cap,weight,load

def check_certificate(votes,selected,cap,total,weight,load):
 features=supports(votes)
 assert all(k in features and 0<b<=cap for k,b in weight.items())
 assert sum(weight.values())==total
 assert len(set(selected))==len(selected)>=2
 for f,w in features.items():assert any(i in w for i in selected)
 for i,li in enumerate(load):
  acc=0
  for name,x in weight.items():
   if i in features[name]:acc+=x
  assert acc==li and 0<=li<=cap
 assert len(selected)>=max(2,(total+cap-1)//cap)
def test():
 for row in product('10?',repeat=6):
  y=[''.join(row[:3]),''.join(row[3:])]
  features=supports(y);masks=list(features.values())
  for c in (1,2):
   total,b,wt,load=certificate(y,c)
   possible=[sum(z) for z in product(range(c+1),repeat=len(masks)) if all(sum(x for x,F in zip(z,masks) if i in F)<=c for i in range(3))]
   assert total==max(possible)
   for s in combinations(range(3),2):
    if all(set(s)&set(w) for w in masks):check_certificate(y,s,c,total,wt,load)
   check_certificate(y,range(3),c,total,wt,load)
 # With n=4, constraints requiring one witness among each pair of columns
 # need at least three choices. The half-integral lower bound can still be loose.
 full=list(combinations(range(4),2))
 v=[''.join('1' if i in p else '?' for i in range(4)) for p in full]
 assert all(certificate(v,c)[1]==2 for c in (1,2))
 assert not any(all(set(w)&set(S) for w in supports(v).values()) for S in combinations(range(4),2))
 print('verified certificates against exhaustive weight assignments for 729 matrices and one strict-gap example')
def main():
 opts={r['key']:r for r in read('adaptive_selection.csv')};rows=[]
 for r in read('signals.csv'):
  k=r['key'];a=opts[k];votes=r['votes'].split('|')
  selected=tuple(int(s)-1 for s in a['D_set'][1:])
  assert len(selected)==int(a['n'])
  results=[certificate(votes,c) for c in (1,2)]
  for c,z in enumerate(results,1):check_certificate(votes,selected,c,z[0],z[2],z[3])
  assert results[0][0]*2<=results[1][0]
  c=1 if max(2,results[0][1])==len(selected) else 2
  total,b,wt,load=results[c-1]
  single=''.join(str(i+1) for i in range(len(votes[0])) if all(i in w for w in supports(votes).values()))
  rows.append(dict(key=k,domain=a['domain'],singleton=single,complete=int('?' not in r['votes']),minimum=len(selected),disjoint=results[0][1],
    half_ceiling=results[1][1],cap=c,total=total,certified=int(max(2,b)==len(selected)),features='|'.join(f'{f}:{x}' for f,x in wt.items()),
    load=''.join(map(str,load)),selected=a['D_set']))
 assert len(rows)==len(opts)==321
 save('certificates.csv',rows)
 print('lower bounds',Counter((r['minimum'],r['disjoint'],r['half_ceiling']) for r in rows))
 print('certified',sum(r['certified'] for r in rows),'total',len(rows))
 print('need more than disjoint lower bound incl minimum 2',[r for r in rows if r['cap']==2])
if __name__=='__main__':
 import sys
 if '--test' in sys.argv:test()
 else:main()
