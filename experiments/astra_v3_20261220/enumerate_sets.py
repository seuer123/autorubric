"""Dataset-only check. Enumerates subsets directly, without importing the selection code."""
import csv,hashlib,itertools,statistics,collections,math
from pathlib import Path
from statistics import mean
BASE=Path(__file__).resolve().parent
def read(n):
 with (BASE/n).open(newline='') as f:return list(csv.DictReader(f))
def save(n,z):
 with (BASE/n).open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(z[0]),lineterminator='\n');w.writeheader();w.writerows(z)
def describe(votes,indices):
 keep=[set(a[i] for i in indices)&{'1','0'} for a in votes]
 differ=sum(any((a[i],b[i]) in [('1','0'),('0','1')] for i in indices) for a,b in itertools.combinations(votes,2))
 return differ,sum(map(len,keep))
def known(y,ix):return int({'0','1'}.issubset({y[i] for i in ix}))
def optima(k,votes,n):
 full=list(itertools.combinations(range(9),n))
 data={ix:describe(votes,ix) for ix in full}
 d=max(data.values());c=max(x[1] for x in data.values())
 return data,dict(R=full,C=[ix for ix in full if data[ix][1]==c],D=[ix for ix in full if data[ix]==d])
def name(ix):return 't'+''.join(str(i+1) for i in ix)
def choose(k,options):
 return min(options,key=lambda ix:hashlib.sha256(('astra.v3.seed0.'+k+'.'+''.join(map(str,ix))).encode()).digest())
def main():
 dataset=read('signals.csv')
 lookup={(z['key'],n):z for n in range(2,6) for z in read(f'selection{n}.csv')}
 ad={z['key']:z for z in read('adaptive_selection.csv')}
 assert len(lookup)==321*4 and len(dataset)==len(ad)==321
 details=[];counts=collections.Counter();min_counts=collections.Counter()
 for item in dataset:
  k=item['key'];z=item['votes'].split('|');y=item['outcomes'];em=item['nonempty']
  lens=list(map(int,item['lengths'].split('|')))
  assert all(len(r)==9 and set(r)<=set('01?') for r in z+[y])
  yn=''.join(a if e=='1' else '?' for a,e in zip(y,em));needed=describe(z,range(9));reached=False
  assert len(z)<=4 and len(em)==len(lens)==9
  for n in range(2,6):
   orig=lookup[k,n];data,groups=optima(k,z,n)
   counts[n]+=len(data);cell=dict(key=k,domain=orig['domain'],n=n)
   if n==5:
    for tag in 'MS':groups[tag]=[tuple(int(c)-1 for c in item[tag][1:])]
   for tag,opts in groups.items():
    selected=choose(k,opts)
    assert name(selected)==orig[tag+'_set']
    assert data[selected]==(int(orig[tag+'_d']),int(orig[tag+'_c']))
    assert known(y,selected)==int(orig[tag+'_hist']) and known(yn,selected)==int(orig[tag+'_ne'])
    assert int(orig[tag+'_length'])==sum(lens[i] for i in selected)
    if tag in 'RCD':
     cell[tag+'_ties']=len(opts)
     cell[tag+'_pairs']=mean(data[ix][0] for ix in opts)
     cell[tag+'_states']=mean(data[ix][1] for ix in opts)
     cell[tag+'_hist']=mean(known(y,ix) for ix in opts)
     cell[tag+'_ne']=mean(known(yn,ix) for ix in opts)
   if not reached and needed==max(data.values()):
    reached=True;min_counts[n]+=1
    assert n==int(ad[k]['n'])
    assert needed==(int(ad[k]['pairs']),int(ad[k]['states']))
    for tag in 'RCD':
     assert ad[k][tag+'_set']==orig[tag+'_set']
     assert ad[k][tag+'_length']==orig[tag+'_length']
   details.append(cell)
  assert reached
 save('tie_details.csv',details);out=[]
 for dom in ['all','tau','web','coding']:
  for n in range(2,6):
   pop=[e for e in details if e['domain'] in (dom,) or dom=='all']
   pop=[e for e in pop if e['n']==n]
   row=dict(group=dom,n=n,tasks=len(pop))
   for tag in 'RCD':
    row[tag+'_multiple']=sum(e[tag+'_ties']>1 for e in pop)
    row[tag+'_pairs']=round(sum(e[tag+'_pairs'] for e in pop),5)
    row[tag+'_states']=round(sum(e[tag+'_states'] for e in pop),5)
    row[tag+'_hist']=round(100*mean(e[tag+'_hist'] for e in pop),5)
    row[tag+'_ne']=round(100*mean(e[tag+'_ne'] for e in pop),5)
   out.append(row)
   if dom=='all':print('k',n,[(a,row[a+'_multiple'],row[a+'_pairs'],row[a+'_hist']) for a in 'RCD'])
 save('tie_summary.csv',out)
 print('checked',dict(counts),'subsets',sum(counts.values()),'min k',dict(min_counts))
if __name__=='__main__':main()
