"""Offline reconstruction of counts and causal equivalence in the published four-role projection."""
import collections,hashlib,json,sys
from pathlib import Path
from roster import calc
H=Path(__file__).resolve().parent
def js(s):return json.loads((H/s).read_bytes())
def dig(b):return hashlib.sha256(b).hexdigest()
calc()
w=js('witness.lock.json'); pr=js('native_proof.json'); cap=js('role_capacity.json'); z=js('witness_projection.json'); reg=js('prereg.json'); cat=js('catalogue.json')
assert js('read_scope.json')['only_decoded_rows']==[r['row'] for r in w['selected']]
assert cat['TaleSuite']['artifact']['sha256']==reg['artifact_sha256_publisher']
assert w['identity_only']['class_seed_keys']==72 and len(cap['keys'])==72
for split in ('Seen','Unseen'):
 sub=[r for r in cap['keys'] if r['game'].endswith(split)]
 assert len(sub)==36 and sum(r['model_families']>=3 for r in sub)==30 and sum(max(r['models_by_agent_type'].values())>=4 for r in sub)==30
 assert cap['subset_counts'][split]['four_models_and_three_families_within_one_agent_type']==30
assert len({v['initial_sha256'] for v in pr.values()})==1 and len({v['raw_action_observation_sequence_sha256'] for v in pr.values()})==4
for role in ('S1','S2','S3','Q1'):
 v=pr[role];events={r['event']:r for r in z[role]};obs=[r['observation'] for r in z[role][1:] if r['speaker']=='environment']
 assert len(obs)==v['post_action_observation_count'] and sum(t=='Nothing happens.' for t in obs)==v['explicit_no_effect_return_count']
 assert 'Your task is to: '+v['goal'] in events[0]['observation']
 for h in v['item_and_target_matched_move_receipts']:
  assert events[h['action_turn']]['action']=='move '+h['object']+' to '+h['receptacle']
  assert events[h['native_return_turn']]['observation']=='You move the '+h['object']+' to the '+h['receptacle']+'.'
assert pr['S2']['all_feedback_explicitly_no_effect'] and pr['S2']['explicit_no_effect_return_count']==100
assert len(pr['Q1']['item_and_target_matched_move_receipts'])==1
status={'development_same_observable_initial_state_three_support_one_disjoint_model_query':1,'direct_household_effect_reference_witness':1,'direct_customer_service_reports_or_consent_reference':0,'formal_new_n':0,'metadata_eligible_keys':60,'other_eligible_keys_not_reviewed':59,'other_all_keys_not_reviewed':71,'source_training_exposure_unknown':True,'independent_model_families_in_registered_witness':1,'other_domains_opened':0,'archived_commands_executed':0,'model_calls':0}
public=H/'status.json';sb=(json.dumps(status,sort_keys=True,indent=2)+'\n').encode()
if '--seal' in sys.argv and not public.exists():public.write_bytes(sb)
assert public.read_bytes()==sb
proof={p.name:dig(p.read_bytes()) for p in sorted(H.iterdir()) if p.is_file() and p.name!='delivery.lock.json'}
path=H/'delivery.lock.json';b=(json.dumps(proof,indent=2,sort_keys=True)+'\n').encode()
if '--seal' in sys.argv and not path.exists():path.write_bytes(b)
assert path.read_bytes()==b
print('PASS',dig(b))
