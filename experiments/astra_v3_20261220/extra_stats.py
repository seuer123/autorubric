"""Secondary and exploratory checks. The historical mode needs no held-out outcomes."""
import analysis as az
from pathlib import Path
import csv,sys,collections,hashlib,math,json
from statistics import mean
from itertools import product
from fractions import Fraction as F
from analysis import readfile,writefile,ROOT,perf,compare,ci,holm
BASIC=['all','tau','web','coding']
def groups(data):
 return {g:[z for z in data if g=='all' or z['domain']==g] for g in BASIC}
def by_key(name):return {z['key']:z for z in readfile(name)}
def historical():
 cache=[]
 for n in range(2,6):
  base=readfile(f'selection{n}.csv')
  for name,ds in groups(base).items():
   for key in ('_hist','_ne'):
    data=[{**r,'family':r['key'],'target':1,**{a:int(r[a+key]) for a in ('RCDMS' if n==5 else 'RCD')}} for r in ds]
    pending=[('D','C'),('D','R'),('C','R')]+([('M','S'),('D','M'),('C','M')] if n==5 else [])
    for a,b in pending:
     yy={k:v for k,v in compare(data,a,b).items() if k not in ('family_lo','family_hi','holm')}
     cache.append(dict(group=name,k=n,ignore_empty=int(key=='_ne'),left=sum(z[a] for z in data),right=sum(z[b] for z in data),**yy))
 writefile('history_pairs.csv',cache)
 for row in cache:
  if row['k']==5 and row['a']=='M' and not row['ignore_empty']:print(row)
