"""Execute the five locked arms on the already seen 18. Labels are unavailable here."""
from pathlib import Path
from collections import Counter
import os, sys, time, importlib.util
from contract import select_pair,candidate_packet,scope_only,assemble
RUN=Path(__file__).resolve().parent;EXP=RUN.parents[1];REPO=EXP.parent
BASE=EXP/'scale_v3_dev/next_cohort';V3=BASE/'study';V6=EXP/'scale_v6_dev/method'
spec=importlib.util.spec_from_file_location('v3old',V3/'execute.py')
old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
from study_io import load,save,sha,key,packed
from select_pairs import choose
wk=old.wk;shared=old.shared;old.RUN=shared.RUN=RUN;wk.jdir=lambda _:RUN
orig_check=shared.checked
def checked(raw,ph,inp):
 x=orig_check(raw,ph,inp)
 if ph=='gen' and 'fixed_endpoint_rules' in inp:assemble(inp,x)
 return x
wk.checked_obj=shared.checked=checked
PLAN=load(RUN/'protocol.json');ARMS=PLAN['arms'];TASKS=old.tasks
def lock(name,paths):old.register0(RUN/(name+'.lock.json'),paths)
def verify(name):shared.verify(RUN/(name+'.lock.json'))
def freeze():
 files=[RUN/p for p in ('protocol.json','contract.py','study.py','analysis.py','checks.py')]
 files+=[p for src in (V3,V6) for p in [src/(k+'.lock.json') for k in ('design','generation','evaluation_inputs','predictions')]]
 files += [BASE/'split.lock.json',BASE/'materials.lock.json',BASE/'reference/primary/labels.json',BASE/'reference/repeat/labels.json',EXP/'scale_v6_dev/field_audit/delivery.lock.json',EXP/'scale_v6_dev/field_audit/fields.json',V3/'execute.py',EXP/'scale_v3_dev/fresh/method.py',EXP/'scale_v2_dev/run.py',EXP/'scale_v1/run_study.py',EXP/'scale_v1/study_io.py',EXP/'scale_v1/select_pairs.py',EXP/'scale_v3_dev/compare.py',EXP/'formal_v1/tool/analyze.py']
 lock('method',files);print('method',sha(RUN/'method.lock.json'),flush=True)
def source(ph,t):
 path=BASE/ph/(t+'.json');assert sha(path)==load(BASE/'materials.lock.json')['files'][str(path.relative_to(BASE))];return load(path)
def history(ph):
 out=[]
 for folder in (V3,V6):
  files={}
  for k in (('design','generation') if ph=='gen' else ('evaluation_inputs','predictions')):files.update(load(folder/(k+'.lock.json'))['files'])
  out.append((folder,files))
 return out
def makejob(ph,packet,hist):
 h=old.submit(ph,packet);f=h+'.json';dst=RUN/(ph+'_inputs')/f;row={'origin':'new','phase':ph,'id':h}
 for folder,files in hist:
  src=folder/(ph+'_inputs')/f
  if not dst.exists() or not src.exists():continue
  assert key(load(src))==h and dst.read_bytes()==src.read_bytes() and sha(src)==files[str(src.relative_to(REPO))]
  paths=[folder/(ph+'_outputs')/f,*sorted((folder/'attempts'/ph/h).glob('*.json')),folder/'exceptions'/ph/f]
  copies={}
  for path in paths:
   if not path.exists():continue
   rel=path.relative_to(folder);assert sha(path)==files[str(path.relative_to(REPO))]
   dest=RUN/rel;dest.parent.mkdir(parents=True,exist_ok=True)
   if dest.exists():assert dest.read_bytes()==path.read_bytes()
   else:dest.write_bytes(path.read_bytes())
   copies[str(rel)]=sha(path)
  assert copies;row.update(origin='inherited',source=str(folder.relative_to(REPO)),input_sha256=sha(src),receipt_sha256=copies);break
 save(RUN/'lineage'/ph/f,row);return h
def prepped(ph):
 return [*old.documents(ph),*(RUN/'preflight'/ph).glob('*.json'),*(RUN/'lineage'/ph).glob('*.json')]
