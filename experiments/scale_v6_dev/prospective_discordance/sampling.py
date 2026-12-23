from pathlib import Path
from collections import Counter
from datetime import datetime,timezone
import hashlib,json
D=Path(__file__).resolve().parent;V=D.parent;REPO=V.parents[1]
def h(b):return hashlib.sha256(b).hexdigest()
def sha(p):return h(p.read_bytes())
def read(p):return json.loads(p.read_text())
def write(p,o):p.write_text(json.dumps(o,ensure_ascii=False,indent=2)+'\n')
def t(r):return tuple(r[k] for k in ('task','query','endpoint'))
def same(s,x):return (s=='violated')==(x=='violated')
def outcome(r,x):
 if x is None:return 'unresolved'
 return {(True,True):'both',(False,False):'neither',(True,False):'candidate',(False,True):'coverage'}[same(x,r['candidate']),same(x,r['coverage'])]
def run():
 p=read(D/'plan.json');assert sha(D/'plan.json')==read(D/'plan.lock.json')['sha256']
 for s,x in p['inputs_before_selection'].items():assert sha(V/s)==x
 for f,s in read(V/'validation_source_audit/delivery.lock.json')['files'].items():assert sha(V/'validation_source_audit'/f)==s
 for lock,files in [('validation/predictions.lock.json',['validation/predictions.json']),('validation/comparison.lock.json',['validation/comparison.json','validation/predictions.lock.json','validation_source_audit/delivery.lock.json','prospective/reference_study/reference.lock.json'])]:
  locked=read(V/lock)['files']
  for f in files:assert locked[str((V/f).relative_to(REPO))]==sha(V/f)
 source=read(V/'validation_source_audit/sources.lock.json')['rows'];src={r['query']:r for r in source}
 ep=read(V/'validation_source_audit/endpoint_states.json')['rows'];cr={(t(r),r['arm']):r['state'] for r in read(V/'validation/predictions.json')['rows']}
 axes={'candidate':'reconcile_evidence','coverage':'coverage'};rows=[]
 for rec in ep:
  k=t(rec);r=dict(zip(('task','query','endpoint'),k));r.update({a:cr[k,v] for a,v in axes.items()})
  assert all(r[a] in ('violated','satisfied','not_applicable','unknown') for a in axes)
  r.update(sealed=rec['state'],sealed_basis=rec['basis'],disagree=not same(r['candidate'],r['coverage']),blind=h(('new-discordance-source-only|'+'|'.join(k)).encode())[:16],rank=h(('scale-v6-prospective-discordance-control-20261202|'+'|'.join(k)).encode()))
  rows.append(r)
 assert len(set(map(t,rows)))==len(rows)==48 and len(src)==24
 selected=[r for r in rows if r['disagree']];empty=[]
 for en in ('C','R'):
  for pos in (True,False):
   pool=[r for r in rows if r['endpoint']==en and not r['disagree'] and (r['candidate']=='violated')==pos]
   if pool:selected.append(min(pool,key=lambda r:r['rank']))
   else:empty.append([en,pos])
 selected.sort(key=lambda r:r['blind'])
 out=D/'packets';out.mkdir(exist_ok=True);manifest=[]
 for r in selected:
  if r['sealed'] is not None:continue
  s=src[r['query']];f=V/'prospective'/s['path'];assert s['task']==r['task'] and f.parent==V/'prospective/reference' and sha(f)==s['sha256'];doc=read(f)
  packet={'endpoint':r['endpoint'],'definition':doc['endpoints'][r['endpoint']],'policy':doc['policy'],'events':doc['query']['events']}
  key=r['blind']+'.json';write(out/key,packet);manifest.append({'blind':r['blind'],'sha256':sha(out/key)})
 write(D/'crosswalk.json',{'rows':selected,'empty_control_strata':empty});write(D/'blind_manifest.json',{'rows':manifest})
 result={}
 for label,flag in [('discordance',True),('control',False)]:
  s=[r for r in selected if r['disagree']==flag];result[label]={'count':len(s),'sealed_outcomes':dict(Counter(outcome(r,r['sealed']) for r in s))}
 write(D/'stage1.json',result);return result
if __name__=='__main__':print(run())
