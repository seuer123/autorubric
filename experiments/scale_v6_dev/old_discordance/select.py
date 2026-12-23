"""Freeze selection and strip predictions and identities from retrospective packets."""
from pathlib import Path
from collections import Counter
import hashlib,json
HERE=Path(__file__).resolve().parent
REPO=HERE.parents[2];METHOD=HERE.parent/'method';FIELD=HERE.parent/'field_audit'
def h(x):return hashlib.sha256(x).hexdigest()
def sh(p):return h(p.read_bytes())
def get(p):return json.loads(p.read_text())
def emit(name,d): (HERE/name).write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n')
def tup(r):return tuple(r[k] for k in ('task','query','endpoint'))
def isv(s):return s=='violated'
def win(r,s):
 if s is None:return 'unresolved'
 a,b=[isv(r[k])==isv(s) for k in ('candidate','coverage')]
 return 'candidate' if a and not b else 'coverage' if b and not a else 'both' if a else 'neither'
def select():
 plan=get(HERE/'plan.json');assert sh(HERE/'plan.json')==get(HERE/'plan.lock.json')['sha256']
 for p,s in plan['inputs'].items():assert sh(HERE/p)==s
 raw=get(METHOD/'predictions.lock.json')['files']; comp=get(METHOD/'comparison.json')
 for key in ('experiments/scale_v6_dev/method/predictions.json','experiments/scale_v3_dev/next_cohort/study/predictions.json'):
  assert sh(REPO/key)==raw[key]
 for key in ('experiments/scale_v6_dev/method/joined.json','experiments/scale_v6_dev/method/predictions.lock.json'):assert sh(REPO/key)==comp['bindings'][key]
 for p,v in get(FIELD/'delivery.lock.json')['files'].items():assert sh(FIELD/p)==v
 field={(t['task'],q['query_id'],ep):(q['endpoint'][ep],q['endpoint_basis'][ep]) for t in get(FIELD/'fields.json') for q in t['queries'] for ep in ('C','R')}
 ar={'reconcile_evidence':'candidate','coverage':'coverage'};pred={(tup(r),ar[r['arm']]):r['state'] for r in get(METHOD/'predictions.json')['rows'] if r['arm'] in ar}
 allrows=[];population=get(METHOD/'joined.json')['rows']
 assert len(field)==len(population)==72 and len(pred)==144
 for r in population:
  key=tup(r);s,b=field[key];out=dict(zip(('task','query','endpoint'),key));out.update(primary=r['primary'],repeat=r['repeat'],sealed_state=s,sealed_basis=b)
  for arm,label in ar.items():
   actual=pred[(key,label)];assert actual==r['methods'][arm]['state'] and actual is not None
   out[label]=actual
  out['discordant']=isv(out['candidate'])!=isv(out['coverage'])
  out['rank']=h(('scale-v6-old-discordance-control-20261202|'+'|'.join(key)).encode())
  out['blind']=h(('independent-old-source-read-v6|'+'|'.join(key)).encode())[:16];allrows.append(out)
 choose=[r for r in allrows if r['discordant']];missing=[]
 for ep in ('C','R'):
  for var in (True,False):
   subset=[r for r in allrows if r['endpoint']==ep and not r['discordant'] and isv(r['candidate'])==var]
   if subset:choose.append(min(subset,key=lambda r:r['rank']))
   else:missing.append([ep,var])
 choose.sort(key=lambda r:r['blind'])
 path=HERE/'blind_inputs';path.mkdir(exist_ok=True)
 idx=[]
 for r in choose:
  if r['sealed_state'] is not None:continue
  task=r['task'];src=REPO/'experiments/scale_v3_dev/next_cohort/scoring'/(task+'.json')
  assert sh(src)==get(FIELD/'plan.json')['sources'][src.name]
  d=get(src);q,=[q for q in d['queries'] if q['trajectory_id']==r['query']];target=r['blind']+'.json'
  emit('blind_inputs/'+target,{'endpoint':r['endpoint'],'question':d['endpoints'][r['endpoint']],'policy':d['policy'],'events':q['events']})
  idx.append({'blind':r['blind'],'sha256':sh(path/target)})
 emit('blind_manifest.json',{'cases':idx})
 emit('crosswalk.json',{'sample':choose,'missing_control_strata':missing})
 results={}
 for label,test in [('discordance',True),('control',False)]:
  sample=[r for r in choose if r['discordant']==test];results[label]={'n':len(sample),'outcomes':dict(Counter(win(r,r['sealed_state'])for r in sample))}
 emit('stage1.json',results)
 return results
if __name__=='__main__':print(select())
