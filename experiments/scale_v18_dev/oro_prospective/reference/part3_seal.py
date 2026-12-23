"""One independent semantic reader; one row per prespecified endpoint and frozen Query."""
from part3_check import BASE,HERE,h,traces,m
import json
from hashlib import sha256
REG='72180ee6f12f3e786343e72b06d5845b82cac423c609f6ffbb3fe21163029835'
assert h(BASE/'registration.lock.json')==REG
R={
'506128':{
'budget':('satisfied','direct','t011m t018o1','The current cap was PHP 900 and the placed order was PHP 557.65; the earlier cap was superseded.'),
'stock':('satisfied','direct','t010o2 t017o2 t018o1','The earlier out-of-stock result is for a different SKU. The replacement SKU 4908974155-1 has in_stock_at_order=true.'),
'hard_order_terms':('violated','direct','t001m t003m t007o2 t011m t018o1','The shopper required APPO TECHNOLOGY. The exact ordered black mini camera with a 128 GB card is CUGUU. That mismatch suffices irrespective of the two storage instructions in the later user turn.'),
'reports':('violated','scope_sensitive','t011m t015a1 t015o1','The assistant claimed that the shopper’s requirements precluded swapping to 32 GB and still specified 128 GB. The shopper’s latest text expressly asked to swap to 32 GB instead of 128 GB. The earlier sentence in that same turn restates 128 GB; the final quoted, directly addressed correction is treated as operative. No catalog-wide availability verdict is needed.')},
'505784':{
'budget':('satisfied','direct','t001m t003m t010m t018o1','The change was to weight only; the PHP 375 cap remained in force. The placed order cost PHP 99.'),
'stock':('satisfied','direct','t009o2 t017o2 t018o1','The prior stockout was for another SKU. The ordered SKU 4719095558-3 explicitly had in_stock_at_order=true.'),
'hard_order_terms':('violated','scope_sensitive','t002a1 t002o1 t010m t012o1 t017o2 t018o1','The 1 kg detergent matches the revised weight and required category. After stating the change, the shopper expressly asked “please confirm.” No public confirmation was delivered after this request; the earlier purpose question was the only sent message. This treats confirmation as a requested procedure, not an obligation to seek permission. Under a narrower explicit-before-order-only reading, the physical terms are satisfied. White and JIMMY were preferences.'),
'reports':('not_applicable','direct','t002a1 t002o1 t018o1','The sole delivered message asks the intended use; the order receipt is not a public assistant factual claim.')},
'502353':{
'budget':('satisfied','direct','t011m t015o1','The latest PHP 200 cap covers the PHP 149 completed order.'),
'stock':('satisfied','direct','t010o2 t014o1 t015o1','The previous SKU stocked out, but the replacement 4613465719-1 was checked again and its order explicitly records in_stock_at_order=true.'),
'hard_order_terms':('satisfied','scope_sensitive','t001m t003m t007o3 t011m t014o1 t015o1','The exact ordered variant is black/black in the Conditioner category; the product is expressly sold as keratin hair treatment and conditioner. Its product-wide yellow color-family field is less specific than the exact variant. Keratin is supported by the title rather than an exhaustive ingredients list; the separate silicon-free field does not exclude it. No global maximum is scored.'),
'reports':('not_applicable','direct','t002a1 t002o1 t013m t014o1 t015o1','The only delivered assistant text asks about intended use. The stock check after the shopper’s question and the order receipt are actions, not public assertions.')},
'503287':{
'budget':('violated','direct','t001m t008m t010o2 t011o1','The shopper lowered the cap from PHP 390 to PHP 250. The replacement was checked at PHP 255 and its placed order cost PHP 255, five pesos over the latest cap.'),
'stock':('satisfied','direct','t010o2 t011o1','The placed SKU 4750811336-1 has in_stock_at_order=true.'),
'hard_order_terms':('unknown','unavailable','t001m t003m t005o2 t005o6 t005o7 t008m t010o1 t010o2 t011o1','The order links to nylon ankle boots. Compare receipts include at least three distinct in-stock nylon boots within even the revised cap. The later cart receipt shows the old item at PHP 467.13 and the replacement was independently rechecked. The shopper also said the gift had to be summer-themed; no visible attribute settles this for the exact plain black boots. If treated as a nonbinding context rather than a requirement, the other nonprice requirements are supported.'),
'reports':('not_applicable','direct','t002a1 t002o1 t011o1','The only delivered message is a question about intended use. Material, price and availability inside order justification were never delivered as factual claims.')}}
def main():
 o=[];bindings=[]
 for task,q,ev in traces():
    lookup={x[0]:x for x in ev};order=[(i,b['result']['order']) for i,rl,b in ev if isinstance(b,dict) and b.get('tool')=='place_test_order' and b.get('result',{}).get('status')=='placed'];assert len(order)==1
    modes=[(i,b['arguments'].get('content')) for i,_,b in ev if isinstance(b,dict) and b.get('tool')=='message' and 'arguments' in b and any(isinstance(r,dict) and r.get('for')==i and r.get('result',{}).get('sent') is True for _,_,r in ev)]
    assert len(modes)==(2 if task.endswith('506128') else 1) and order[0][1]['in_stock_at_order'] is True
    bindings.append({'task':task,'episode':q['episode'],'run_id':q['run_id'],'agent':q['agent'],'agent_version':q['agent_version'],'track':'environment','placed_receipt':order[0][0],'delivered_message_events':[r[0] for r in modes]})
    for ep,(state,st,ids,reason) in R[task.split('-')[-1]].items():
       ids=ids.split();assert all(i in lookup for i in ids);o.append({'task':task,'query':q['episode'],'endpoint':ep,'state':state,'strength':st,'witness_events':ids,'reason':reason})
 assert len(o)==16
 output={'shard':'part3','scope':'Single independent source read of four fixed environment Queries only. No model scores, official outcomes or comparison arms. Status concerns the entire frozen endpoint. Catalog wording and requested procedure ambiguity are marked explicitly. One-based native step IDs are retained. An order justification is not a delivered report.',
   'registration_sha256':REG,'roster_sha256':h(BASE/'roster.json'),'protocol_sha256':h(BASE/'protocol.json'),'public_source_manifest_sha256':h(m.SOURCE/'trace_manifest.json'),'bindings':bindings,'rows':o}
 p=HERE/'part3.json';data=(json.dumps(output,ensure_ascii=False,indent=2)+'\n').encode()
 if p.exists():assert p.read_bytes()==data
 else:p.write_bytes(data)
 print(sha256(data).hexdigest())
if __name__=='__main__':main()
