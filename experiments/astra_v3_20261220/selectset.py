"""Exact cardinality-constrained selection on definite candidate disagreements."""
from itertools import combinations
from inference import sha
def signature(preds):
 if not preds or not all(len(x)==9 and set(x)<=set('10?') for x in preds):raise ValueError('bad decision matrix')
 rows=[]
 for i in range(9):
  obs={(j,z[i]) for j,z in enumerate(preds) if z[i] in '01'}
  diffs={(j,k) for j,k in combinations(range(len(preds)),2) if {preds[j][i],preds[k][i]}=={'1','0'}}
  rows.append((obs,diffs))
 return rows
def choose(key,preds,k=5):
 r=signature(preds)
 if k<1 or k>9:raise ValueError(k)
 def measure(subset):
  x,y=zip(*(r[i] for i in subset))
  c,d=len(set.union(*x)),len(set.union(*y))
  return dict(idx=list(subset),c=c,d=d,tie=sha('astra.v3.seed0.'+key+'.'+''.join(map(str,subset))))
 allsets=[measure(s) for s in combinations(range(9),k)]
 base=min(allsets,key=lambda z:z['tie'])
 c=max(sorted(allsets,key=lambda z:z['tie']),key=lambda a:a['c'])
 d=max(sorted(allsets,key=lambda z:z['tie']),key=lambda a:(a['d'],a['c']))
 return dict(R=base,C=c,D=d,mean_d=sum(z['d'] for z in allsets)/len(allsets),max_d=len(set.union(*(z[1] for z in r))),ties=sum(z['d']==d['d'] for z in allsets))