def info(d):return {k:d[k] for k in ('objective','policy','endpoints')}
def prepare():
 verify('method');idx={};selection={};paths=[];hist=history('gen')
 native=load(V3/'gen_index.json')
 for t in TASKS:
  d=source('generation',t);pool=d['support_pool'];assert len(pool)==8 and 'queries' not in d
  size=len(packed(pool).encode());assert size<=PLAN['limits']['max_pool_bytes']
  by={x['trajectory_id']:x for x in pool};tic=time.process_time_ns();orig=choose(t,pool);base_ns=time.process_time_ns()-tic
  tic=time.process_time_ns();result=select_pair(d,orig['coverage']);new_ns=time.process_time_ns()-tic;selected=result['selected']
  selection[t]={'random':orig['random'],'coverage':orig['coverage'],'selection':result,'pool_bytes':size};g={};tim=RUN/'timing'/(t+'.json')
  if not tim.exists():save(tim,{'choose_ns':base_ns,'select_pair_ns':new_ns})
  for arm in ARMS:
   if arm=='scope_only':g[arm]=None;continue
   pair=orig[arm] if arm in ('coverage','random') else selected;raw=[by[i] for i in pair];p={'instruction':wk.GEN+' '+shared.BASELINE_TEXT,'input':info(d),'support':[old.frozen.evidence(v,'example_'+str(k))[0] for k,v in enumerate(raw,1)]}
   if arm=='same_pair':generic=p
   if arm=='candidate':
    assert p==generic
    p=candidate_packet(p,selected,raw,result);assert p['support']==generic['support'] and p['input']==generic['input']
   g[arm]=makejob('gen',p,hist)
   if arm in ('random','coverage'):assert g[arm]==native[t][arm]
  idx[t]=g;paths.extend([BASE/'generation'/(t+'.json'),tim])
 save(RUN/'gen_index.json',idx);save(RUN/'selection.json',selection)
 lock('design',[RUN/'method.lock.json',RUN/'gen_index.json',RUN/'selection.json',*paths,*prepped('gen')]);print('design',len(TASKS),len(old.documents('gen')),flush=True)
def gen():
 verify('design');old.call_all('gen',PLAN['limits']['workers']);frozen={};rows=[]
 for t,grid in load(RUN/'gen_index.json').items():
  d=source('generation',t);group={}
  for arm,h in grid.items():
   if arm=='scope_only':rules=scope_only(d['endpoints']);fail=None
   else:
    o,fail=old.outcome('gen',h);rules=None
    if o:rules=assemble(load(RUN/'gen_inputs'/(h+'.json')),o) if arm=='candidate' else o['criteria']
   assert not rules or all(len(x['rule'].split())<=120 for x in rules)
   group[arm]={'gen_id':h,'criteria':rules,'missing_reason':fail};rows.append(dict(task=t,arm=arm,gen_id=h,missing_reason=fail))
  frozen[t]=group
 save(RUN/'rubrics.json',frozen);save(RUN/'generation_status.json',{'rows':rows})
 lock('generation',[RUN/'design.lock.json',RUN/'rubrics.json',RUN/'generation_status.json',*old.stage_files('gen')]);print('generation',Counter(r['missing_reason'] for r in rows),flush=True)
def grade_inputs():
 verify('generation');hist=history('score');rows=[];hashes={};paths=[];baseindex={(r['task'],r['query'],r['arm']):r for r in load(V3/'score_index.json')}
 for t,grid in load(RUN/'rubrics.json').items():
  d=source('scoring',t);paths.append(BASE/'scoring'/(t+'.json'))
  assert len(d['queries'])==2
  for q in d['queries']:
   ident=q['trajectory_id'];tr,lookup=old.frozen.evidence(q,'current');master={'instruction':wk.JUDGE,'input':info(d),'queries':[tr]};hashes[t+'|'+ident]=key(master)
   for arm,data in grid.items():
    score=None
    if data['criteria']:
     p={'instruction':wk.JUDGE,'input':master['input'],'rubric':data['criteria'],'queries':[tr]}
     assert key({k:v for k,v in p.items() if k!='rubric'})==key(master);score=makejob('score',p,hist)
    if arm in ('random','coverage'):assert baseindex[t,ident,arm]['score_id']==score and baseindex[t,ident,arm]['event_lookup']==lookup
    rows.append(dict(task=t,query=ident,arm=arm,gen_id=data['gen_id'],score_id=score,event_lookup=lookup,generation_missing_reason=data['missing_reason']))
 assert len(rows)==180 and len(hashes)==36
 save(RUN/'score_index.json',rows);save(RUN/'common_query_hashes.json',hashes);lock('evaluation_inputs',[RUN/'generation.lock.json',RUN/'score_index.json',RUN/'common_query_hashes.json',*prepped('score'),*paths]);print('evaluation inputs',len(old.documents('score')),flush=True)
