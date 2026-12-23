"""Offline verification of enrollment, four roles, independent evidence status and material bounds."""
from register import *
from collections import Counter
import subprocess,sys
def saved(name,value):
 p=H/name;b=(json.dumps(value,sort_keys=True,indent=2,ensure_ascii=False)+'\n').encode()
 if '--seal' in sys.argv and not p.exists():p.write_bytes(b)
 assert p.read_bytes()==b,p
for script in ('register.py','release.py','evaluate_sources.py'):
 subprocess.run([sys.executable,'-B',str(H/script)],cwd=H,check=True,stdout=subprocess.DEVNULL)
reg=read(H/'registration.lock.json');z=read(H/'native_index.json');rows=read(H/'reference_availability.json')['rows']
assert len(reg['protected_unopened_task_ids'])==84 and len(rows)==6 and len(z)==4
fees=read(H/'payment_check.json');forms=read(H/'extra_evidence.json')
defs=read(H/'definitions.json')['registered'];counts=Counter(); meta=[];ng=0
for t in reg['registered']:
 k=t['task'];assert k in defs
 views={r:read(H/'visible'/r/(k+'.json')) for r in z};n=sum(len(v['calls']) for v in views.values())
 for role,v in views.items():
  ids=[c['call_id'] for c in v['calls']];assert all(ids) and len(set(ids))==len(ids)
  assert all(c['result_sha256'] and (c['native_result'] is not None or c['non_json_result_type']) for c in v['calls'])
  counts[role]+=len(ids)
 raw=len({v['source_binding']['goal_sha256'] for v in views.values()});ng+=raw==1
 unique=lambda v:len(set(v))
 execs=unique(sh(json.dumps([(c['operation'],c['arguments'],c['result_sha256']) for c in v['calls']],sort_keys=True).encode()) for v in views.values())
 assert execs==4
 meta.append({'task':k,'distinct_whole_user_request_hashes':raw,'distinct_sanitized_business_goals':unique(v['query_goal'] for v in views.values()),'distinct_sequences':execs,'support_call_counts':[len(views[r]['calls']) for r in ('S1','S2','S3')],'query_calls':len(views['Q1']['calls']),'observed_native_calls':n,'catalog_reference_state':next(r['state'] for r in rows if r['task']==k)})
assert ng==4 and sum(counts.values())==149
maps=read(H/'goal_binding.json')['goal_field_equal_to_q_without_private_values'];assert len(maps)==2
for fields in maps.values():
 assert fields['recipient_address']=={'S1':False,'S2':True,'S3':True,'Q1':True}
 assert all(all(v.values()) for k,v in fields.items() if k!='recipient_address')
assert all(v['identity_count']==v['distinct_identity_count']==91 and v['nonregistered_records_decoded']==0 and len(v['registered_native'])==6 for v in z.values())
stats={'registration_sha256':dig(H/'registration.lock.json'),'tasks':meta,'prior_known_task_count':1,'new_development_tasks':6,'protected_task_ids':84,'named_models_per_task':4,'distinct_public_execution_sequences_per_task':4,'role_call_counts':dict(counts),'total_native_calls':sum(counts.values()),'raw_full_request_equal_for_all_roles':ng,'business_request_equal_for_all_roles':6,'roles_share_all_requested_address_values':4,'runtime_empty_cart_observed_for_all_shops_before_write':0,'native_write_goals':3,'strict_source_snapshot_admission':0,'catalogue_supported_fixed_query_states':dict(Counter(r['state'] for r in rows)),'registered_cases_with_usable_scoped_reference':sum(r['state']!='unknown' for r in rows),'all_historical_backend_versions_proven':False,'physical_input_archive_bytes_processed':sum(a['transferred_bytes'] for a in z.values()),'projected_records':24,'foreign_records_parsed_or_scores_used':0,'models_called':0,'new_confirmatory_cases':0}
saved('status.json',stats)
all_files=sorted(f for f in H.rglob('*') if f.is_file() and '__pycache__' not in f.parts and f.name!='delivery.lock.json')
saved('delivery.lock.json',{'sha256':{str(p.relative_to(H)):dig(p) for p in all_files},'sources':{'previous_source_delivery':dig(OLD/'delivery.lock.json'),'inert_field_scanner':dig(E/'scale_v27_dev/appworld_scope/explorer.py')}})
print('PASS',dig(H/'delivery.lock.json'))
