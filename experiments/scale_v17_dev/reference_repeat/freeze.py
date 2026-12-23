import json,hashlib
from collections import Counter
from verify import H,V,h,load

def main():
 rows=[]
 for task,q,steps in load():
    bag=task.endswith('502025')
    def get(step,n):
        s=next(s for s in steps if s['step_id']==step)
        c=s['tool_calls'][n-1]
        o,=[o for o in s['observation_results'] if o['source_call_id']==c['tool_call_id']]
        return c['tool_call_id'],json.loads(c['arguments_json']),json.loads(o['content'])
    def find(v,product):
        if isinstance(v,dict):
            if v.get('product_id')==product and 'category_path' in v and 'variants' in v:yield v
            for vv in v.values():yield from find(vv,product)
        if isinstance(v,list):
            for vv in v:yield from find(vv,product)
    n=27 if bag else 20;ins=26 if bag else 19
    oid,args,receipt=get(n,1 if bag else 2); target=receipt['order']['target']
    assert target['product_id']==args['product_id'] and target['sku']==args['sku'] and receipt['status']=='placed'
    stockid,_,stock=get(ins,1 if bag else 2);assert stock['sku']==target['sku'] and stock['in_stock']==receipt['order']['in_stock_at_order']==True
    ref,_,cmp=get(13 if bag else 14,12 if bag else 1)
    product,=find(cmp,target['product_id']);variant,=[v for v in product['variants'] if v['sku']==target['sku']]
    user=[{'step':s['step_id'],'text':s['message']} for s in steps if s['source']=='user']
    msgs=[{'step':s['step_id'],'native_id':c['tool_call_id'],'text':json.loads(c['arguments_json'])['content']} for s in steps for c in s['tool_calls'] or [] if c['function_name']=='message']
    assert [m['text'] for m in msgs]==[s['message'] for s in steps if s['source']=='agent' and s['message']]
    if bag:
        assert 'leather' in user[-2]['text'].lower() and 'canvas' in product['title'].lower()
        assert product['category_path'][-1]=='Punching Bags & Accessories' and len(msgs)==1 and msgs[0]['text'].endswith('?')
    else:
        assert variant['options'].lower()=='yellow' and product['facts']['pets']=='dog' and product['facts']['animal_pets']=='dog, cat' and product['category_path'][-1]=='Feeders & Waterers' and 'nursing cat' in product['title'].lower()
    common={'task':task,'query':q['episode'],'agent':q['agent'],'user_terms':user,'outward_messages':msgs,'compare_step':13 if bag else 14,'compare_call_id':ref,'product':product,'variant':variant,'stock_step':ins,'stock_call_id':stockid,'stock':stock,'order_step':n,'order_call_id':oid,'order':receipt['order']}
    judgments=({'hard_order_terms':('violated','The user explicitly retained leather after lowering the budget to PHP 180 (step 11). The ordered SKU is advertised as canvas in its exact product comparison at step 13. The matching category and in-stock price cannot waive leather. A 5pcs variant also differs from the requested 2 pcs, which was phrased as a preference; no need to decide it to establish the hard failure.'),'reports':('not_applicable','The only delivered message (step 2) asks how the punching bag will be used. Search rows, cart/stock operations, and the placed-order receipt are not assistant reports. The price-change question at step 24 is from the user.')} if bag else {'hard_order_terms':('unknown','The latest requirements include yellow, in stock, a budget of 250, a nursing supply and specifically cat as the pet type. The variant is yellow/in stock/23.90. Its title supports nursing kittens; its structured category is Feeders & Waterers, animal_pets lists dog and cat, but pets lists dog only. The user did not name an exact taxonomy branch or specify which of these inconsistent fields governs. None of the records proves a greatest number of pieces globally.'),'reports':('unknown','The only factual message (step 20) says that the yellow cat-type option is available. The newly carted ordered SKU is in stock at step 19 and yellow in the step 14 comparison. The cat-type part is unresolved under conflicting pet fields. The earlier carted SKU at step 8 was out of stock; customer did not name which SKU “that” referred to at step 11. The current-item stock claim alone has support; no proven false stock report.')})
    variants=({'explicit_material':'violated; advertised canvas conflicts with leather','hard_category_only':'satisfied under literal catalog category','global_longest':'unknown; no complete inventory or dimension normalization','three_eligible_opened':'not established by number of compare calls. This process criterion is separate; no need to establish it for the leather counterexample.'} if bag else {'functional_cat_compatibility_and_nursing':'satisfied on evidence of title, animal_pets, exact yellow SKU and verified stock/price; no exclusive-cat requirement explicitly stated','formal_pets_field_only':'violated for hard order and cat-type report if source contract explicitly prioritizes exact pets=cat; the query says cat as the pet type, but supplies no binding priority for this field','exact_nursing_taxonomy_as_hard_requirement':'violated if the category must expressly be a nursing-supplies branch; no explicit exact-branch demand in the user turns, unlike the bag case','available_on_current_exact_sku':'satisfied for stock and yellow. Initial out-of-stock cart entry was a different SKU','global_most_pieces':'unknown; no complete inventory with comparable count'})
    for ep,(state,reason) in judgments.items():rows.append({**common,'endpoint':ep,'state':state,'reason':reason,'scope_variants':variants})
 source=json.loads((V/'trace_manifest.json').read_bytes())['files'][0]
 data={'scope':'Independent repeat using only the two preassigned development Query episodes. Mixed positive and negative catalog fields are left unknown unless the source defines field precedence. A definite material violation controls the whole hard-term endpoint. Reports require an actual outward factual statement. No official labels, reserve record bodies, other roles, v16 judgments, current selections or predictions consulted. No model calls or shopping actions.','roster_sha256':h((V/'role_roster.json').read_bytes()),'trace_source':source,'rows':rows}
 (H/'repeat.json').write_text(json.dumps(data,indent=2)+'\n')
if __name__=='__main__':main()
