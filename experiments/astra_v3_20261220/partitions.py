"""Descriptive check of outcome availability on either side of historical splitting."""
from enumerate_sets import read,save,known
from itertools import combinations
from collections import Counter
def main():
 y={v['key']:v['outcomes'] for v in read('signals.csv')}
 sel=read('selection5.csv')
 ix={(z['key'],z['arm']):z for z in read('feedback.csv')}
 universe=set(range(9));sub=list(combinations(range(9),5))
 audit=[];summary=[]
 for z in sel:
  k=z['key'];x=y[k];mat={}
  counts=Counter((known(x,t),known(x,universe-set(t))) for t in sub)
  possible=int(x.count('1')>=2 and x.count('0')>=2)
  assert bool(counts[1,1])==bool(possible)
  v=dict(key=k,domain=z['domain'],possible=possible,choices=counts[1,1])
  for a in 'RCDMS':
   q={int(n)-1 for n in z[a+'_set'][1:]}
   left,right=known(x,q),known(x,universe-q)
   assert left==int(z[a+'_hist']) and left*right<=possible
   v[a+'_write']=left;v[a+'_hold']=right;v[a+'_both']=left*right
   if a in 'DR':v[a+'_accept']=int(ix[k,a]['accepted'])
  audit.append(v)
 for dom in ('all','tau','web','coding'):
  group=[v for v in audit if dom=='all' or v['domain']==dom]
  for a in 'RCDMS':
   row=dict(group=dom,arm=a,n=len(group),feasible=sum(v['possible'] for v in group),write=sum(v[a+'_write'] for v in group),hold=sum(v[a+'_hold'] for v in group),both=sum(v[a+'_both'] for v in group),accept_both_labels_in_hold='')
   if a in 'RD':row['accept_both_labels_in_hold']=sum(v[a+'_accept']*v[a+'_hold'] for v in group)
   summary.append(row)
   if dom=='all':print(row)
 save('partition_summary.csv',summary)
if __name__=='__main__':main()
