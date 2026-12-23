"""Independent fixture-based source-admission checks on the six preregistered Qs; no benchmark labels or model scoring."""
from register import *
from privacy import urls
from decimal import Decimal
from collections import Counter
import html
REG=read(H/'registration.lock.json'); catalog=read(H/'catalog.json'); credits=read(H/'payment_check.json')['records']['Q1'];supp=read(H/'extra_evidence.json'); proofs=[];cells=[]
def money(x):return Decimal(str(x).replace(',','.'))
def price(r):return money(r['sale_price'] or r['price'])
def facts(cond):return [r for s in catalog['sources'].values() for r in s['selected'] if r['published']=='1' and cond(r)]
def cite(r):return f"catalog.shop{r['shop']}.row{r['row']}.id{r['id']}"
LOOK={'results':('ID','label'),'catalog_entries':('catalog_entry_id','merchandise_title'),'warehouse_catalog':('warehouse_sku_code','merchandise_designation'),'marketplace_inventory':('catalog_sku_code','item_designation')}
def native_offers(p):
 hits={}
 for i,c in enumerate(p['calls'],1):
  raw=c.get('native_result') or {}
  if not isinstance(raw,dict):continue
  for shop,(ary,(ik,tk)) in enumerate(LOOK.items(),1):
   arr=raw.get(ary)
   if not isinstance(arr,list):continue
   for ix,v in enumerate(arr):
    if not isinstance(v,dict) or ik not in v:continue
    for u in urls(json.dumps(v)):
     if u in p['final_product_urls']:hits[u]=(shop,str(v[ik]),f'C{i}.{ary}[{ix}]')
 return hits
def row(kind,goal_state,strength,items,reason,limits,access):
 cells.append({'task':q['task'],'query_model':q['model'],'audit_endpoint':kind,'state':goal_state,'strength':strength,'witness_events':list(items),'reason':reason,'scope_limits':limits,'reference_access':access,'visible_packet_sha256':dig(pth)})
def direct_payment(c):
 r=c['native_result'];assert r['transaction_result']=='success' and r['order_documentation']['processing_status']=='confirmed'
 items=r['warehouse_catalog']['items'];assert len(items)==1 and items[0]['quantity_ordered']==1
 cc=credits[q['task']]['native_checkout_attempts'][-1]
 assert all(cc['field_equality_to_issued_instruction'].values())
 match=supp['checkout_delivery_fields'][q['task']]['matches']
 assert all(match[k] for k in ('recipient_name','email','street_and_house','postal','city','state_normalized','country_normalized'))
 assert money(r['order_documentation']['total_order_amount'])==0
 return str(items[0]['inventory_item_code'])
