"""Independent, historical material diagnostics only. Never the final outcome."""
from batchio import BINS,output,load,path
from inference import PRIVATE,ROOT,save,sha,dump
from materials import rows,write
from selectset import choose,signature
from itertools import combinations
from statistics import mean
from collections import Counter,defaultdict
def reference(key,notempty=False):
 y=load('history_labels')[key]
 if notempty:y=''.join(a if b=='1' else '?' for a,b in zip(y,load('submitted')[key]))
 return y
def hist(y,ix):
 return int({'1','0'}<=set(y[j] for j in ix))
def one(k,b,preds,budget,meta):
 opt=choose(k,preds,budget)
 ref=reference(k)
 ref2=reference(k,True)
 r=signature(preds)
 h=load('history')[k]
 row=dict(key=k,task=meta['task'],domain=meta['domain'],budget=budget,nvariants=len(preds),signatures=len(set(preds)),available=opt['max_d'],distinct=int(opt['D']['idx']!=opt['C']['idx']),changed_random=int(opt['D']['idx']!=opt['R']['idx']),nopt=opt['ties'],known=9-ref.count('?'),mean_d=opt['mean_d'],nchoices=0)
 arms={a:opt[a]['idx'] for a in 'RCD'}
 if budget==5:arms.update(M=h['multi'],S=h['single'])
 allsets=list(combinations(range(9),budget))
 row.update(nchoices=len(allsets),mean_hist=mean(hist(ref,i) for i in allsets),mean_hist_ne=mean(hist(ref2,i) for i in allsets))
 for a,ix in arms.items():
  row[a+'_set']='t'+''.join(str(i+1) for i in ix)
  row[a+'_d']=len(set.union(*(r[i][1] for i in ix)))
  row[a+'_c']=len(set.union(*(r[i][0] for i in ix)))
  row[a+'_hist']=hist(ref,ix)
  row[a+'_ne']=hist(ref2,ix)
  row[a+'_length']=sum(len(h['samples'][i]) for i in ix)
 assert row['D_d']>=row['C_d'] and row['D_d']>=row['R_d']
 assert (row['D_d']>row['C_d'])==bool(row['distinct'])
 return row
def analyze(alltasks=True):
 meta={r['key']:r for r in rows(PRIVATE/'keys.csv')};out=[]
 for b,ids in BINS.items():
  if not alltasks and not path('map',b).exists():continue
  m=output('map',b)
  for k in ids:
   ps=[x['votes'] for x in m[k]['criteria']]
   for j in (2,3,4,5):out.append(one(k,b,ps,j,meta[k]))
 if alltasks:
  assert len(out)==1284
  for j in (2,3,4,5):
   write(ROOT/('selection%d.csv'%j),[r for r in out if r['budget']==j])
 sm={}
 for dom in ('all','tau','web','coding'):
  for j in (2,3,4,5):
   g=[r for r in out if r['budget']==j and dom in (r['domain'],'all')]
   if not g:continue
   a={k:sum(r[k] for r in g) for k in g[0] if k.endswith(('_hist','_ne','_d','_length')) or k in ('available','changed_random','distinct','nchoices')}
   a.update(n=len(g),any_pair=sum(r['available']>0 for r in g),single_variant=sum(r['nvariants']==1 for r in g),unique_predictions=sum(r['signatures']>1 for r in g))
   sm[dom+str(j)]=a
   if j in [2,5] or dom=='all':print(dom,j,'n',a['n'],'pair',a['any_pair'],'DvsC',a['distinct'],'DvsR',a['changed_random'],'avg/R/C/D',*[round(a[k],2) for k in ['mean_hist','R_hist','C_hist','D_hist']])
 if alltasks:save(ROOT/'history_summary.json',sm)
 return out
if __name__=='__main__':analyze()
