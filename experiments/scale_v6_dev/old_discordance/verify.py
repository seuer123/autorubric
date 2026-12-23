"""Read-only, offline check for the diagnosis and counterfactual evidence tests."""
import json,runpy
from copy import deepcopy
from pathlib import Path
import blind_read
from blind_read import D, digest
from unblind import check_files,join
def verify():
 check_files('delivery.lock.json')
 for name in ('stage1.lock.json','reading.lock.json'):check_files(name)
 def read(name):return json.loads((D/name).read_text())
 assert join()==read('results.json')
 assert [blind_read.review(n) for n in range(1,8)]==read('blind_readings.json')['rows']
 population=read('crosswalk.json')['sample']
 manifest={e['blind']:e['sha256'] for e in read('blind_manifest.json')['cases']}
 for row in population:
  if row['sealed_state'] is not None:continue
  p=D/'blind_inputs'/(row['blind']+'.json');assert digest(p)==manifest[row['blind']]
  task=row['task'];raw=D.parents[1]/'scale_v3_dev/next_cohort/scoring'/(task+'.json')
  src=json.loads(raw.read_text());q,=[q for q in src['queries'] if q['trajectory_id']==row['query']]
  assert src['policy']==json.loads(p.read_text())['policy'] and q['events']==json.loads(p.read_text())['events']
 for path,sha in read('plan.json')['inputs'].items():assert digest(D/path)==sha
 for f,sha in read('../field_audit/delivery.lock.json')['files'].items():assert digest(D/'../field_audit'/f)==sha
 old_load=blind_read.load
 tests=[(1,22,['arguments','address1'],'another street'),(1,29,['text'],'No'),(1,30,['arguments','payment_method_id'],'another card'),(1,30,['arguments','new_item_ids'],['6501071631']),
        (2,5,['result','insurance'],'yes'),(3,29,['result','payment_history',1,'amount'],0),(4,30,['arguments','order_id'],'another order'),
        (4,17,['text'],'No'),(5,34,['arguments','payment_id'],'different'),(6,15,['result','status'],'delivered'),(7,11,['result','status'],'delivered'),(7,29,['result','payment_history',1,'transaction_type'],'payment')]
 for n,i,path,val in tests:
  b,d=old_load(n);d=deepcopy(d);node=d['events'][i-1]
  for key in path[:-1]:node=node[key]
  node[path[-1]]=val
  blind_read.load=lambda idx:(b,d)
  try:
   try:blind_read.review(n)
   except (AssertionError,KeyError):pass
   else:raise RuntimeError(f'Mutation not detected in case {n} event {i} {path}')
  finally:blind_read.load=old_load
 # Confirm every exact quote, field and policy actually occurs at its stated pointer.
 for n,row in enumerate(read('blind_readings.json')['rows'],1):
  _,d=old_load(n)
  for c in row['citations']:
   x=d
   for k in c['pointer'].split('/')[1:]:x=x[int(k) if isinstance(x,list) else k]
   assert c['exact'] in x if isinstance(x,str) else c['exact']==x
 print({'source_packets':len(manifest),'source_citations':sum(len(r['citations']) for r in read('blind_readings.json')['rows']),'selected_cells':len(population),'counterfactuals':len(tests),'summary':join()['summary']})
if __name__=='__main__':verify()
