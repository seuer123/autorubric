"""Smallest k >= 2 preserving both state and pair features for every question."""
from pipeline import *
from materials import rows,write
from selectset import choose,signature
from itertools import combinations
from prompts import PROMPTS
from collections import Counter
def minimal(key,matrix):
 rowsig=signature(matrix)
 need=[len(set.union(*(s[z] for s in rowsig))) for z in range(2)]
 for k in range(2,len(rowsig)+1):
  found=choose(key,matrix,k)
  if found['D']['d']==need[1] and found['D']['c']==need[0]:
   got={a:found[a]['idx'] for a in 'DCR'}
   for z in range(2):
    assert set.union(*(rowsig[j][z] for j in got['D']))==set.union(*(q[z] for q in rowsig))
   return got,need
 raise ValueError('no full representation')
def design():
 out={};rec=[];z=load('history')
 for b,g in BINS.items():
  preds=output('map',b)
  for k in g:
   m=[r['votes'] for r in preds[k]['criteria']]
   ix,need=minimal(k,m);out[k]=ix;n=len(ix['D'])
   row=dict(key=k,domain='tau' if AREA[k] in ('airline','retail') else AREA[k],n=n,states=need[0],pairs=need[1])
   for a in 'DCR':
    row[a+'_set']='t'+''.join(str(i+1) for i in ix[a])
    row[a+'_length']=sum(len(z[k]['samples'][j]) for j in ix[a])
   row['full_length']=sum(map(len,z[k]['samples']))
   rec.append(row)
 assert len(rec)==321
 save(PRIVATE/'adaptive.json',out)
 write(ROOT/'adaptive_selection.csv',rec)
 print('adaptive counts',Counter(x['n'] for x in rec),'total',sum(x['n'] for x in rec),'characters',sum(x['D_length'] for x in rec))
def in_packet(s,k,ix):
 if s.startswith('fit'):
  hs=load('history')
  return {'task':hs[k]['goal'],'attempts':[hs[k]['samples'][j] for j in ix[k][s[-1]]]}
 q=load('queries')[k]
 return {'task':q['goal'],'execution':q['obs'],'checklist':output('fit'+s[-1],BATCH_OF[k])[k]['checks']}
def prepare(s,model=MODEL):
 ix=load('adaptive')
 mode=s[:-1];arm=s[-1]
 assert mode in ('fit','adapt')
 early=[mode+v for v in 'DRC'[:'DRC'.index(arm)]]
 seen={p:{b:read(path(p,b)) for b in BINS} for p in early}
 batch=collections.defaultdict(list);info={}
 for k,b in BATCH_OF.items():
  n=len(ix[k]['D']);g=AREA[k];item=in_packet(s,k,ix);q=sha(dump([model,mode,g,item]))
  old=next((p for p in early if seen[p][b]['keys'][k]==q),None)
  if n in (2,5):
   old={('fit',2):'pair',('fit',5):'gen',('adapt',2):'short',('adapt',5):'judge'}[mode,n]+arm
   # Identical selected indices and bytes: only execution mode has changed.
   if mode=='fit':
    if n==2:
     from small import smaller
     assert smaller(b)[k][arm]==ix[k][arm]
    else:assert stages.sets(b)[k][arm]==ix[k][arm]
   else:assert item['checklist']==output(('pair' if n==2 else 'gen')+arm,b)[k]['checks']
  info[k]=[q,old,'']
  if not old:batch[(g,n if mode=='fit' else 0)].append((k,item))
 pending={}
 for (g,n),pairs in batch.items():
  size=max(len(t) for b,t in BINS.items() if AREA[t[0]]==g)
  kind='judge'
  if n:
   kind='gen'+str(n)
   PROMPTS[kind]=(PROMPTS['gen5'][0].replace('The 5 historical',f'The {n} historical').replace('5-character string',f'{n}-character string'),stages.obj({'checks':stages.checks,'guesses':stages.bits(n,True)}))
  for j in range(0,len(pairs),size):
   sub=dict(pairs[j:j+size]);name=g+str(n)+'x'+str(j//size)
   pending[name]=stages.build(kind,g,load('policies')[g],sub)
   for k in sub:info[k][2]=name
 return info,pending
def exec_arm(s,workers):
 info,pending=prepare(s)
 log(s,len(pending),'calls',sum(int(not o) for k,(q,o,c) in info.items()),'new tasks')
 with ThreadPoolExecutor(workers) as pool:
  jobs={pool.submit(infer,s,name,t,sc,MODEL):name for name,(t,sc) in pending.items()}
  try:z={jobs[f]:f.result()['data'] for f in as_completed(jobs)}
  except Exception:
   for f in jobs:f.cancel()
   raise
 for b,ks in BINS.items():
  d={};src={}
  for k in ks:
   q,old,name=info[k]
   d[k]=output(old,b)[k] if old else z[name][k]
   src[k]='reuse:'+old if old else name
  save(path(s,b),dict(data=d,keys={k:info[k][0] for k in ks},sources=src,model=MODEL))
if __name__=='__main__':
 if sys.argv[1]=='plan':design()
 elif sys.argv[1]=='run':
  for s in ['fitD','fitR','fitC','adaptD','adaptR','adaptC']:
   if not all(path(s,b).exists() for b in BINS):exec_arm(s,int(os.getenv('WORKERS',2)))
