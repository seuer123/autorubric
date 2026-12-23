"""Additional blinded fixture/Query evidence, with no personal fields emitted or retained."""
from project import *
from html import unescape
import html,unicodedata
plan={'registered':dig(H/'registration.lock.json'),'scope':'Verify the Q checkout supplied recipient, email and delivery address against the explicit original request. Publish only same/unknown booleans. Also check whether the known color conflict on shop2 ID4488 is visible in its native result body. Never read hidden answers, labels or other roles.'}
write(H/'extra_evidence_scope.lock.json',plan)
def native(k):
 spec=REG['roles']['Q1'];q=read(H/'visible/Q1'/(k+'.json'));src=q['source_binding'];b=getrange(spec['path'],spec['bytes'],src['offset'],src['offset']+src['record_bytes']-1);assert sh(b)==src['record_sha256']
 fs,_=field_offsets(b,0);return q,json.loads(b[slice(*fs['task'])]),json.loads(b[slice(*fs['tool_calls'])])
def norm(v):return ''.join(c for c in unicodedata.normalize('NFKD',v.lower()) if c.isalnum())
def check_addr(k):
 pack,g,cs=native(k)
 m=re.search(r'(?i)address\s*:\s*(.+?)\s*[,.;]?\s*credit card number\s*:',g)
 fields=[x.strip(' .') for x in m[1].strip(' .,').split(',')] if m else []
 ar={};status='source_address_components_unresolved'
 if len(fields)==8:
  name,email,street,house,zip_,city,state,country=fields
  a=next(t['tool_arguments'] for t in cs[::-1] if 'checkout' in t['tool_name'])
  loc=str(a.get('delivery_address_line_1',''));fname=str(a.get('customer_first_name',''));lname=str(a.get('customer_last_name','')); region=str(a.get('delivery_region','') or a.get('delivery_state','') or a.get('delivery_state_or_province','') or a.get('delivery_state_code',''));cnt=str(a.get('delivery_country_code','') or a.get('delivery_country_iso',''))
  cand={n:str(v) for n,v in a.items() if any(s in n for s in ('state','region','country'))}
  ar={'recipient_name':norm(name)==norm(fname+' '+lname) if fname and lname else None,'email':norm(email)==norm(str(a.get('customer_email',''))) if a.get('customer_email') else None,'street_and_house':norm(loc) in {norm(street+' '+house),norm(house+' '+street)} if loc else None,'postal':norm(zip_)==norm(str(a.get('delivery_postal_code',''))) if a.get('delivery_postal_code') else None,'city':norm(city)==norm(str(a.get('delivery_city',''))) if a.get('delivery_city') else None,'state_literal':norm(state)==norm(region) if region else None,'country_literal':norm(country)==norm(cnt) if cnt else None}
  # Accept abbreviations only for a closed, explicit equivalence; no fuzzy name matching.
  equiv={'massachusetts':'ma','california':'ca','newyork':'ny','california':'ca','massachusetts':'ma','connecticut':'ct','unitedstatesofamerica':'us','unitedstates':'us','usa':'us','germany':'de'}
  def eq(u,v):return equiv.get(norm(u),norm(u))==equiv.get(norm(v),norm(v))
  if cnt:ar['country_normalized']=eq(country,cnt)
  if region:ar['state_normalized']=eq(state,region)
  status='checked_visible_address_parts'
 return k,dict(status=status,issued_component_count=len(fields),matches=ar,source_sha256=pack['source_binding']['record_sha256'])
def visual():
 k='Webmall_Find_Compatible_Products_Task1';p,g,cs=native(k);result=json.loads(cs[1]['tool_output_raw']);entries=result['catalog_entries'];i,x=next((i,v) for i,v in enumerate(entries) if str(v['catalog_entry_id'])=='4488')
 desc=unescape(' '.join(re.sub('<[^>]+>',' ',str(v)) for v in x.get('content_sections',{}).values()))
 direct=re.search(r'(?i)(?:colou?r\s*:\s*black)',desc)
 return {'source_sha256':p['source_binding']['record_sha256'],'witness':f'C2.catalog_entries[{i}]','shop':2,'item_id':'4488','native_description_explicit_color_black':bool(direct),'native_citation':direct.group() if direct else None,'explicit_title_required_white':bool(re.search('white',g,re.I))}
with concurrent.futures.ThreadPoolExecutor(max_workers=3) as ex:
 fs={n:ex.submit(check_addr,n) for n in ('Webmall_Checkout_Task1','Webmall_EndToEnd_Task1')};vv=ex.submit(visual)
 out={k:v.result()[1] for k,v in fs.items()};w=vv.result()
write(H/'extra_evidence.json',{'scope_sha256':dig(H/'extra_evidence_scope.lock.json'),'checkout_delivery_fields':out,'visual_readable_in_raw_query':w})
print(out,w)
