"""Mechanically check the two constant rows construction against the independent score."""
from enumerate_sets import read,describe,itertools
from collections import Counter
def verify(v,idx):
 pairs,states=describe(v,idx)
 rows=v+['0'*len(v[0]),'1'*len(v[0])]
 q=0;w=2*len(v)+1
 for j,k in itertools.combinations(range(len(rows)),2):
  if j==len(v):continue
  if any(rows[j][i]!=rows[k][i] and '?' not in (rows[j][i],rows[k][i]) for i in idx):
   q+=1 if k>=len(v) else w
 assert divmod(q,w)==(pairs,states)
 return (pairs,states),q
if __name__=='__main__':
 count=0
 for r in read('signals.csv'):
  v=r['votes'].split('|')
  for n in range(2,6):
   out=[verify(v,idx) for idx in itertools.combinations(range(9),n)]
   assert sorted(out,key=lambda x:x[1])==sorted(out)
   count+=len(out)
 assert count==119412
 print(count,'weighted objectives match')
