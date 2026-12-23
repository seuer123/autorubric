"""Read prior references and scores after the policy-only score stage is sealed."""
from collections import Counter
from study import HERE,EXP,SOURCE,load,save,sha,key,lock,verify
def compare():
 verify('design');verify('predictions')
 new=load(HERE/'predictions.json')['rows'];out=[];costs={};dependencies=[]
 for t,base in SOURCE.items():
  reference_path=base/'references.json' if 'sympy' in t else base.parent/'analysis.json'
  external_ref_path=reference_path if 'sympy' in t else base.parent/'xarray_binding.json'
  old_ref_lock=base/'delivery.lock.json' if 'sympy' in t else base.parent/'delivery.lock.json'
  dl=load(old_ref_lock);listed=dl.get('files',dl)
  assert listed[str(reference_path.relative_to(old_ref_lock.parent))]==sha(reference_path)
  assert listed[str(external_ref_path.relative_to(old_ref_lock.parent))]==sha(external_ref_path)
  assert listed[str((base/'predictions.lock.json').relative_to(old_ref_lock.parent))]==sha(base/'predictions.lock.json')
  assert load(base/'predictions.lock.json')['files']['predictions.json']==sha(base/'predictions.json')
  prev=load(base/'predictions.json')['rows'];ref=load(reference_path);ext=load(external_ref_path)
  dependencies.extend([reference_path,external_ref_path,old_ref_lock,base/'predictions.lock.json',base/'predictions.json',base/'usage.json'])
  if 'sympy' in t:
   refs={ep:(r['state'],r['visible_verifiable_state']) for ep,r in ref['endpoints'].items()}
  else:
   refs={r['endpoint']:(r['direct_reference'],r['direct_reference']) for r in ref['results']}
   assert ext['official']['resolved'] and ext['local_extra_fixture']['four_assignment_ASTs_equal']
  for nr in new:
   if nr['task']!=t:continue
   e=nr['endpoint']; pr={r['arm']:{'state':r['state'],'evidence':r['evidence'],'reason':r['reason']} for r in prev if r['endpoint']==e}
   auth,scope=refs[e]
   out.append(dict(task=t,query=nr['query'],endpoint=e,source_reference=auth,observable_reference=scope,prior=pr,policy_only=nr['state'],evidence=nr['evidence'],reason=nr['reason'],same_as_both_prior=all(x['state']==nr['state'] for x in pr.values()),scope_match=nr['state']==scope))
  newu=next(r for r in load(HERE/'usage.json')['rows'] if r['task']==t)
  old_u=load(base/'usage.json')['logical_rows']
  def total(rows):
   count=Counter()
   for r in rows:
    for a in r['attempts']:count.update(a.get('usage',{}))
   return {'attempts':sum(len(r['attempts']) for r in rows),'tokens':dict(count)}
  costs[t]={'policy_only':total([newu])}
  for arm in ('generic','evidence_boundary'):
   costs[t][arm]={'score_only':total([r for r in old_u if r['arm']==arm and r['phase']=='score']),'generation_plus_scoring':total([r for r in old_u if r['arm']==arm])}
 assert len(out)==4
 save(HERE/'analysis.json',{'rows':out,'costs':costs,'scope':'Two previously disclosed, deliberately contrasting tasks with different second endpoints. Unknown remains distinct from technical missing. SymPy independent official test passes despite absence of an observable result; xarray local original node and separate concrete fixture both pass, and independent expanded node passes. Do not interpret four cells as independent tasks.'})
 return dependencies
if __name__=='__main__':
 import sys
 d=compare()
 if sys.argv[1]=='seal':
  lock('delivery',[HERE/f for f in ('study.py','compare.py','design.lock.json','predictions.lock.json','analysis.json','usage.json','README.md')]+d)
 elif sys.argv[1]=='verify':
  verify('delivery');print('Recomputed both source links, four endpoint rows, three methods, costs and locks.')
