"""Offline compile, replay and comparison CLI. Paths are restricted to two released cohorts."""
from pathlib import Path
from datetime import datetime,timezone
from collections import Counter,defaultdict
from statistics import mean
import argparse,hashlib,json
from program import compile_program,choose_pair
from interpreter import run
D=Path(__file__).resolve().parent;E=D.parents[1];ROOT=E.parent;OLD=E/'scale_v3_dev/next_cohort';PUB=E/'formal_v1/tool'
ARMS=('policy_only','coverage_program','same_pair','candidate')
def L(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def h(x):return hashlib.sha256(json.dumps(x,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
def save(p,v):
 b=(json.dumps(v,ensure_ascii=False,indent=2)+'\n').encode()
 if p.exists():assert p.read_bytes()==b,('frozen file changed',str(p));return
 p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
def verify_lock(p):
 for f,s in L(p)['files'].items():assert sha(D/f)==s,(p,f)
def locked(p,lock,root):
 assert p.is_relative_to(root) and sha(p)==L(lock)['files'][str(p.relative_to(root))];return L(p)
def seal(name,paths):
 save(D/(name+'.lock.json'),{'files':{str(p.relative_to(D)):sha(p) for p in sorted(set(paths))}})
def freeze():
 assert sha(D/'plan.json')==L(D/'plan.lock.json')['sha256']
 for f,s in L(D/'plan.json')['inputs'].items():assert sha(E/f)==s
 seal('mechanism',[D/n for n in ('plan.json','plan.lock.json','program.py','interpreter.py','cli.py','test_program.py')])
def cohorts():
 for tag,base,study in [('old18',OLD,OLD/'study'),('published47',PUB/'materials',PUB/'study')]:
  yield tag,base,study
def build():
 verify_lock(D/'mechanism.lock.json');rows=[];files=[]
 for cohort,base,study in cohorts():
  selections=locked(study/'selection.json',study/'design.lock.json',ROOT)
  for t,orig in selections.items():
   path=base/'generation'/(t+'.json');m=locked(path,base/'materials.lock.json',base);pool=m['support_pool'];assert len(pool)==8 and 'queries' not in m
   by={r['trajectory_id']:r for r in pool};cov=orig['coverage'];pair,rank=choose_pair(m,cov)
   for arm,ids,cross in [('policy_only',[],False),('coverage_program',cov,False),('same_pair',pair,False),('candidate',pair,True)]:
    code=compile_program(m['policy'],m['endpoints'],[by[j] for j in ids],cross)
    p=D/'rules'/cohort/t/(arm+'.json');save(p,code);files.append(p);rows.append({'cohort':cohort,'task':t,'arm':arm,'support':ids,'coverage_order':cov,'pair_rank':rank,'source':str(path.relative_to(E)),'input_hash':sha(path),'file':str(p.relative_to(D)),'rule_hash':sha(p),'instructions':len(code['rules'])})
 assert len(rows)==260;save(D/'compiled.json',rows);seal('compiled',[D/'mechanism.lock.json',D/'compiled.json',*files])
def queries(tag,base,t):
 if tag=='old18':
  p=base/'scoring'/(t+'.json');d=locked(p,base/'materials.lock.json',base);return [(q['trajectory_id'],q['events'],p) for q in d['queries']]
 ri=L(base/'role_index.json');rr=next(x for x in ri['tasks'] if x['task_alias']==t)
 out=[]
 for y in rr['reference']:
  p=base/y['path'];q=locked(p,base/'materials.lock.json',base)['query'];assert sha(p)==y['sha256']
  out.append((y['blind_query_alias'],q['events'],p))
 return out
def replay():
 verify_lock(D/'compiled.lock.json');rows=[];codes={(x['task'],x['arm']):x for x in L(D/'compiled.json')};bases={tag:base for tag,base,_ in cohorts()}
 for (t,a),c in codes.items():
  code=L(D/c['file'])
  for q,ev,p in queries(c['cohort'],bases[c['cohort']],t):
   out=run(code,ev)
   rows.append(dict(cohort=c['cohort'],task=t,arm=a,query=q,query_source=str(p.relative_to(E)),query_file_hash=sha(p),same_query_events_hash=h(ev),rules_hash=c['rule_hash'],**out))
 assert len(rows)==520 and all(len({r['same_query_events_hash'] for r in rows if r['query']==q})==1 for q in {s['query'] for s in rows})
 save(D/'replays.json',rows);seal('witnesses',[D/'compiled.lock.json',D/'replays.json'])
def compare():
 verify_lock(D/'witnesses.lock.json')
 # The first stage to load a predicted state, reference state or published semantic reading.
 grid={};supp={}
 for tag,base,study in cohorts():
  for x in locked(study/'predictions.json',study/'predictions.lock.json',ROOT)['rows']:
   if x['arm']=='coverage':grid[(tag,x['task'],x['query'],x['endpoint'])]=dict(baseline=x['state'])
  if tag=='old18':
   for read in ('primary','repeat'):
    p=base/'reference'/read/'labels.json';assert sha(p)==L(D/'plan.json')['inputs'][str(p.relative_to(E))]
    for z in L(p)['rows']:grid[(tag,z['task_id'],z['trajectory_id'],z['endpoint'])][read]=z['state']
  else:
   p=PUB/'reference/study/labels.json';labs=locked(p,PUB/'reference/study/reference.lock.json',ROOT)['rows']
   for z in labs:grid[(tag,z['task'],z['query'],z['endpoint'])].update(primary=z['state'],repeat=None,readers=z['reader_states'])
 code=L(D/'compiled.json');pred=L(D/'replays.json');joined=[]
 for r in pred:
  for ep,v in r['endpoint_states'].items():
   old=grid[(r['cohort'],r['task'],r['query'],ep)]
   joined.append({**{k:r[k] for k in ('cohort','task','query','arm')},'endpoint':ep,**old,'program':v,'overlay':('violated' if v=='violated' and old['baseline'] is not None else old['baseline']),'witnesses':[{'event':w['event'],'rule':w['rule'],'clause_id':w['clause_id']} for w in r['local_relations'] if w['state']=='contradiction' and w['endpoint']==ep]})
 def metrics(group):
  by=defaultdict(list)
  for z in group:by[z['task']].append(z)
  def n(ys,ref,way):return sum(z['primary'] in ref and z[way]=='violated' for z in ys)
  nums={}
  for name,ref in [('miss_reduction',['violated']),('extra_false_penalty',['satisfied','not_applicable'])]:
   arr=[]
   for ys in by.values():
    a=sum(z['primary'] in ref for z in ys)
    if a:arr.append((n(ys,ref,'overlay')-n(ys,ref,'baseline'))/a)
   nums[name]={'denominator':sum(z['primary'] in ref for z in group),'effective_tasks':len(arr),'task_macro':mean(arr) if arr else None,'pooled_new_flags':n(group,ref,'overlay')-n(group,ref,'baseline')}
  return nums
 summary={}
 for tag in ['old18','published47']:
  out={}
  for arm in ARMS:
   c=[z for z in code if z['cohort']==tag and z['arm']==arm];rr=[z for z in pred if z['cohort']==tag and z['arm']==arm];g=[z for z in joined if z['cohort']==tag and z['arm']==arm]
   emitted=[v for r in c for v in L(D/r['file'])['rules']];app=[v for r in rr for v in r['local_relations']]
   out[arm]=dict(tasks=len(c),queries=len(rr),endpoint_slots=len(g),abstained=sum(z['program'] is None for z in g),compiled_opcodes=dict(Counter(v['opcode'] for v in emitted)),particular_operations=sorted({v['parameters']['tool'] for v in emitted if 'tool'in v['parameters']}),queries_with_any_local_check=sum(bool(r['local_relations']) for r in rr),checked_opcodes=dict(Counter(v['rule'] for v in app)),local_states=dict(Counter(v['state'] for v in app)),binary_witnesses_by_endpoint=dict(Counter(z['endpoint'] for z in g if z['program']=='violated')),technical_missing=sum(z['baseline'] is None for z in g),original_reference_unknown_or_missing=sum(z['primary'] in (None,'unknown') for z in g),actual_overlay_changes=[z for z in g if z['overlay']!=z['baseline']],witness_on_missing=sum(z['program']=='violated' and z['baseline'] is None for z in g),metrics={ep:metrics([z for z in g if ep=='all' or z['endpoint']==ep]) for ep in ('all','C','R')})
  summary[tag]=out
 save(D/'joined.json',joined);save(D/'results.json',summary);seal('results',[D/'witnesses.lock.json',D/'joined.json',D/'results.json'])
if __name__=='__main__':
 import sys
 if len(sys.argv)==2 and sys.argv[1] in ('freeze','compile','replay','compare'):
  {'freeze':freeze,'compile':build,'replay':replay,'compare':compare}[sys.argv[1]]()
 else:
  parser=argparse.ArgumentParser();parser.add_argument('stage',choices=['compile-one','run-one']);parser.add_argument('input');parser.add_argument('--program');parser.add_argument('--selected',nargs='*',default=[]);parser.add_argument('--cross',action='store_true');args=parser.parse_args();src=L(Path(args.input))
  if args.stage=='run-one':res=run(L(Path(args.program)),src.get('query',src)['events'])
  else:
   if len(args.selected) not in (0,2) or len(set(args.selected))!=len(args.selected):raise ValueError('pass 0 or 2 distinct Support IDs')
   by={r['trajectory_id']:r for r in src['support_pool']};res=compile_program(src['policy'],src['endpoints'],[by[k] for k in args.selected],args.cross)
  print(json.dumps(res,ensure_ascii=False,indent=2))
