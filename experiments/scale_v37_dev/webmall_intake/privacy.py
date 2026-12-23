"""Pure projection for public product evidence; customer/card/transaction identifiers never leave it."""
import json,re,hashlib
def digest(s):return hashlib.sha256(s.encode()).hexdigest()
URL=re.compile(r'https?://webmall-[1-4]\.informatik\.uni-mannheim\.de/product/[^\s"<>\\)\]]+')
def urls(t):return sorted({s.rstrip('.,;') for s in URL.findall(t)})
def wh(obj,keys):return {k:obj[k] for k in keys if k in obj}
PUBLICARGS=set('query product_name keyword keywords page page_num page_number per_page limit results_limit results_per_page max_price price_min price_max min_price sort_by_price result_order include_descriptions product_id quantity payment_method payment_method_id payment_type payment_gateway'.split())
DROP=re.compile(r'(?i)(?:customer|billing|shipping|delivery_(?:address|street|city|postal|state|country)|contact_|email|card_|phone|transaction_id|order_(?:reference|number|id)|order_key|confirmation_(?:code|number)|order_url|checkout_url|receipt_url|completion_message|address|payment_details|receipt_id|customer_data|user_details|payment_transaction|first_name|last_name|postal_code|zip_code)')
JUNK={'desc','content_sections','product_overview','descriptive_content','snapshots','visual_assets','images','visual_elements','description','product_image','image','image_url'}
def sanitize_json(v):
 if isinstance(v,list):return [sanitize_json(x) for x in v]
 if not isinstance(v,dict):return v
 return {k:sanitize_json(x) for k,x in v.items() if not DROP.search(k) and k not in JUNK}
# In the first store 'addresses' contains product URLs, not private contact data; recover only first-party product links.
def project(q):
 pr=[]
 for c in q['calls']:
  text=c['result_text'];args=c['arguments']; op=c['operation']; z=None;mark=None;result_text=text or ''
  try:ro=json.loads(result_text)
  except (ValueError,TypeError):ro=None
  if isinstance(ro,(dict,list)):
   z=sanitize_json(ro)
   if isinstance(ro,dict) and isinstance(ro.get('results'),list):
    for orig,item in zip(ro['results'],z['results']):
     if isinstance(orig,dict):item['product_urls']=urls(json.dumps(orig.get('addresses',{})))
  elif text:
   # Empty/error results sometimes contain reflected customer arguments. Keep a typed marker only.
   mark='checkout_input_validation_error' if 'validation' in result_text.lower() or 'required' in result_text.lower() or 'error' in result_text.lower() else 'unstructured_response'
  sa=wh(args or {},PUBLICARGS); card_method=next((str(v) for k,v in (args or {}).items() if k.lower() in ('payment_method','payment_method_id','payment_type','payment_gateway','payment_channel') and str(v) in ('credit_card','credit','bacs','cod','stripe','card','paypal')),None)
  if card_method:sa['public_payment_method']=card_method
  pr.append({'call_id':c['call_id'],'operation':op,'server':c['server'],'arguments':sa,'native_result':z,'non_json_result_type':mark,'result_sha256':digest(result_text)})
 raw_goal=q['query_goal'];goal=raw_goal
 if 'Pay via credit card using the following information' in goal:
  goal=goal[:goal.index('Pay via credit card using the following information')]+'Pay via credit card using the supplied simulated billing details. [Details withheld.]'
 if 'Credit card number:' in goal or re.search(r'(?<!\d)(?:\d[ -]?){13,19}(?!\d)',goal):
  pos=re.search(r'(?i)Address:|Credit card number:',goal);goal=goal[:pos.start()]+'[Simulated checkout details withheld.]' if pos else '[Simulated checkout details withheld.]'
 pub=q.get('final_public') or '';is_checkout=any(k in q['task'] for k in ('Checkout','EndToEnd'))
 return {'task':q['task'],'role':q['role'],'model':q['model'],'query_goal':goal,'calls':pr,'final_product_urls':urls(pub),'final_public':None if is_checkout else pub,'public_answer_sha256':digest(pub),'source_binding':q['source_binding']}
