"""Inspect historical feedback and acceptance. No access to test queries or outcomes."""
from batchio import BINS,output,load,ROOT
from stages import sets
from materials import write
from collections import Counter
def main():
 table=[];ys=load('history_labels');gates=load('gate')
 for b,g in BINS.items():
  for a in ['D','R','U']:
   init=output('gen'+a,b);rev=output('rev'+a,b)
   for k in g:
    ix=sets(b)[k][a]
    y=''.join(ys[k][j] for j in ix);z=init[k]['guesses']
    assert len(y)==len(z)==(9 if a=='U' else 5)
    c=Counter(zip(y,z))
    table.append(dict(key=k,domain='tau' if b.startswith(('airline','retail')) else 'web' if b.startswith('web') else 'coding',
      arm=a,known=len(y)-y.count('?'),guesses=z,unknown_guess=c['0','?']+c['1','?'],fp=c['0','1'],fn=c['1','0'],exact_changed=int(rev[k]['checks']!=init[k]['checks']),accepted=int(gates[k][a]['accept']) if a!='U' else ''))
 assert len(table)==963
 result=[]
 for dom in ['all','tau','web','coding']:
  for arm in ['R','D','U']:
   rs=[r for r in table if r['arm']==arm and dom in ('all',r['domain'])]
   changed=[r for r in rs if r['exact_changed']]
   if arm!='U':assert not any(r['accepted'] and not r['exact_changed'] for r in rs)
   result.append(dict(group=dom,arm=arm,n=len(rs),known=sum(r['known'] for r in rs),unknown_guess=sum(r['unknown_guess'] for r in rs),
   fp=sum(r['fp'] for r in rs),fn=sum(r['fn'] for r in rs),rows_with_mismatch=sum(r['fp']+r['fn']>0 for r in rs),changed=len(changed),changed_with_mismatch=sum(r['fp']+r['fn']>0 for r in changed),
   accepted=sum(r['accepted'] for r in rs) if arm!='U' else '',accepted_with_mismatch=sum(r['accepted'] for r in rs if r['fp']+r['fn']>0) if arm!='U' else ''))
 write(ROOT/'feedback.csv',table);write(ROOT/'feedback_counts.csv',result)
 print('feedback',result[1])
if __name__=='__main__':main()