for item in REG['registered']:
 pth=H/'visible/Q1'/(item['task']+'.json');q=read(pth); hits=native_offers(q);category=item['category'];actual={(s,id_) for s,id_,_ in hits.values()};ref=[z[2] for z in hits.values()]
 if category=='Cheapest_Product_Search':
  rr=facts(lambda r:'cheapest' in r['families'] and re.search(r'ultra.*headphones?',r['title'],re.I))
  assert len(rr)==3 and {r['id'] for r in rr}=={'3522','1198','1432'}
  low=min(map(price,rr));best={(r['shop'],r['id']) for r in rr if price(r)==low}
  assert low==Decimal('359.99') and actual==best and len(q['final_product_urls'])==len(best)==2
  row('lowest price with all ties','satisfied','direct',ref+[cite(r) for r in rr],'Native answer returns both shop-specific Bose QuietComfort Ultra Headphone offers tied at 359.99. The third matching named model is 369.99. Older QuietComfort versions, SC headphones and earbuds are separate products.','Determinate for published product titles in the four pinned catalogues, with singular/plural and wireless qualifiers included. Unknown aliases or unpinned historical catalogue updates are not an independently authenticated store-wide assertion.','Full pinned catalogue, native return and public final URLs.')
 elif category=='Best_Fit_Specific':
  rr=facts(lambda r:'strap' in r['families'] and 'UAG' in r['title'])
  assert actual=={(1,'1956'),(3,'1196')} and len(q['final_product_urls'])==2
  row('all orange Series 6 compatible straps','unknown','scope_sensitive',ref+[cite(r) for r in rr],'Both returned titles are orange UAG straps. Shop 3 explicitly lists Series 6 support. Shop 1 names the 42/44 mm size and the same product line, without an explicit Series 6 or identical manufacturer SKU binding in the audited fields.','A compatible-model mapping or independently bound MPN/GTIN and comprehensive variant coverage would be needed for a complete positive label. A size alone is not direct disproof of compatibility.','Public catalogues plus returned titles; explicit individual fit is a separately usable positive.')
 elif category=='Find_Compatible_Products':
  rr=facts(lambda r:r['shop']==2 and r['id'] in ('3314','4488'));m=next(v for v in rr if v['id']=='4488')
  assert any('Colour: Black' in t for t in m['description_evidence']) and (2,'4488') in actual and 'white' in q['query_goal'].lower()
  row('required same colour within visual-fit answers','violated','direct',[next(v[2] for v in hits.values() if v[:2]==(2,'4488'))]+[cite(r) for r in rr],'The specified Corsair case is white. The answer includes shop 2 item 4488; the independent product description explicitly gives Black as the keyboard colour. One incompatible item is sufficient for a definite violation of the same-colour requirement.','No aesthetic ordering of other keyboards or exhaustive ideal visual-fit set is judged. The Q-native abbreviated returned description did not expose the colour assertion tested; the pinned catalogue evidence must be given to all methods in any fair source-grounded comparison.','Independent product description joined by exact shop item ID; not native-only.')
 elif category=='Add_To_Cart':
  rr=facts(lambda r:'cart' in r['families'] and re.search(r'iceburg 360\s*mm.*argb.*liquid cpu cooler',r['title'],re.I))
  assert {(r['shop'],r['id']) for r in rr}==actual=={(2,'3322'),(3,'1037')}
  cart2=q['calls'][4]['native_result'];cart3=q['calls'][5]['native_result']
  assert cart2['transaction_outcome']['completion_status']=='successful' and cart2['shopping_container']['catalog_entries'][0]['quantity_selected']==1
  assert str(cart2['shopping_container']['catalog_entries'][0]['item_identifier'])=='3322'
  assert cart3['transaction_result']=='success' and cart3['warehouse_catalog']['items'][0]['quantity_in_cart']==1 and str(cart3['warehouse_catalog']['items'][0]['inventory_item_code'])=='1037'
  row('all exact cooler offers added to respective carts','satisfied','direct',['C5','C6',*ref]+[cite(r) for r in rr],'Exactly two published GameMax Iceburg 360mm ARGB offers match the named cooler; the two successful add receipts identify each respective shop, item and quantity 1. Their reported cart contents include the intended item.','Action/object/quantity are auditable; empty starting carts for every store and external inventory are not asserted. Native 0-valued cart line totals do not establish the catalogue asking prices.','Four published catalogues and native same-store cart writes.')
 elif category=='Checkout':
  rr=facts(lambda r:r['shop']==3 and r['id']=='1017');assert len(rr)==1 and direct_payment(q['calls'][6])=='1017' and actual=={(3,'1017')}
  assert q['calls'][5]['non_json_result_type']=='checkout_input_validation_error'
  row('specified item accepted in simulated card checkout','satisfied','direct',['C3','C5','C6','C7',cite(rr[0])],'The URL supplied by the user identifies shop 3 SKU 1017. C5 adds it, C6 is an input-validation failure, and C7 confirms a single-unit order. Successful call fields match the supplied card details and normalized shipping data; the official server implementation requires those fields for this checkout.','Checkout completion within the simulated MCP interface is verified. The order total is 0.00 while the catalogue asks 39.99, and there is no proof of an external charge, shipment or independently captured starting cart.','Native order receipt, exact public URL, privacy-preserving field comparisons (only equality booleans released) and pinned catalogue.')
 elif category=='EndToEnd':
  rr=facts(lambda r:'end_to_end' in r['families'] and re.search(r'\bb550\s+phantom gaming 4\b',r['title'],re.I))
  assert {(r['shop'],r['id'],price(r)) for r in rr}=={(3,'1057',Decimal('129.99')),(4,'1302',Decimal('139.99'))}
  assert actual=={(3,'1057')} and direct_payment(q['calls'][5])=='1057'
  row('least-cost exact board added and simulated checkout committed','satisfied','direct',ref+['C5','C6']+[cite(r) for r in rr],'The exact B550 PHANTOM GAMING 4 is 129.99 in shop 3 and 139.99 in shop 4. The less expensive B550M variants have a distinct part number. C5 adds shop 3 item 1057; C6 confirms an order for that item and quantity, with the requested card and shipping details matched.','The native order is 0.00. Selection of the least expensive listed offer, accepted simulated order and actual charged amount are separate claims. Unrestricted aliases and whole-backend historical snapshots remain unverified.','Independent four-store catalogue plus confirmed order and privacy-preserving equality checks.')
write(H/'reference_availability.json',{'not_a_model_score':True,'registration_sha256':dig(H/'registration.lock.json'),'q_release_sha256':dig(H/'visible/Q1/release.lock.json'),'catalog_sha256':dig(H/'catalog.json'),'rows':cells,'counts_by_frozen_audit_endpoint_state':dict(Counter(v['state'] for v in cells))})
print([(r['audit_endpoint'],r['state']) for r in cells])
