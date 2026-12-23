"""Independent artifact/lineage validation and per-arm token/length evidence."""
from collections import Counter
from pathlib import Path
from contract import select_pair,candidate_packet,scope_only,assemble
import study
from study import RUN,BASE,V3,V6,REPO,old,ARMS,key,load,save,sha,shared,wk
def audit():
 for stage in ('method','design','generation','evaluation_inputs','predictions'):study.verify(stage)
 genidx=load(RUN/'gen_index.json');rules=load(RUN/'rubrics.json');selection=load(RUN/'selection.json');slots=load(RUN/'score_index.json');pred=load(RUN/'predictions.json')['rows'];cost=load(RUN/'costs.json')
 assert len(genidx)==len(selection)==len(rules)==18 and len(slots)==180 and len(pred)==360
 labels=Counter();judge_counts=Counter();pair_reuse=Counter();words=Counter();failures=Counter()
 for t,grid in genidx.items():
  mat=study.source('generation',t);raw_by={r['trajectory_id']:r for r in mat['support_pool']};s=selection[t]
  pair=select_pair(mat,s['coverage']);assert pair==s['selection'];pair_reuse[pair['reason']]+=1
  assert rules[t]['scope_only']['criteria']==scope_only(mat['endpoints']) and rules[t]['scope_only']['gen_id'] is None
  for a in ARMS:
   if a=='scope_only':continue
   h=grid[a];p=load(RUN/'preflight/gen'/(h+'.json'))
   if p['status']!='eligible':assert rules[t][a]['criteria'] is None;continue
   g=load(RUN/'gen_inputs'/(h+'.json'));ids=s[a] if a in ('coverage','random') else pair['selected'];ex=[old.frozen.evidence(raw_by[i],'example_'+str(k))[0] for k,i in enumerate(ids,1)]
   assert key(g)==h and g['support']==ex and g['input']==study.info(mat) and 'queries' not in g
   if a=='candidate':
    direct={'instruction':wk.GEN+' '+shared.BASELINE_TEXT,'input':study.info(mat),'support':ex}
    assert g==candidate_packet(direct,ids,[raw_by[i] for i in ids],pair) and grid['same_pair']==key(direct)
    o,f=old.outcome('gen',h)
    if o:assert rules[t][a]['criteria']==assemble(g,o)
   if rules[t][a]['criteria']:
    for item in rules[t][a]['criteria']:
     assert 0<len(item['rule'].split())<=120;words[a+':max']=max(words[a+':max'],len(item['rule'].split()))
  assert all(len(x['rule'].split())<=120 for x in rules[t]['scope_only']['criteria'])
 for row in slots:
  t=row['task'];q=row['query'];a=row['arm'];data=study.source('scoring',t);query,=[v for v in data['queries'] if v['trajectory_id']==q]
  tr,lookup=old.frozen.evidence(query,'current');assert lookup==row['event_lookup']
  h=row['score_id']
  if not h:assert row['generation_missing_reason'];continue
  s={'instruction':wk.JUDGE,'input':study.info(data),'rubric':rules[t][a]['criteria'],'queries':[tr]};assert key(s)==h
  if load(RUN/'preflight/score'/(h+'.json'))['status']=='eligible':assert load(RUN/'score_inputs'/(h+'.json'))==s
  judge_counts[a]+=1
 for ph in ('gen','score'):
  cache=study.history(ph)
  for path in (RUN/'lineage'/ph).glob('*.json'):
   v=load(path);labels[ph+'_'+v['origin']]+=1
   if v['origin']=='inherited':
    folder=REPO/v['source'];assert folder in (V3,V6)
    hist=dict(cache)[folder];inp=folder/(ph+'_inputs')/(v['id']+'.json')
    assert sha(inp)==v['input_sha256']==hist[str(inp.relative_to(REPO))] and inp.read_bytes()==(RUN/inp.relative_to(folder)).read_bytes()
    for name,h in v['receipt_sha256'].items():assert sha(folder/name)==h==sha(RUN/name)
  actual=sum(sum(1 for _ in (RUN/'attempts'/ph/h).glob('*.json')) for h in cost[ph]['jobs'])
  assert actual==cost[ph]['physical_union']['counts']['attempts']
 for r in pred:
  if r['missing_reason']:failures[r['arm']+':'+r['missing_reason']]+=1
 return {'verified_generation_tasks':len(genidx),'verified_single_query_positions':len(slots),'reference_free_score_fields':['instruction','input','rubric','queries'],'endpoint_positions':len(pred),'selector':dict(pair_reuse),'eligible_or_oversize_planned_scoring_inputs':dict(judge_counts),'recorded_max_generated_rule_words':dict(words),'identity_verified_job_origins':dict(labels),'endpoint_missing_by_arm_reason':dict(failures)}
if __name__=='__main__':
 v=audit();save(RUN/'execution_audit.json',v);print(v)
