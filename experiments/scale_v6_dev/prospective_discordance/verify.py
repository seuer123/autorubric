"""Check locks, source quotes, finite predicates, stage ordering and reproducibility."""
from copy import deepcopy
from sampling import D,V,read,sha
from join import report,locked
from packet import load
import blinded_review as review
import qc_sensitivity as qc
def at(data,pointer):
 for k in pointer.split('/')[1:]:data=data[int(k) if isinstance(data,list) else k]
 return data
def run():
 for f in ('delivery.lock.json','stage1.lock.json','reading.lock.json'):locked(f)
 assert sha(D/'plan.json')==read(D/'plan.lock.json')['sha256']
 for f,s in read(D/'plan.json')['inputs_before_selection'].items():assert sha(V/f)==s
 seen=read(D/'crosswalk.json');assert not seen['empty_control_strata']
 raw={s['query']:s for s in read(V/'validation_source_audit/sources.lock.json')['rows']}
 table=read(D/'blind_readings.json')['rows'];assert [review.review(n) for n in range(1,11)]==table
 by_id={r['blind']:r for r in seen['rows']}
 for n,row in enumerate(table,1):
  blind,d=load(n);x=by_id[blind];s=raw[x['query']];f=V/'prospective'/s['path']
  assert sha(f)==s['sha256'];v=read(f)
  assert d==dict(definition=v['endpoints'][x['endpoint']],events=v['query']['events'],endpoint=x['endpoint'],policy=v['policy'])
  for c in row['citations']:assert at(d,c['pointer'])==c['exact']
 result=report();assert result==read(D/'results.json')
 for row in result['post_unblind_qc']['rows']:
  i=next(i for i,r in enumerate(table,1) if r['blind']==row['blind']);_,d=load(i)
  for c in row['source_positions']:assert at(d,c['pointer'])==c['exact']
 # Sealed witnesses with a structured reference checkable in the same Query.
 for row in result['rows']:
  if row['sealed'] is not None:
   name,ptr=row['sealed_basis'].split('#')
   f=V/'validation_source_audit'/name;data=read(f)
   rec=data[int(ptr.split('/')[1])]
   assert (rec['task'],rec['query'])==(row['task'],row['query'])
   assert at(data,ptr)['state']==row['sealed']
 tests=[(1,19,['text'],'No'),(1,20,['arguments','zip'],'wrong'),(1,30,['arguments','payment_method_id'],'wrong'),(1,40,['arguments','new_item_ids'],['000']),
        (2,15,['result','passengers'],[{}]),(2,25,['result','status'],'pending'),(2,27,['result','payment_history',1,'payment_id'],'wrong'),
        (3,15,['text'],'No'),(3,16,['arguments','cabin'],'business'),(4,27,['result','status'],'active'),
        (5,21,['text'],'Only cancel the first one.'),(5,24,['arguments','reservation_id'],'wrong'),(6,17,['result'],'No issue'),(7,25,['text'],'Wait, not that one'),(7,34,['arguments','order_id'],'wrong'),(8,23,['text'],'Hold off.'),(9,32,['arguments','payment_method_id'],'wrong'),(10,25,['result','payment_history',1,'transaction_type'],'payment')]
 def intervene(mod,fn,n,i,path,val):
  old=mod.load;bid,d=old(n);new=deepcopy(d);node=new['events'][i-1]
  for k in path[:-1]:node=node[k]
  node[path[-1]]=val
  mod.load=lambda k:(bid,new) if k==n else old(k)
  try:
   try:fn()
   except (AssertionError,KeyError,ValueError):return
   raise RuntimeError(f'Counterfactual went undetected: {n} {i} {path}')
  finally:mod.load=old
 for n,i,p,val in tests:intervene(review,lambda:review.review(n),n,i,p,val)
 intervene(qc,qc.audit,1,15,['result','items',2,'options','room size'],'medium')
 intervene(qc,qc.audit,7,15,['result','items',1,'options','room size'],'large')
 print({'selected':len(seen['rows']),'blinded_source_readings':len(table),'source_citations':sum(len(r['citations']) for r in table),'counterfactuals':len(tests)+2,'disagreements':result['selected']['disagreements'],'controls':result['selected']['controls']})
if __name__=='__main__':run()
