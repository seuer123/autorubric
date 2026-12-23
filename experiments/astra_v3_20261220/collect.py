"""Lock all arm predictions before the parameter-free join to held-out outcomes."""
import re,sys,math,json,time
from collections import Counter,defaultdict
from pathlib import Path
from batchio import ROOT,PRIVATE,BINS,read,save,load,output,path,sha,dump
from materials import V,T,rows,write
from quality import VARIANTS,cov
from gate import item,joint
from stages import getchecks
from history_eval import reference
SIMPLE={'Da':'adaptD','Ra':'adaptR','Ca':'adaptC','J':'direct','T':'judgeT','S':'judgeS','M':'judgeM','R':'judgeR','C':'judgeC','D':'judgeD','U':'judgeUx','Rx':'judgeRx','Dx':'judgeDx','D2':'shortD','R2':'shortR','C2':'shortC','Jrep':'secondDirect','Grep':'secondD'}
def package():
 g=load('gate');assert len(g)==321
 arms=[];qualities=[];gates=[];frozen={}
 for b,ids in BINS.items():
  pred={a:output(tag,b) for a,tag in SIMPLE.items()}
  ref=output('ref',b);qd=output('quality',b)
  for k in ids:
   ns=len(ref[k]['obligations'])
   c={};qr=dict(key=k,obligations=ns)
   for v in VARIANTS:
    text=getchecks(v,b,k);votes=qd[k][v];ev,flags=votes.split(':')
    assert len(ev)==ns and all(int(y)<=len(text) for y in ev) and len(flags)==2
    qr[v+'_covered']=ns-ev.count('0');qr[v+'_limitation']=int(flags[0]);qr[v+'_answer']=int(flags[1])
    qr[v+'_items']=len(text);qr[v+'_words']=sum(len(s.split()) for s in text)
    c[v]=cov(votes)
   pr=dict(key=k);pr.update({v:int(z[k]['passed']) for v,z in pred.items()})
   for a in ('D','R'):
    z=item(b,k,a);assert z==g[k][a];x=a+'x'
    q=joint(z,c[a],c[x],getchecks(a,b,k),getchecks(x,b,k))
    gates.append(dict(key=k,arm=a,n=z['known'],pos=z['orig']['pos'],neg=z['orig']['neg'],orig_fp=z['orig']['fp'],orig_fn=z['orig']['fn'],rev_fp=z['rev']['fp'],rev_fn=z['rev']['fn'],accepted=int(z['accept']),reason=z['reason'],weighted=int(q['weighted']),score0=round(q['score0'],9),score1=round(q['score1'],9)))
    for target,use in [(a+'g',z['accept']),(a+'w',q['weighted'])]:
     y=x if use else a
     pr[target]=pr[y]
     for suffix in ['covered','limitation','answer','items','words']:qr[target+'_'+suffix]=qr[y+'_'+suffix]
   arms.append(pr);qualities.append(qr)
   frozen[k]=dict(source='Dx' if g[k]['D']['accept'] else 'D',checks=getchecks('Dx' if g[k]['D']['accept'] else 'D',b,k))
 assert len(arms)==len(qualities)==len(frozen)==321 and len(gates)==642
 def fixed(p,rr):
  if p.exists():assert rows(p)==[{k:str(q) for k,q in r.items()} for r in rr]
  else:write(p,rr)
 fixed(ROOT/'predictions.csv',arms);fixed(ROOT/'rubric_audit.csv',qualities);fixed(ROOT/'decisions.csv',gates)
 save(PRIVATE/'final_rules.json',frozen)
 lock={p.name:sha(p.read_bytes()) for p in [ROOT/'predictions.csv',ROOT/'rubric_audit.csv',ROOT/'decisions.csv',PRIVATE/'final_rules.json',PRIVATE/'gate.json',ROOT/'batches.json',ROOT/'selection5.csv',ROOT/'selection2.csv']}
 p=ROOT/'predictions.lock.json'
 if p.exists():assert read(p)==lock
 else:save(p,lock)
 print('predictions frozen',sha(dump(lock)),len(arms),'items',len(arms[0])-1,'conditions')
def attach():
 lock=read(ROOT/'predictions.lock.json')
 for f,h in lock.items():assert sha((PRIVATE/f if f in ('final_rules.json','gate.json') else ROOT/f).read_bytes())==h
 refs=ROOT.parent/'reference_contrast_20261214'
 families={r['task_id']:r['domain']+'/'+r['tool_sequence'].split('|')[-1] for r in rows(refs/'tau/tasks.csv')}
 families.update({r['task_id']:'template/'+r['template'] for r in rows(refs/'web/index.csv')})
 for r in map(json.loads,(refs/'private/coding/official_reference.jsonl').open()):
  dirs=re.findall(r'^diff --git a/tests/([^/]+)/',r['test_patch'],re.M)
  families[r['instance_id']]='test/'+(dirs[0] if dirs else 'other')
 cases={r['task']:r for r in rows(V/'cases.csv')}
 seen={r['task']:r['prior_context'] for r in rows(ROOT.parent/'codex_review_20261214/votes.csv')}
 statuses={r['task_id']:r for r in rows(T/'web/tasks.csv')}
 tau={r['job_id']:r for r in rows(T/'tau_outcomes.csv') if r['role']=='query'}
 code={r['task']:r for r in rows(V/'django_final.csv')}
 des=[]
 for row in rows(PRIVATE/'keys.csv'):
  k=row['key'];t=row['task'];dom=row['domain'];c=cases[t]
  assert c['split']==dom
  if dom=='web':
   y=statuses[t]['query'];detail=statuses[t]['rule']
  elif dom=='tau':
   a=tau[row['query']];assert a['task_id']==t
   y=a['outcome'];detail=a['end_reason']
  else:
   a=code[t];assert a['query']==row['query']
   y=a['status'];detail='nonempty' if a['nonempty']=='1' else 'empty'
  assert y in ('pass','fail') and int(y=='pass')==int(c['target'])
  des.append(dict(key=k,task=t,domain=dom,family=sha(families[t])[:10],target=c['target'],strict=c['strict'],detail=detail,previous=seen[t]))
 assert len(des)==len({x['key'] for x in des})==321 and sum(int(x['target']) for x in des)==136
 write(ROOT/'references.csv',des)
 print('query reference checked',Counter((x['domain'],x['target']) for x in des))
if __name__=='__main__':
 if sys.argv[1]=='freeze':package()
 elif sys.argv[1]=='score':attach()
 else:raise ValueError('freeze or score')
