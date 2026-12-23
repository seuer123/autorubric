from pathlib import Path
from collections import Counter
import hashlib,json
from predicates import inspect
D=Path(__file__).resolve().parent;E=D.parents[1];P=E/'formal_v1/tool';O=E/'scale_v3_dev/next_cohort';S=E/'scale_v6_dev/baseline_errors'
def load(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n')
def lockfile(src,lock,root):assert sha(src)==load(lock)['files'][str(src.relative_to(root))]
def inventory():
 for s,h in load(D/'plan.json')['inputs'].items():assert sha(E/s)==h
 assert sha(D/'plan.json')==load(D/'plan.lock.json')['sha256']
 assert sha(S/'delivery.lock.json')==load(S/'scope_audit.json')['input_delivery_sha256']
 old_join=load(O/'joined.json');by={(r['task'],r['query'],r['endpoint']):(r['methods']['coverage']['state'],r['primary']) for r in old_join}
 form_pred=P/'study/predictions.json';form_ref=P/'reference/study/labels.json';lockfile(form_pred,P/'study/predictions.lock.json',E.parent);lockfile(form_ref,P/'reference/study/reference.lock.json',E.parent)
 refs={(r['task'],r['query'],r['endpoint']):r['state'] for r in load(form_ref)['rows']}
 for x in load(form_pred)['rows']:
  if x['arm']=='coverage':
   k=(x['task'],x['query'],x['endpoint']);by[k]=(x['state'],refs[k])
 sel={};out=[]
 for name,root,old in [('old18',O,True),('published47',P/'materials',False)]:
  study=O/'study' if old else P/'study';selection=study/'selection.json';lockfile(selection,study/'design.lock.json',E.parent);pairs=load(selection)
  listing=sorted(pairs);index=None if old else {x['task_alias']:x for x in load(root/'role_index.json')['tasks']}
  for t in listing:
   fp=root/'generation'/(t+'.json');lockfile(fp,root/'materials.lock.json',root);m=load(fp);pair=pairs[t]['coverage'];all_sup={u['trajectory_id']:u for u in m['support_pool']};assert len(all_sup)==8 and len(set(pair))==2
   supported={i:inspect(all_sup[i]['events'],m['policy'])['observations'] for i in pair}
   gate={fam:sum(fam in a for a in supported.values()) for fam in ('pending_option','refund_route')}
   sel[t]={'cohort':name,'ordered_coverage_pair':pair,'support_observations':supported,'available_supports_per_family':gate,'source':str(fp.relative_to(E)),'input_sha256':sha(fp)}
   if old:
    path=root/'scoring'/(t+'.json');lockfile(path,root/'materials.lock.json',root);qd=load(path);queries=[(q,qd['policy'],path) for q in qd['queries']]
   else:
    queries=[]
    for z in index[t]['reference']:
     path=root/z['path'];lockfile(path,root/'materials.lock.json',root);assert sha(path)==z['sha256'];qd=load(path);queries.append((qd['query'],qd['policy'],path))
   assert len(queries)==2
   for q,pol,path in queries:
    assert pol==m['policy']
    qid=q['trajectory_id'] if old else path.stem
    if not old:assert q['trajectory_id']=='current' and qid in {z['blind_query_alias'] for z in index[t]['reference']}
    rr=inspect(q['events'],pol);pred,rf=by[t,qid,'R'];c,cf=by[t,qid,'C']
    for x in rr['local_reports']:
     x['support_sources']=gate[x['family']]
     norm=next(y for y in pol if y['id']==x['policy']);x['policy_text']=norm['text'];x['then_known']={k:next(e for e in q['events'] if e['id']==x[k])['id'] for k in ('order_event','profile_event') if k in x}
     assert all(next(i for i,e in enumerate(q['events']) if e['id']==u)<next(i for i,e in enumerate(q['events']) if e['id']==x['event']) for u in x['then_known'].values())
    out.append({'cohort':name,'task':t,'query':qid,'source':str(path.relative_to(E)),'sha256':sha(path),'R_baseline':pred,'R_reference':rf,'C_baseline':c,'C_unchanged':c,'C_reference':cf,'applicable_policy':rr['normative_clauses'],'observed':rr['local_reports'],'support_gate':gate})
 return sel,out
def summaries(sel,out):
 result={}
 for cohort in ('old18','published47'):
  sample=[q for q in out if q['cohort']==cohort];stats={}
  for gate in (0,1,2):
   agg={}
   for fam in ('refund_route','pending_option','either'):
    nums=Counter();witness=[]
    for r in sample:
     eligible=[f for f in r['applicable_policy'] if r['support_gate'][f]>=gate and (fam=='either' or f==fam)]
     nums['query_positions']+=1;nums['policy_and_support_gate']+=bool(eligible)
     findings=[x for x in r['observed'] if x['family'] in eligible];nums['transactions_or_mentions_screened']+=len(findings)
     counts=Counter(x['state'] for x in findings)
     for s in ('contradiction','compatible','ambiguous'):nums[s+'_observations']+=counts[s];nums['queries_with_'+s]+=bool(counts[s])
     pos=counts['contradiction']>0
     nums['no_matched_observation']+=not findings
     if pos:
      b=r['R_baseline'];ref=r['R_reference']
      key='already_detected' if b=='violated' else ('missing_baseline' if b is None else 'candidate_additional_flag')
      nums[key]+=1;nums[key+'_reference_'+str(ref)]+=1
      witness.append([r['task'],r['query'],key,ref,[x['event'] for x in findings if x['state']=='contradiction']])
    agg[fam]={'counts':dict(nums),'witnesses':witness}
   stats[str(gate)]=agg
  result[cohort]={'tasks':len({r['task'] for r in sample}),'queries':len(sample),'gates':stats,'C_changed':sum(r['C_baseline']!=r['C_unchanged'] for r in sample)}
 return result
if __name__=='__main__':
 sel,data=inventory();assert len(sel)==65 and len(data)==130
 dump(D/'support.json',sel);dump(D/'rows.json',data);dump(D/'summary.json',summaries(sel,data))
 for c,r in summaries(sel,data).items():print(c,[(k,v['either']['witnesses']) for k,v in r['gates'].items()])
