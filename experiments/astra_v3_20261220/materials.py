"""Rebuild fixed public evidence. The selector never receives benchmark outcomes."""
from inference import ROOT,PRIVATE,read,save,sha,dump
from pathlib import Path
import csv, re, itertools, statistics,sys,collections
V=ROOT.parent/'paired_v2_20261214'
T=ROOT.parent/'trajectories_v1_20261214'
RUNS=T/'private/runs'
sys.path.insert(0,str(T))
import blind_inputs as bi
def rows(path):
 with Path(path).open(newline='') as f:return list(csv.DictReader(f))
def write(path,rr):
 with Path(path).open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rr[0]),lineterminator='\n');w.writeheader();w.writerows(rr)
def crop(s,k):
 if len(s)<=k:return s
 return s[:k//2-3]+' […] '+s[-(k//2-3):]
def brief_tau(steps):
 # Allocate space to user turns and transactions, keep line numbers for provenance.
 lines=bi.projected(steps,True).splitlines()
 def brief(t):
  i,x=t.split(' ',1)
  if x.startswith('Tool [receipt recorded]'):return ''
  if x.startswith('Agent '):return i+' A '+crop(x[6:],115)
  if x.startswith('User '):return i+' U '+crop(x[5:],245)
  return i+' '+crop(x,208)
 lines=list(filter(bool,map(brief,lines)))
 if len('\n'.join(lines))<2700:return '\n'.join(lines)
 kept=set()
 def priority(i):
  x=lines[i].split(' ',1)[1]
  if i==len(lines)-1 or i==0:return 0
  if x.startswith(('cancel','return','update','modify','exchange','book','transfer','Tool Error','refund','payment')):return 1
  if x.startswith('U '):return 2
  return 4 if x.startswith('A ') else 3
 for i in sorted(range(len(lines)),key=lambda j:(priority(j),-j)):
  if sum(1+len(lines[k]) for k in kept)+len(lines[i])<2650:kept.add(i)
 return '[excerpt]\n'+'\n'.join(lines[i] for i in sorted(kept))
def web_excerpt(steps,goal):
 moves=[];ans='';views=[steps[0]['content']]
 for a,b in zip(steps[1::2],steps[2::2]):
  name=a.get('tool_name','invalid'); args=a.get('arguments',{})
  if name=='stop':ans=str(args.get('answer',''));break
  moves.append(name+' '+dump(args))
  if b['role']=='tool':views.append(b['content'])
 words=set(re.findall(r'[a-z0-9]{3,}',(goal+' '+ans).lower()))
 ls=list(dict.fromkeys(x.strip() for x in views[-1].splitlines() if x.strip()))
 def key(i):return (-len(words.intersection(re.findall(r'[a-z0-9]{3,}',ls[i].lower()))),i)
 keep=sorted(sorted(range(len(ls)),key=key)[:5])
 return 'Actions: '+crop(' '.join(moves),220)+'\nPage lines: '+crop(' '.join(ls[i] for i in keep),388)+'\nAnswer: '+(crop(ans,410) if ans else '<none>')
def support(d,dom):
 s=d['steps'];goal=s[0]['content'].split('\n\nURL:')[0]
 if dom=='tau':return goal.removeprefix('Customer: '),brief_tau(s)
 if dom=='web':return goal,web_excerpt(s,goal)
 if dom=='coding':
  cmds=[x.get('arguments',{}).get('command','')[:72] for x in s[1::2] if x.get('tool_name')=='bash']
  diff=d['artifacts']['model_patch']
  return crop(goal,2600),'Recent commands: '+' | '.join(cmds[-2:])+'\nDiff excerpt:\n'+(crop(diff,1100) if diff else '<empty>')
 raise ValueError(dom)
def make():
 # Use the old manifest for membership only. No numerical result is used to rank or sample.
 eligible={r['task'] for r in rows(V/'selection_by_task.csv')}
 idx={r['id']:r for r in rows(RUNS/'index.csv')}
 assert len(idx)==14770
 data={}; linked=[];policies={}; queries={}
 for r in rows(V/'plan.csv'):
  t=r['task']
  if t not in eligible:continue
  key=sha('v3.20.t:'+t)[:8]; assert key not in data
  dom=r['split'];group=t.split('-')[1] if dom=='tau' else dom
  a=set(r['A'].split('|'));b=set(r['B'].split('|'));q=r['query']
  order=sorted(a|b,key=lambda j:sha('v3.20.mix:'+t+':'+j))
  assert len(a)==len(b)==5 and len(order)==9 and q not in order
  assert {idx[j]['alias'] for j in b}=={'q35_35b'} and len({idx[j]['alias'] for j in a})==5
  assert all(idx[j]['task_id']==t and idx[j]['role']=='support' for j in order)
  assert idx[q]['role']=='query' and idx[q]['task_id']==t and idx[q]['alias']=='q38_27b'
  pack=V/'private/inputs'/r['token']
  policy=read(pack/'A.json')['policy']
  assert policies.setdefault(group,policy)==policy
  goals=set();samples=[]
  for j in order:
   d=read(RUNS/(j+'.json'));assert d.pop('sha256')==idx[j]['sha256']==bi.checksum(d)
   assert d['job']['role']=='support' and d['job']['task_id']==t
   goal,ex=support(d,dom);goals.add(goal);samples.append(ex)
  assert len(goals)==1
  goal=goals.pop()
  data[key]=dict(group=group,goal=goal,samples=samples,multi=sorted(order.index(j) for j in a),single=sorted(order.index(j) for j in b))
  # The verdict input is isolated in a separate file, not loaded by any synthesis method.
  tr=read(RUNS/(q+'.json'));assert tr.pop('sha256')==idx[q]['sha256']==bi.checksum(tr)
  assert support(tr,dom)[0]==goal
  qq=read(pack/'query.json');assert qq['policy']==policy
  queries[key]=dict(group=group,goal=goal,obs=qq['obs'])
  linked.append(dict(key=key,task=t,domain=dom,group=group,jobs='|'.join(order),query=q,inputs=sha(dump(data[key])),evidence=sha(dump(queries[key]))))
 assert len(eligible)==len(data)==321
 for nm,d in [('history',data),('policies',policies),('queries',queries)]:save(PRIVATE/(nm+'.json'),d)
 write(PRIVATE/'keys.csv',sorted(linked,key=lambda r:r['key']))
 # Stable homogeneous batches, never mix two conditions in the same context.
 bins={}
 for group,maxn in [('airline',7),('retail',7),('web',14),('coding',12)]:
  ids=sorted(k for k,x in data.items() if x['group']==group)
  n=(len(ids)+maxn-1)//maxn
  for i in range(n):bins[group+str(i).zfill(2)]=ids[i::n]
  print(group,len(ids),n,'mean history chars',int(statistics.mean(len(dump(data[k])) for k in ids)), 'max packet history chars',max(sum(len(dump(data[k])) for k in ids[i::n]) for i in range(n)))
 save(ROOT/'batches.json',bins)
 print('manifest',len(bins),sha((PRIVATE/'keys.csv').read_bytes()))
if __name__=='__main__':make()
