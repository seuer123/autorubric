"""Paired comparisons on released condition outputs. No model or raw data needed."""
from pathlib import Path
import sys,csv,math,json,hashlib,functools,random
from collections import defaultdict,Counter
from statistics import mean
import numpy as np
ROOT=Path(__file__).resolve().parent
ARMS=['J','T','S','M','R','C','D','U','Rx','Dx','Rg','Dg','Rw','Dw','R2','C2','D2','Jrep','Grep','Da','Ra','Ca']
PRIMARY=[('Dg','J')]
SECOND=[('D','C'),('D','R'),('Dg','D'),('Dg','Rg')]
EXTRA=[('Da','D'),('Da','Ra'),('Da','Ca'),('Da','J'),('Dg','Dx'),('M','S'),('M','J'),('Dg','T'),('Dg','C'),('Dg','R'),('Dg','U'),('Dg','Dw'),('D2','C2'),('D2','R2'),('D2','D'),('Grep','Jrep'),('Jrep','J'),('Grep','Dg'),('D','J'),('Dx','D'),('Rg','R'),('U','J'),('Dw','J')]
def readfile(p):
 with (ROOT/p).open(newline='') as f:return list(csv.DictReader(f))
def writefile(p,rr):
 with (ROOT/p).open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rr[0]),lineterminator='\n');w.writeheader();w.writerows(rr)
def num(a,b):
 return round(float(a)*100/b,4) if b else ''
def exact(win,loss):
 n=win+loss
 return min(1.,2*sum(math.comb(n,k) for k in range(min(win,loss)+1))/(2**n))
def holm(arr,key='p'):
 ids=sorted(range(len(arr)),key=lambda i:arr[i][key]);acc=0.
 for j,i in enumerate(ids):
  acc=min(1.,max(acc,(len(arr)-j)*arr[i][key]));arr[i]['holm']=acc
def dataset():
 ref={r['key']:r for r in readfile('references.csv')};v=readfile('predictions.csv')
 assert len(ref)==len(v)==len(set(r['key'] for r in v))==321
 return [{**ref[r['key']],'target':int(ref[r['key']]['target']),**{a:int(r[a]) for a in ARMS}} for r in v]
@functools.lru_cache(12)
def boot(signature,cluster):
 # Counts of how often a question is drawn in each bootstrap iteration.
 n=len(signature);rng=np.random.default_rng(20261220)
 if not cluster:
  return rng.multinomial(n,np.ones(n)/n,size=10000).astype(np.int16)
 pos=defaultdict(lambda:defaultdict(list))
 for i,(dom,fam) in enumerate(signature):pos[dom][fam].append(i)
 mat=np.zeros((10000,n),dtype=np.int16)
 for dom,sub in sorted(pos.items()):
  keys=sorted(sub);samples=rng.multinomial(len(keys),np.ones(len(keys))/len(keys),size=10000)
  for j,k in enumerate(keys):mat[:,sub[k]]=samples[:,[j]]
 return mat
def ci(xx,data,cluster=False):
 tab=boot(tuple((e['domain'],e['family']) for e in data),cluster)
 # BLAS-free paired row sums, valid for repeated templates of unequal sizes.
 avg=np.einsum('ij,j->i',tab,np.asarray(xx,dtype=float))/tab.sum(axis=1)*100.
 x=np.quantile(avg,[.025,.975],method='inverted_cdf')
 return [round(float(t),4) for t in x]
def perf(data,a):
 n=len(data);cf=Counter((r['target'],r[a]) for r in data)
 tp,tn,fp,fn=(cf[x] for x in [(1,1),(0,0),(0,1),(1,0)])
 assert tp+tn+fp+fn==n
 ba=round(50*(tp/(tp+fn)+tn/(tn+fp)),4) if (tp+fn)*(tn+fp)>0 else ''
 return dict(method=a,n=n,correct=tn+tp,accuracy=num(tn+tp,n),balanced=ba,fp=fp,fn=fn,miss=num(fp,tn+fp),reject=num(fn,tp+fn),tp=tp,tn=tn)
def compare(data,a,b):
 x=[int(r[a]==r['target'])-int(r[b]==r['target']) for r in data];w=x.count(1);l=x.count(-1);n=len(data)
 lo,hi=ci(x,data);cl,ch=ci(x,data,True)
 return dict(a=a,b=b,n=n,win=w,loss=l,tie=n-l-w,delta=num(w-l,n),lo=lo,hi=hi,family_lo=cl,family_hi=ch,p=exact(w,l),holm='')
def grades(data,qa):
 result=[]
 for a in ['T','S','M','R','C','D','U','Ux','Rx','Dx','Rg','Dg','Rw','Dw']:
  s=[qa[r['key']] for r in data]
  def total(prop):return sum(int(q[a+'_'+prop]) for q in s)
  cover=total('covered');full=sum(int(x['obligations']) for x in s)
  macro=round(100*mean(int(q[a+'_covered'])/int(q['obligations']) for q in s),4)
  complete=sum(int(q[a+'_covered'])==int(q['obligations']) for q in s)
  result.append(dict(method=a,n=len(s),obligations=full,explicit=cover,coverage=num(cover,full),macro=macro,complete=complete,unsupported=total('limitation'),answer=total('answer'),checks=round(total('items')/len(s),3),words=round(total('words')/len(s),2)))
 return result
def main():
 d=dataset();q={r['key']:r for r in readfile('rubric_audit.csv')}
 ss={'all':d,**{s:[r for r in d if r['domain']==s] for s in ['tau','web','coding']},'unflagged':[r for r in d if not int(r['previous'])],'strict':[r for r in d if int(r['strict'])]}
 for k in ['nonempty','empty','exact_match','must_include']:
  s=[r for r in d if r['detail']==k]
  if s:ss[k]=s
 perfm=[];pairm=[];rub=[]
 for name,g in ss.items():
  pairs=[dict(group=name,kind='primary',**compare(g,*p)) for p in PRIMARY]
  sec=[dict(group=name,kind='secondary',**compare(g,*p)) for p in SECOND];holm(sec)
  more=[dict(group=name,kind='exploratory',**compare(g,*p)) for p in EXTRA]
  pairm.extend(pairs+sec+more)
  perfm.extend(dict(group=name,**perf(g,a)) for a in ARMS)
  rub.extend(dict(group=name,**r) for r in grades(g,q))
  if name in ('all','tau','web','coding'):
   print(name,len(g),[(a,perf(g,a)['correct']) for a in ARMS]);print('primary',pairs[0])
 writefile('scores.csv',perfm);writefile('comparisons.csv',pairm);writefile('rubric_scores.csv',rub)
 writefile('changed.csv',[{k:r[k] for k in ['key','task','domain','target']+ARMS} for r in d if r['Dg']!=r['J']])
 aux=[]
 for r in readfile('decisions.csv'):
  assert int(r['n'])==int(r['pos'])+int(r['neg'])
  decide=int(r['n'])>=2 and int(r['orig_fp'])>=int(r['rev_fp']) and int(r['orig_fn'])>=int(r['rev_fn']) and int(r['orig_fp'])+int(r['orig_fn'])>int(r['rev_fp'])+int(r['rev_fn'])
  assert decide==bool(int(r['accepted']))
  v=next(y for y in d if y['key']==r['key']);a=r['arm']
  assert v[a+'g']==v[a+'x' if decide else a]
  assert v[a+'w']==v[a+'x' if int(r['weighted']) else a]
 print('verified decisions and reports')
if __name__=='__main__':main()
