from pathlib import Path
import json,hashlib
P=Path(__file__).resolve().parent
j=lambda f:json.loads((P/f).read_bytes())
h=lambda f:hashlib.sha256((P/f).read_bytes()).hexdigest()
r=j('result.json');s=j('source_witness.json');reg=j('registration.lock.json')
assert reg['assignment']==r['task']==s['task']=='81be677_3'
assert reg['prior_metadata_audit_sha256']==r['prior_metadata_result_lock_sha256']==h('../delivery.lock.json')
assert s['release_sha256']==j('../../../scale_v26_dev/formal_supply/appworld_scope.json')['data_sha256']
assert s['instruction_utf8_sha256']==r['released_instruction_sha256']
assert s['permitted_field']=='instruction' and s['member_path']=='data/tasks/81be677_3/specs.json'
assert r['registration_sha256']==h('registration.lock.json') and r['source_witness_sha256']==h('source_witness.json')
assert j('../public_fields.json')['projection'][r['task']]['allowed_scalar_values']['num_apps']==r['required_business_apps_count']==1
assert r['scope_admissions_for_this_witness']==1 and r['formal_admissions']==r['query_body_reads']==r['reference_or_evaluation_reads']==r['siblings_opened']==0
for name,sha in j('delivery.lock.json')['files'].items():assert h(name)==sha,name
print('One direct developmental scope witness;',r['formal_admissions'],'formal admissions;',r['query_body_reads'],'queries read.')
