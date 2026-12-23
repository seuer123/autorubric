"""Exact bit-set dynamic program for trace selection, allowing missing observations.
Uses no execution outcomes and never chooses a rubric for the main model run.
"""
from itertools import combinations
def encode(votes):
 if not votes or not votes[0] or len({len(t) for t in votes})!=1 or any(set(r)-set('01?') for r in votes):
  raise ValueError('nonempty rectangular ternary matrix required')
 m=len(votes);labels=list(combinations(range(m),2))
 for col in zip(*votes):
  mask=0
  for j,v in enumerate(col):
   if v in '01':mask|=1<<(2*j+int(v))
  for j,(a,b) in enumerate(labels):
   if col[a]!='?' and col[b]!='?' and col[a]!=col[b]:
    mask|=1<<(2*m+j)
  yield mask
def dimensions(mask,m):
 return bin(mask>>(2*m)).count('1'),bin(mask&((1<<(2*m))-1)).count('1')
def run(votes,costs,cap=None):
 masks=list(encode(votes));m=len(votes);n=len(masks);b=2*m+m*(m-1)//2
 limit=min(n,max(2,b)) if cap is None else cap
 if len(costs)!=n or any(type(c)!=int or c<0 for c in costs) or limit<1 or limit>n:raise ValueError('lengths or cap')
 frontier=[{} for _ in range(limit+1)]
 frontier[0][0]=(0,());full=0;updates=0
 for i,mask in enumerate(masks):
  full|=mask
  for k in range(min(i+1,limit),0,-1):
   prev=frontier[k-1];now=frontier[k]
   for p,(c,ix) in prev.items():
    updates+=1;q=p|mask
    candidate=(c+costs[i],ix+(i,))
    if q not in now or candidate<now[q]:now[q]=candidate
 layers={}
 for k,states in enumerate(frontier):
  if not k:continue
  opt=max(dimensions(q,m) for q in states)
  best=min(val for q,val in states.items() if dimensions(q,m)==opt)
  layers[k]=dict(pairs=opt[0],states=opt[1],length=best[0],indices=best[1],count=len(states))
 first=next((k for k in range(2,limit+1) if full in frontier[k]),None)
 return dict(needed=dimensions(full,m),minimum=first,layers=layers,updates=updates,masks=sum(len(s) for s in frontier))
def certify(votes):
 # Construct at most p+1 columns if every decision is binary. Duplicate rows
 # need not be separated from each other. The result is a bound, not an optimum.
 rows=list(dict.fromkeys(votes))
 if len(rows[0])<2 or any('?' in row for row in rows):raise ValueError('need >=2 fully observed columns')
 n=len(rows[0]);indices=[]
 while True:
  pair=next(((a,b) for a,b in combinations(rows,2) if all(a[i]==b[i] for i in indices)),None)
  if not pair:break
  a,b=pair;indices.append(next(i for i in range(n) if a[i]!=b[i]))
 assert len(indices)<=len(rows)-1
 for r in rows:
  for state in sorted(set(r)):
   if all(r[i]!=state for i in indices):indices.append(r.index(state))
 for i in range(n):
  if len(indices)>=2:break
  if i not in indices:indices.append(i)
 assert 2<=len(indices)<=len(rows)+1
 return tuple(sorted(indices))
