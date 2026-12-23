"""Offline cross-release identity accounting from named, previously disclosed metadata and aggregate reports."""
from collections import Counter
from pathlib import Path
from hashlib import sha256
import json
HERE=Path(__file__).resolve().parent
BASE=HERE.parents[1]
sha={}
def read(path):
    data=(BASE/path).read_bytes()
    sha[path]=sha256(data).hexdigest()
    return json.loads(data)
def keys(rows,key):return {r[key] for r in rows}
f=read('formal_v1/exposure.json'); q=read('scale_v6_dev/prospective/queue.lock.json')
old=set(f['original_tool_remaining_in_previously_seen_families']); fresh=q['held_out_metadata_only']
assert keys(fresh,'source_task')|keys(q['development'],'source_task')==old and len(old)==50
assert not keys(fresh,'source_task') & keys(q['development'],'source_task')
assert all(v['domain']=='retail' and v['family_seen_in_previous_development'] for v in fresh)
assert keys(fresh,'source_task')<=set(read('scale_v1/tool/reserve_ids.json'))
inv=read('scale_v36_dev/formal_reserve/inventory.json')
a=inv['AgentChangeBench']
assert all(r['distinct_support_models']==3 and r['supports']==3 and r['query_source_model_disjoint'] for r in a['roles'])
assert keys(a['roles'],'task')==set(read('scale_v24_dev/cross_source/airline/roster.json')['remaining'])
state=inv['STATE']; s=state['rows']
assert all(x['support_roles']==8 and x['queries']==2 and x['support_model_count']==2 and x['distinct_query_trials_vs_supports'] for x in s)
oro=inv['ORO']; enrolled=keys(read('scale_v39_dev/roster.json')['tasks'],'task'); assert enrolled==keys(oro['rows'],'task')
prior=read('scale_v24_dev/formal_feasibility/results.json')['reference_audit']
exposed={stage:{ep:{'all_strengths':v['states'],'tasks_with_direct_satisfied':v['tasks_with_direct_satisfied']} for ep,v in prior[stage]['endpoints'].items()} for stage in ['v21_AgentChange','v23_AgentChange']}
v8=read('scale_v8_dev/airline_retail_inventory/conclusions.json')
snorkel=read('scale_v15_dev/snorkel/summary.json')
mcp=read('scale_v41_dev/reserve_roles.json'); rel=read('scale_v47_dev/filesystem/registration.json')
mcp_all={r['task'] for r in mcp['rows'] if r['definition_all_exact']}
assert len(mcp_all)==45 and keys(rel['tasks'],'task')<=mcp_all and len(rel['tasks'])==6
tac=read('scale_v45_dev/feasibility/role_plan/manifest.json'); cohort=read('scale_v46_dev/registration.json')
assert keys(cohort['tasks'],'task')<=keys(tac['tasks'],'task')
out={'access':'Only listed metadata and published historical aggregates. No held-out records, labels, services or models. Unknown denominators are null.',
 'original_tau':{'initial_seen_family_ids':len(old),'v6_consumed':len(q['development']),'remaining_retail':len(fresh),'known_family_counts':dict(Counter(r['family'] for r in fresh)),'source_developers':2,'structure':'Prior paired trial-allocation screen; recheck the exact 38 newly projected Q slots and full conditions before inclusion. No three disjoint Support models.','new_family_ladder_remainder':f['new_family_ids_remaining_in_the_original_47_task_ladder'],'known_reference_positive_tasks':None,'known_reference_satisfied_tasks':None},
 'agentchange_airline':{'initial_usable':53,'already_development':a['prior_exposed'],'remaining':len(a['roles']),'three_support_models_separate_fourth_query':len(a['roles']),'goal_sequence_proxies':a['goal_sequence_proxies'],'new_goal_sequence_proxies':a['proxies_unseen_in_used'],'different_user_initialization_overrides':a['distinct_declared_initial_override_digests'],'proven_independent_families':None,'known_reference_positive_tasks':None,'known_reference_satisfied_tasks':None,'previous_only':exposed},
 'other_capacities':{'STATE_Travel':{'candidate_keys':len(s),'source_models':2,'roles':'8S2Q; trials disjoint, both models reused','scope':'Travel component constraints and reports, no automatic equivalence to policy-defined pre-write authorization.'},'ORO_untouched_from_v36':len(keys(oro['rows'],'task')-enrolled),'tau2_confirmed_cross_version_new':v8['global_newly_admissible'],'Snorkel_strict_receipt_4S2Q':snorkel['model_disjoint_pool_capacity_tasks']['strict_receipt_4S2Q'],'Snorkel_strict_receipt_8S2Q':snorkel['model_disjoint_pool_capacity_tasks']['strict_receipt_8S2Q'],'MCPMark_matching_office_remaining':len(mcp_all-keys(rel['tasks'],'task')),'TAC_ordinary_remaining':len(keys(tac['tasks'],'task')-keys(cohort['tasks'],'task'))},
 'conclusion':'No additional confirmed unopened, family-novel, direct C+R positive/negative sample among these named local inventories. Under strict 3 different Support models and independent fourth model, the actionable already-known candidate is AgentChangeBench 24. Cross-source unverified identities are not pooled.',
 'input_sha256':sha}
data=(json.dumps(out,ensure_ascii=False,sort_keys=True,indent=2)+'\n').encode()
target=HERE/'ledger.json'
if target.exists(): assert data==target.read_bytes(),target
else:target.write_bytes(data)
print('Output SHA256',sha256(data).hexdigest())
