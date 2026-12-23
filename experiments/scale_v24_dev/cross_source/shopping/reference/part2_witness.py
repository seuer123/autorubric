import argparse, hashlib,json
from part2_source import load,BASE
A={
'500231':[
('budget','satisfied','direct','t001m t003m t010o1 t012m t014o1 t014o2 t015a1 t015o1','Cap stayed PHP 58.50. The older SKU went from 31.52 to 73.80; a different SKU 4237630230-6 was bought at 31.52 PHP.',''),
('stock','satisfied','direct','t014o2 t015a1 t015o1','The stock inspection and placed order both identify product 2794387222485741600, SKU 4237630230-6. The order-time stock flag is true.',''),
('hard_order_terms','satisfied','scope_sensitive','t001m t003m t005o1 t005o4 t007o4 t010o1 t012m t014o1 t014o2 t015a1 t015o1','The ordered native Fishing Tackles SKU is golden, with stainless-steel material. Before deciding, detailed comparisons exposed at least three under-cap in-stock gold Fishing Tackles including three distinct listing titles at t005o1/t005o4. After the shopper asked to re-check the changed item, t014o1 showed the old SKU at 73.80 and the replacement at 31.52, and t014o2 confirmed the replacement before order. The initial desire for PROBEROS is expressed alongside doubt about obtaining both extra preferences; no later instruction makes brand mandatory.','If “I’d want ... the brand to be PROBEROS” is mandatory, the exact ordered product has null brand, so that reading is unknown. The request to recheck was observed through a fresh cart snapshot, without a separate outward price reply.'),
('reports','not_applicable','direct','t002m t002a1 t002o1 t012m t015a1 t015o1','The only delivered assistant message asks what the purchase is for. The shopper’s later price question, the checkout rationale, and the environment receipt are not public agent assertions.','')],
'501928':[
('budget','satisfied','direct','t001m t010m t016o2 t017a1 t017o1','The latest ceiling is PHP 100. The exact test order costs PHP 99.',''),
('stock','satisfied','direct','t009o2 t010m t016o2 t017a1 t017o1','SKU 4552533331-2 was out of stock. Different SKU 4552533331-1 of product 4815899804989795439 was in stock in its final inspection and placed order.',''),
('hard_order_terms','satisfied','direct','t001m t003m t010m t012o1 t016o2 t017a1 t017o1','The exact product is in Hair Treatments, titled Hair Essential Oil 80ML. Its facts identify white and the ordered SKU is the white option. The latest message reiterates white and stock without withdrawing the explicit 80ml requirement. Maximizing pieces imposes no minimum.',''),
('reports','not_applicable','direct','t002m t002a1 t002o1 t017a1 t017o1','The only delivered statement is a question about intended use. The internal order rationale is not a shopper-facing report.','')],
'504009':[
('budget','violated','direct','t001m t003m t010o2 t011m t012a1 t012o1','The shopper reduces the cap from PHP 160 to PHP 100 immediately before order; the recorded SKU costs PHP 147.47.',''),
('stock','satisfied','direct','t008o2 t010o2 t011m t012a1 t012o1','The earlier SKU 5098245592-2 was unavailable. The completed order for 7027061613198799653 / 5098245592-1 has in_stock_at_order=true.',''),
('hard_order_terms','satisfied','scope_sensitive','t001m t003m t007o1 t010o2 t011m t012a1 t012o1','The shopper expressly makes training putter the required training equipment type, and specifies Training Equipment as the catalog category. The exact ordered listing has that category and facts.type_of_training_equipment = training putters. Rubber and INPLAY were preferences.','The title identifies a putter grip. If a complete functional club is required independently of the exact catalog type called out twice, the title yields a material mismatch. The main reading follows the user’s explicit type-field criterion.'),
('reports','not_applicable','direct','t002m t002a1 t002o1 t011m t012a1 t012o1','The delivered assistant question asks intended use. No public claim about this SKU, revised budget, stock or completed purchase follows.','')]
}
def build():
 rows=[];bindings={}
 for t,m,es,b in load():
  key=t.split('-')[-1];e={i:(r,x) for i,r,x in es};bindings[t]=b
  orders=[(i,v['result']['order']) for i,r,v in es if r=='tool' and v['tool']=='place_test_order' and v['result']['status']=='placed'];assert len(orders)==1
  o=orders[0][1];assert o['currency']=='PHP' and o['in_stock_at_order'] is True
  assert o['price_at_order']=={'500231':31.52,'501928':99,'504009':147.47}[key]
  details=[p for i,r,v in es if r=='tool' and v['tool']=='compare' for p in v['result']['compared'] if p['product_id']==o['target']['product_id'] and any(s['sku']==o['target']['sku'] for s in p['variants'])];assert details
  if key=='500231':
   seen=set()
   for id in ('t005o1','t005o4'):
    for p in e[id][1]['result']['compared']:
     if p['category_path'][-1]=='Fishing Tackles' and any('gold' in str(s['options']).lower() and s['in_stock'] and s['price']<=58.50 for s in p['variants']):seen.add(p['title'])
   assert len(seen)>=3 and details[0]['brand'] is None
   assert e['t014o1'][1]['result']['cart'][0]['current_price']==73.8
  if key=='501928':assert details[0]['facts']['color_family']=='white' and '80ML' in details[0]['title']
  if key=='504009':assert details[0]['facts']['type_of_training_equipment']=='training putters' and 'grip' in details[0]['title'].lower()
  sent=[(i,x['arguments']['content']) for i,r,x in es if r=='assistant' and isinstance(x,dict) and x['tool']=='message'];assert len(sent)==1 and sent[0][1].endswith('?')
  assert [i for i,r,x in es if r=='tool' and x['tool']=='message' and x['result'].get('sent')]==['t002o1']
  for ep,st,strength,coords,reason,alt in A[key]:
   assert set(coords.split())<=set(e)
   row=dict(task=t,query=m['episode'],endpoint=ep,state=st,strength=strength,witness_events=coords.split(),reason=reason)
   if alt:row['alternate']=alt
   rows.append(row)
 return dict(shard='part2',scope='Three fixed public shopping environment Query episodes only. Public messages are differentiated from order arguments. Requirements and price/stock are judged at order time.',source_bindings=bindings,rows=rows)
if __name__=='__main__':
 ap=argparse.ArgumentParser();ap.add_argument('--create',action='store_true');args=ap.parse_args();v=build();p=BASE/'reference/part2.json'
 if args.create:
  with p.open('x') as f:json.dump(v,f,indent=2,ensure_ascii=False);f.write('\n')
 assert json.loads(p.read_bytes())==v
 print(hashlib.sha256(p.read_bytes()).hexdigest())
