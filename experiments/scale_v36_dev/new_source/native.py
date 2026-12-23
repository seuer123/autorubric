"""Produce source-linked, grade-free native receipt witnesses for one registered product query."""
from witness import *
from urllib.parse import urlsplit
from collections import Counter
MATCH=re.compile(r'(?i)(?<![a-z\d])5900x(?![a-z\d])')
URLS=re.compile(r'https?://webmall-[1-4]\.informatik\.uni-mannheim\.de/product/[^\s\"<>\\)\]]+')
SPECS={'results':('ID','label'),'catalog_entries':('catalog_entry_id','merchandise_title'),'warehouse_catalog':('warehouse_sku_code','merchandise_designation'),'marketplace_inventory':('catalog_sku_code','item_designation')}
def hash_obj(a):return sha(json.dumps(a,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode())
def urls(obj):
 txt=obj if isinstance(obj,str) else json.dumps(obj,ensure_ascii=False)
 return sorted({s.rstrip('.,;') for s in URLS.findall(txt)})
def project(pair):
 role,spec=pair
 _,q=safe_one(pair)
 refs=[];ids=[]; an_urls=urls(q['answer']);body=[]
 for step,c in enumerate(q['calls'],1):
  tid=c['tool_call_id'];assert isinstance(tid,str) and tid;ids.append(tid)
  val=c['tool_output_raw'];assert isinstance(val,str) and val.strip()
  try:r=json.loads(val)
  except ValueError:r={}
  key=next((x for x in SPECS if x in r),None); hits=[]
  if key:
   id_key,name_key=SPECS[key];rows=r[key]
   for ix,v in enumerate(rows):
    label=v[name_key]
    if MATCH.search(label):
     links=urls(v)
     hits.append({'native_row':ix,'store_item_id':str(v[id_key]),'title':label,'product_urls':links})
  refs.append({'address':f"C{step}",'call_id':tid,'tool':c['tool_name'],'server':c['mcp_server'],'arguments_sha256':hash_obj(c['tool_arguments']),'search_args':{k:v for k,v in c['tool_arguments'].items() if k in ('query','search_term','keywords','keyword','search_query','query_text','search_terms')},'response_sha256':sha(val.encode()),'response_bytes':len(val.encode()),'result_array':key,'returned_rows':len(r[key]) if key else None,'literal_exact_model_title_hits':hits})
  body.append((c['tool_name'],c['tool_arguments'],sha(val.encode())))
 assert len(ids)==len(set(ids)) and len(refs)>=1
 return role,{'role':role,'model':spec['model'],'task':REG['registered_task'],'source_path':spec['path'],'file_git_blob':spec['git_blob'],'pinned_prefix_bytes':1048576,'prefix_sha256':q['prefix_sha256'],'source_row_byte_range_half_open':[q['start'],q['end']],'registered_record_sha256':q['original_record_sha256'],'goal_sha256':sha(q['goal'].encode()),'goal':q['goal'],'calls':refs,'public_answer_sha256':sha(q['answer'].encode()),'public_answer_product_urls':an_urls,'search_execution_sha256':hash_obj(body)}
if __name__=='__main__':
 with ThreadPoolExecutor(max_workers=4) as ex:out=dict(ex.map(project,REG['roles'].items()))
 results={'roles':out,'distinct_goals':len({v['goal_sha256'] for v in out.values()}),'distinct_action_result_sequences':len({v['search_execution_sha256'] for v in out.values()}),'distinct_public_answers':len({v['public_answer_sha256'] for v in out.values()})}
 save('native.json',results)
 print('OPCOUNTS',[(k,len(v['calls']),[[h['store_item_id'] for h in c['literal_exact_model_title_hits']] for c in v['calls']]) for k,v in out.items()])
