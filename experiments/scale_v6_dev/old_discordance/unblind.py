"""Join two sequentially frozen source reviews to the frozen arm comparison."""
from collections import Counter
from pathlib import Path
import json
from blind_read import D, digest, emit
def read(name):return json.loads((D/name).read_text())
def check_files(name):
 for f,h in read(name)['files'].items():assert digest(D/f)==h,(name,f)
def winner(row,state):
 if state is None:return 'unresolved'
 matches=[(row[arm]=='violated')==(state=='violated') for arm in ('candidate','coverage')]
 return {(True,False):'candidate',(False,True):'coverage',(True,True):'both',(False,False):'neither'}[tuple(matches)]
def evidence_label(x,s):
 if s is None or x not in ('violated','satisfied','not_applicable'):return 'unresolved'
 return 'supports' if (s=='violated')==(x=='violated') else 'contradicts'
def count(rows,key):return dict(sorted(Counter(r[key] for r in rows).items()))
def join():
 for name in ('stage1.lock.json','reading.lock.json'):check_files(name)
 lookup={r['blind']:r for r in read('blind_readings.json')['rows']}
 rows=[]
 for row in read('crosswalk.json')['sample']:
  prior=row['sealed_state'];source=lookup.get(row['blind'])
  assert (prior is None)==(source is not None)
  state=source['state'] if source else prior
  change='agreement_control'
  if row['discordant']:
   if row['primary']=='violated':
    change='new_detection' if row['candidate']=='violated' else 'lost_detection'
   elif row['primary'] in ('satisfied','not_applicable'):
    change='new_false_penalty' if row['candidate']=='violated' else 'avoided_false_penalty'
   else:change='indeterminate_comparator_reference'
  rows.append({**{k:row[k] for k in ('task','query','endpoint','blind','candidate','coverage','primary','repeat','discordant')},
   'primary_comparator_change':change,'prior_field_state':prior,'prior_outcome':winner(row,prior),'source_state':state,'outcome':winner(row,state),
   'source_agreement_with_primary':evidence_label(row['primary'],state),'source_agreement_with_repeat':evidence_label(row['repeat'],state),
   'basis':source['review'] if source else row['sealed_basis'],'boundary':source['interpretation_boundary'] if source else 'Previously sealed transaction contradiction; no secondary reading.',
   'evidence':('blind_readings.json#'+row['blind']) if source else '../field_audit/fields.json; same task, query and endpoint'})
 assert len(rows)==8 and len(lookup)==7
 summary={}
 for name,items in [('all',rows),('discordances',[r for r in rows if r['discordant']]),('controls',[r for r in rows if not r['discordant']])]:
  summary[name]={'n':len(items),'prior_outcome':count(items,'prior_outcome'),'after_review_outcome':count(items,'outcome'),'prior_covered':sum(r['prior_field_state'] is not None for r in items),'after_review_covered':sum(r['source_state'] is not None for r in items)}
 return {'design':'Retrospective review of all binary disagreements within 72 old endpoint cells and 4 prespecified agreement controls. A model-based source reader, no fresh external scoring calls.','summary':summary,'reference_directions':{k:count([r for r in rows if r['primary_comparator_change']==k],'source_agreement_with_primary') for k in sorted({r['primary_comparator_change'] for r in rows})},'rows':rows}
if __name__=='__main__':emit(D/'results.json',join())
