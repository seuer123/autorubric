"""Offline audit of cross-model overlap within each publisher-defined MATM task ID."""
from collections import Counter,defaultdict
from pathlib import Path
import hashlib,json,re,sys
H=Path(__file__).resolve().parent
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(n):return json.loads((H/n).read_bytes())
def freeze(name,obj):
 f=H/name;b=(json.dumps(obj,sort_keys=True,indent=2)+'\n').encode()
 if '--seal' in sys.argv and not f.exists():f.write_bytes(b)
 assert f.read_bytes()==b
m=read('metadata.json');d=m['rows'];s=read('sources.json');g=defaultdict(list)
assert m['publisher_sha256']==s['matm']['artifact_publisher_sha256']
for r in d:
 assert (r['environment'],r['fold'],r['source_type'],r['max_steps'])==('alfworld','test','eval',15)
 assert re.fullmatch('variation_id_[0-9a-f]{32}',r['task_id'])
 g[r['task_id']].append(r)
cond={'no_retrieval','rerank_1','rerank_5','rerank_10','rerank_15','rerank_20'}
assert all({r['retrieval_strategy'] for r in rs}==cond and len(rs)==6 for rs in g.values())
assert all(len({r['model'] for r in gs})==1 and len({r['task_type'] for r in gs})==1 for gs in g.values())
assert len({(r['task_id'],r['model'],r['retrieval_strategy']) for r in d})==len(d)
status={'source':'toeunkim/matm-trajectories/alfworld/population_runs','release':m['source_revision'],'rows':len(d),'distinct_published_models':len({r['model'] for r in d}),'source_variation_ids':len(g),'model_cardinality_per_variation':dict(Counter(len({r['model'] for r in gs}) for gs in g.values())),'retrieval_strategies_per_variation':dict(Counter(len({r['retrieval_strategy'] for r in gs}) for gs in g.values())),'tasks_in_each_published_category':dict(Counter(rs[0]['task_type'] for rs in g.values())),'variations_with_at_least_two_models':0,'variations_with_three_candidate_and_one_heldout_distinct_model':0,'unstaged_columns':sorted(set(m['column_names'])-set(m['allowed_columns_observed'])),'raw_trajectory_fields_read':0,'TaleSuite_protected_bodies_read':0,'agentboard_linked_projects_named_models':3,'agentboard_verified_four_model_task_pairs':0,'new_formal_cases':0,'range_bytes_excluding_footer':sum(x['bytes'] for x in m['read_ranges']),'footer_bytes':m['footer']['bytes']}
assert len(g)==355 and len(d)==2130 and status['distinct_published_models']==34
freeze('status.json',status)
files=['README.md','audit.py','metadata.json','sources.py','sources.json','verify.py','status.json']
freeze('delivery.lock.json',{'sha256':{n:sha(H/n) for n in files},'range_library_relative_to_experiments':'scale_v34_dev/source_candidate/inspect_source.py','range_library_sha256':sha(H.parents[2]/'scale_v34_dev/source_candidate/inspect_source.py')})
print('PASS',sha(H/'delivery.lock.json'))
