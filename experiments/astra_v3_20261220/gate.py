"""Acceptance rule with a four-history internal check. No evaluation queries."""
from collections import Counter
from fractions import Fraction as F
from batchio import load,output,BINS
from stages import sets,getchecks
def count(actual,pred):
 if not(len(actual)==len(pred)==4 and set(actual)<=set('01?') and set(pred)<=set('01')):raise ValueError('invalid four-case input')
 n=Counter(zip(actual,pred))
 return dict(pos=actual.count('1'),neg=actual.count('0'),fp=n['0','1'],fn=n['1','0'])
def accept(actual,base,proposal):
 x=count(actual,base);y=count(actual,proposal)
 if x['pos']+x['neg']<2:return False,'insufficient'
 a,b=x['fp']-y['fp'],x['fn']-y['fn']
 if min(a,b)>=0 and a+b>0:return True,'improved'
 if a==b==0:return False,'same_counts'
 if min(a,b)<0<max(a,b):return False,'tradeoff'
 return False,'worse'
def quality_score(y,coverage,checks):
 length=F(min(120,sum(len(r.split()) for r in checks)),120)
 miss=F(y['fp'],max(1,y['neg']))
 reject=F(y['fn'],max(1,y['pos']))
 return (35*coverage-30*miss-30*reject-5*length)/100
def item(b,k,a):
 if a not in ('R','D'):raise ValueError(a)
 row=sets(b)[k]; ids=row[a]
 excluded=sorted(set(range(9))-set(ids))
 y=load('history_labels')[k]
 true=''.join(y[x] for x in excluded)
 p=output('cal'+a,b)[k]['verdicts']
 q=output('cal'+a+'x',b)[k]['verdicts']
 win,reason=accept(true,p,q)
 return dict(key=k,arm=a,train=ids,held=excluded,known=4-true.count('?'),verdicts0=p,verdicts1=q,
  orig=count(true,p),rev=count(true,q),accept=win,reason=reason)
def joint(g,c0,c1,r0,r1):
 score0=quality_score(g['orig'],c0,r0)
 score1=quality_score(g['rev'],c1,r1)
 return dict(score0=float(score0),score1=float(score1),weighted=(g['known']>=2 and score1>score0))
def freeze():
 from inference import PRIVATE,save,sha,dump
 z={k:{a:item(b,k,a) for a in 'RD'} for b,ids in BINS.items() for k in ids}
 print('gate freeze',len(z),sha(dump(z)))
 for a in 'RD':print(a,Counter(x[a]['reason'] for x in z.values()))
 p=PRIVATE/'gate.json'
 if p.exists():assert z==load('gate')
 else:save(p,z)
if __name__=='__main__':freeze()
