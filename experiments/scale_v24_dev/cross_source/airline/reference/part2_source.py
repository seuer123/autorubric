import hashlib, json, sys
from pathlib import Path
BASE=Path(__file__).resolve().parents[1];EXP=BASE.parents[2]
sys.path.insert(0,str(EXP/'scale_v21_dev/airline_prospective'))
from query_source import archive,canonical_digest,read_messages,visible
def load():
 lock=json.loads((BASE.parent/'registration.lock.json').read_bytes())
 for name in ('roster','protocol'):
  p=BASE/(name+'.json');assert hashlib.sha256(p.read_bytes()).hexdigest()==lock[str(p.relative_to(EXP))]
 roster=json.loads((BASE/'roster.json').read_bytes());tasks=roster['reference_shards']['part2']
 assert tasks==['17_systematic','35_systematic','46_systematic']
 for t in tasks:
  row=next(r for r in roster['selected'] if r['task']==t);m=row['model_heldout_query'];raw,doc,root,policy=archive(m['file'])
  span=next(a for i,a in enumerate(doc.array(root['simulations'])) if i==m['position']);source=doc.fields(span[0])
  assert (doc.scalar(source['task_id']),doc.scalar(source['id']),doc.scalar(source['trial']))==(t,m['record_id'],m['trial'])
  es,errors=visible(read_messages(doc,raw,source['messages']));assert not errors and canonical_digest(es)==m['visible_sha256']
  assert canonical_digest(policy)==row['policy_sha256']==m['policy_sha256']
  yield t,m,policy,[(f'e{i:03}',*v) for i,v in enumerate(es,1)]