def flag(x):return int(bool(int(x)))
def extra():
 # Check analysis inputs even in the reduced reproducibility bundle.
 lock=json.loads((ROOT/'predictions.lock.json').read_text())
 for nm,d in lock.items():
  p=ROOT/nm
  if p.exists():assert hashlib.sha256(p.read_bytes()).hexdigest()==d
  else:assert nm in ('final_rules.json','gate.json')
 data=az.dataset(); scores=by_key('rubric_audit.csv')
 by5=by_key('selection5.csv');by2=by_key('selection2.csv')
 ob=by_key('adaptive_selection.csv');assert len(ob)==len(data)
 dic={(z['key'],z['arm']):z for z in readfile('decisions.csv')};assert len(dic)==642
 cases=[];layers=[];rep=[];extra=[];audit=[];quality=[];breakdown=[];dmat=[]
 def sign(r,a,b):
  return int(r[a]==r['target'])-int(r[b]==r['target'])
 for z in data:
  k=z['key'];a=sign(z,'Dg','J');b=sign(z,'Grep','Jrep')
  cases.append(dict(key=k,task=z['task'],domain=z['domain'],first=a,repeat=b,direct_flip=int(z['Jrep']!=z['J']),main_flip=int(z['Grep']!=z['Dg']),
   selected_different=by5[k]['distinct'],edited=dic[k,'D']['accepted'],history_polarity=by5[k]['D_hist'],nonzero_disagreement=int(by5[k]['available'])>0))
 for name,ds in groups(data).items():
  pop=[e for e in cases if name=='all' or e['domain']==name]
  changes=collections.Counter((w['first'],w['repeat']) for w in pop)
  rep.append(dict(group=name,n=len(ds),direct_flip=sum(z['direct_flip'] for z in pop),main_flip=sum(z['main_flip'] for z in pop),
     **{f'{s}_{t}':changes[a,b] for a,s in zip((-1,0,1),['worse','same','better']) for b,t in zip((-1,0,1),['worse','same','better'])}))
  for arm in ['R','D']:
   logs=[dic[z['key'],arm] for z in ds];counter=collections.Counter(z['reason'] for z in logs)
   def cnt(key):return sum(int(z[key]) for z in logs)
   accepted=[r for r in ds if flag(dic[r['key'],arm]['accepted'])]
   audit.append(dict(group=name,arm=arm,n=len(logs),known=cnt('n'),pos=cnt('pos'),neg=cnt('neg'),orig_fp=cnt('orig_fp'),orig_fn=cnt('orig_fn'),rev_fp=cnt('rev_fp'),rev_fn=cnt('rev_fn'),
   accepted=len(accepted),weighted=cnt('weighted'),internal_errors_avoided=sum(int(z['orig_fp'])+int(z['orig_fn'])-int(z['rev_fp'])-int(z['rev_fn']) for z in logs if flag(z['accepted'])),
   to_correct=sum(sign(z,arm+'x',arm)==1 for z in accepted),to_wrong=sum(sign(z,arm+'x',arm)==-1 for z in accepted),
   **{q:counter[q] for q in ['insufficient','same_counts','tradeoff','worse','improved']}))
   for choice in ['accepted','weighted']:
    for take in (0,1):
     ps=[z for z in ds if flag(dic[z['key'],arm][choice])==take]
     if not ps:continue
     breakdown.append(dict(group=name,arm=arm,criterion=choice,chosen=take,**compare(ps,arm+'x',arm)))
  for a,b in [('Dg','J'),('D','C'),('D2','C2'),('M','S'),('Dg','D'),('Da','D'),('Grep','Jrep')]:
   flips=collections.Counter((z['target'],sign(z,a,b)) for z in ds)
   dmat.append(dict(group=name,a=a,b=b,n=len(ds),success_corrected=flips[1,1],success_spoiled=flips[1,-1],failure_corrected=flips[0,1],failure_spoiled=flips[0,-1],
    same=int(flips[1,0]+flips[0,0]),both_right=sum(r[a]==r[b]==r['target'] for r in ds),both_wrong=sum(r[a]==r[b]!=r['target'] for r in ds)))
  for a,b in [('Dg','T'),('D','T'),('D','R'),('D','C'),('Dg','D'),('Dg','Dx'),('M','S'),('Dg','Ux')]:
   # QA macro coverage, matched by task. Ux denotes the reflected version.
   diffs=[]
   for r in ds:
    v=scores[r['key']]
    diffs.append(F(int(v[a+'_covered'])-int(v[b+'_covered']),int(v['obligations'])))
   lo,hi=ci(diffs,ds);cl,ch=ci(diffs,ds,True)
   quality.append(dict(group=name,a=a,b=b,n=len(ds),better=sum(v>0 for v in diffs),worse=sum(v<0 for v in diffs),
                 delta=round(float(mean(diffs)*100),5),lo=lo,hi=hi,family_lo=cl,family_hi=ch))
  for a,b,select in [('D','C',by5),('D','R',by5),('D2','C2',by2),('D2','R2',by2),('Da','Ca',ob),('Da','Ra',ob),('M','S',by5)]:
   diff=[z for z in ds if select[z['key']][a[0]+'_set']!=select[z['key']][b[0]+'_set']]
   assert all(r[a]==r[b] for r in ds if r not in diff)
   if diff:layers.append(dict(group=name,all=len(ds),**compare(diff,a,b)))
 for tag,fn in [('customer_stop',lambda z:z['detail']=='customer_stop'),('transfer',lambda z:z['detail']=='transfer'),('airline',lambda z:z['task'].startswith('tau-airline-')),('retail',lambda z:z['task'].startswith('tau-retail-')),('exclude_empty',lambda z:z['detail']!='empty'),('no_disagreement',lambda z:int(by5[z['key']]['available'])==0),('disagreement',lambda z:int(by5[z['key']]['available'])>0),('history_polarity',lambda z:flag(by5[z['key']]['D_hist'])),('history_one_side',lambda z:not flag(by5[z['key']]['D_hist'])),('two_suffice',lambda z:int(ob[z['key']]['n'])==2),('more_than_two',lambda z:int(ob[z['key']]['n'])>2)]:
  sub=[z for z in data if fn(z)]
  if sub:
   for a,b in [('Dg','J'),('Dg','D'),('Da','D'),('D','C')]:
    extra.append(dict(group=tag,left=perf(sub,a)['correct'],right=perf(sub,b)['correct'],**compare(sub,a,b)))
 for name,x in [('repeat_by_task',cases),('repeat_counts',rep),('conditional_comparisons',extra),('gate_counts',audit),('gate_effects',breakdown),('error_directions',dmat),('different_selection',layers),('quality_paired',quality)]:writefile(name+'.csv',x)
 print('repeat',rep[0])
 print('gates',audit[:2])
 print('directions',dmat[0])
if __name__=='__main__':
 if sys.argv[1]=='history':historical()
 elif sys.argv[1]=='final':extra()
 else:raise ValueError('history or final')
