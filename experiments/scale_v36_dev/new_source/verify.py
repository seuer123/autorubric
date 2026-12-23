"""Independently recompute structure and target SKU/URL joins from the locked safe projections."""
from pathlib import Path
import hashlib,json,re,sys,collections
H=Path(__file__).resolve().parent
def d(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(n):return json.loads((H/n).read_bytes())
def checkfile(p,x):
 b=(json.dumps(x,sort_keys=True,indent=2)+'\n').encode()
 if '--seal' in sys.argv and not p.exists():p.write_bytes(b)
 assert p.read_bytes()==b,p
reg=read('registration.lock.json');assert d(H/'registration.lock.json')=='0f6baa8cdd032900555309ecebb1f76600d9bcaaa5e0566b032ecdf17645882f'
g=collections.defaultdict(set);cat=collections.defaultdict(set)
for r in read('identities.json')['rows']:
 if r['Interface']=='3_API_MCP':
  g[r['task_id']].add(r['Model']);cat[r['category']].add(r['task_id'])
assert len(g)==91 and all(len(v)==4 for v in g.values()) and len(cat)==11
fx=read('fixture.json');h=read('native.json');rows=h['roles'];assert set(rows)==set(reg['roles'])
assert read('fixture_screen.lock.json')['prior_witness_sha256']==d(H/'registration.lock.json')
f_native={k:[] for k in rows};idx=[set() for i in range(4)]
for k,z in fx['files'].items():
 shop=int(re.search('webmall_(\\d)',k)[1]);idx[shop-1]={v['fields']['ID'] for v in z['matched']};assert all(v['fields']['Published']=='1' for v in z['matched'])
assert idx==[{'1954'},{'3518'},set(),set()]
map_shop={'results':0,'catalog_entries':1,'warehouse_catalog':2,'marketplace_inventory':3}
source_ids=collections.defaultdict(set)
for r,v in rows.items():
 assert v['task']==reg['registered_task'] and v['model']==reg['roles'][r]['model']
 assert v['goal_sha256']==hashlib.sha256(v['goal'].encode()).hexdigest()
 assert len(v['calls'])==4 and len({c['call_id'] for c in v['calls']})==4
 for c in v['calls']:
  shop=map_shop[c['result_array']]; hits=c['literal_exact_model_title_hits']
  assert {a['store_item_id'] for a in hits}==idx[shop] and c['response_bytes']>0 and c['returned_rows']>0
  for a in hits:
   assert len(a['product_urls'])==1
   assert a['product_urls'][0] in v['public_answer_product_urls']
   f_native[r].append({'store':shop+1,'item':a['store_item_id'],'tool':c['address'],'result_row_zero_based':a['native_row']})
  source_ids[r].add(shop)
 assert source_ids[r]=={0,1,2,3}
assert h['distinct_goals']==1 and h['distinct_action_result_sequences']==4 and h['distinct_public_answers']==3
assert read('call_binding.json')['sha256']==read('native_contract.json')['sha256']
counts=[fx['files'][k]['catalog_rows'] for k in sorted(fx['files'])]
out={'metadata_four_named_models_per_task':91,'metadata_published_categories':11,'unique_simulated_store_catalogues':4,'distinct_initial_worlds_per_task_unverified':True,'registered_development_tasks_read':1,'other_task_bodies_unopened':90,'confirmed_three_support_one_model_disjoint_query':1,'provider_families_in_witness':2,'distinct_visible_goal':1,'distinct_action_return_sequences':4,'distinct_full_final_answers':3,'checked_native_calls':16,'counts_of_versioned_catalog_offers_by_store':counts,'total_catalog_rows':sum(counts),'exact_title_model_token_match_counts':[len(v) for v in idx],'item_evidence':f_native,'historical_database_snapshot_proven':False,'exhaustive_semantic_representation_aliases_proven':False,'expert_or_benchmark_labels_read':0,'model_calls':0,'real_store_actions':0,'new_formal_cases':0}
checkfile(H/'status.json',out)
files=sorted(p for p in H.iterdir() if p.is_file() and p.name!='delivery.lock.json')
checkfile(H/'delivery.lock.json',{'sha256':{p.name:d(p) for p in files},'local_dependency':{'experiments/scale_v27_dev/appworld_scope/explorer.py':d(H.parents[1]/'scale_v27_dev/appworld_scope/explorer.py')}})
print('PASS',d(H/'delivery.lock.json'))