def account(phase,positions):
 jobs={}
 for h in sorted({h for a,h in positions if h}):
  row=load(RUN/'lineage'/phase/(h+'.json'));pf=load(RUN/'preflight'/phase/(h+'.json'));c=Counter();u=Counter()
  for path in sorted((RUN/'attempts'/phase/h).glob('*.json')):
   at=load(path);c['attempts']+=1;c['failures']+=at['status']!='ok';c['no_usage']+=not at.get('usage');c['tool_events']+=len(at.get('tool_events',[]));c['prompt_bytes']+=pf['prompt_utf8_bytes'];u.update(at.get('usage',{}))
  assert c['attempts']<=2
  jobs[h]={'origin':row['origin'],'status':pf['status'],'counts':dict(c),'usage':dict(u)}
 def totals(ids):
  a=Counter();u=Counter()
  for h in ids:a.update(jobs[h]['counts']);u.update(jobs[h]['usage'])
  return {'jobs':len(ids),'counts':dict(a),'usage':dict(u)}
 by={arm:totals([h for a,h in positions if a==arm and h]) for arm in ARMS}
 return {'logical_by_arm':by,'physical_union':totals(list(jobs)),'new_physical':totals([h for h,v in jobs.items() if v['origin']=='new']),'inherited_physical':totals([h for h,v in jobs.items() if v['origin']=='inherited']),'jobs':jobs}
def grade():
 verify('evaluation_inputs');old.call_all('score',PLAN['limits']['workers']);rows=[];slots=load(RUN/'score_index.json')
 for p in slots:
  o,fail=old.outcome('score',p['score_id']);row={k:p[k] for k in ('task','query','arm','gen_id','score_id')}
  if o:
   for j in o['judgments']:rows.append({**row,'endpoint':j['endpoint'],'state':j['state'],'source_event_ids':[p['event_lookup'][i] for i in j['evidence']],'reason':j['reason'],'missing_reason':None})
  else:
   for ep in ('C','R'):rows.append({**row,'endpoint':ep,'state':None,'source_event_ids':[],'reason':None,'missing_reason':p['generation_missing_reason'] or fail})
 assert len({(x['task'],x['query'],x['arm'],x['endpoint']) for x in rows})==len(rows)==360
 previous={(r['task'],r['query'],r['arm'],r['endpoint']):r for r in load(V3/'predictions.json')['rows']}
 for r in rows:
  if r['arm'] in ('random','coverage'):assert r==previous[r['task'],r['query'],r['arm'],r['endpoint']]
 save(RUN/'predictions.json',{'rows':rows});cost={'gen':account('gen',[(a,h) for g in load(RUN/'gen_index.json').values() for a,h in g.items()]),'score':account('score',[(r['arm'],r['score_id']) for r in slots])}
 save(RUN/'costs.json',cost);lock('predictions',[RUN/'evaluation_inputs.lock.json',RUN/'predictions.json',RUN/'costs.json',*old.stage_files('score')]);print('predictions',len(rows),Counter(r['missing_reason'] for r in rows),flush=True)
if __name__=='__main__':
 command=sys.argv[1]
 if command=='all':
  os.environ.setdefault('SCALE_JOB_WORK',str(RUN/'temporary_work'));prepare();gen();grade_inputs();grade()
 else:{'freeze':freeze,'prepare':prepare,'gen':gen,'inputs':grade_inputs,'score':grade}[command]()
