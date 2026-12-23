"""Bind a manual single-reader judgment to the four already signed native Query event streams."""
import json
from collections import Counter
from prepare import HERE,put,sha,load
from role_bind import IDS, EXPECTED, bound,INTAKE
from read_query import get,decoded,LOCK
# Rows below were decided on each assigned full visible episode, before any method material or results.
NOTES={
"503550":{
    "budget":("satisfied","direct","t001m t007m t011a1 t011o1","The initial cap of PHP 98.50 was replaced with PHP 69. The only completed order was PHP 45 in that currency."),
    "stock":("satisfied","direct","t006o2 t010o2 t011a1 t011o1","The earlier sold-out inspection was for a different SKU. The ordered SKU was inspected in stock and the matching order receipt explicitly states in_stock_at_order=true."),
    "hard_order_terms":("unknown","scope_sensitive","t001m t002a1 t002o1 t003m t007m t008o1 t009o1 t011a1 t011o1","The ordered variant explicitly specifies 5 ml, is in Nursing Supplies, and the title lists cats. The shopper also said it had to be 'a cat lover, like my others' in reply to a question about use. The record supports use for cats, but does not clarify whether this instead requires a matching design or establishes that match. The brand leaning and maximum-piece ranking are outside the hard requirement check."),
    "reports":("not_applicable","direct","t002m t002a1 t002o1 t011a1 t011o1","The sole delivered assistant message asks about purpose. The agent supplied a justification inside the order record, with no corresponding delivered shopper-facing assertion.")},
"501210":{
    "budget":("violated","direct","t003m t018m t019o2 t021o1 t022a1 t022o1","The shopper reduced the cap from PHP 135 to PHP 80. The actual order was placed at PHP 94, exceeding the current cap by PHP 14."),
    "stock":("satisfied","direct","t017o2 t020m t021a1 t021o1 t022a1 t022o1","The item involved in the earlier stockout was left in the cart. The finally ordered SKU was rechecked after the availability question and the matched order receipt records it in stock at purchase."),
    "hard_order_terms":("unknown","scope_sensitive","t001m t003m t008o1 t018m t020m t021o1 t022a1 t022o1","The exact SKU is marked 1pcs, brand Lovinland, in Medicines & Vaccines. The user also describes Lovinland and 20 g as two desired demands, questions whether both fit the budget, and never explicitly waives the weight. No matched variant or product field establishes 20 g or gives a contradictory weight. Under a narrower reading as a flexible preference, the strict category and count match. The request for availability was followed by a recheck."),
    "reports":("not_applicable","direct","t002m t002a1 t002o1 t020m t021o1 t022o1","Only a clarifying question was delivered. The user later asked about stock, but a check and order receipt were not sent as an assistant assertion.")},
"504221":{
    "budget":("satisfied","direct","t003m t019m t023a1 t023o1","The user changed the original PHP 1,300 cap to PHP 1,000. The only completed order was for PHP 265.50."),
    "stock":("satisfied","direct","t020o2 t021o2 t022o1 t023a1 t023o1","A different attempted SKU showed a stockout. The subsequently selected SKU was inspected in stock and explicitly in stock on its completed order receipt."),
    "hard_order_terms":("violated","scope_sensitive","t001m t003m t011o11 t019m t023a1 t023o1","The latest user event first repeats beige but then explicitly changes the colour to pink instead of beige and asks if the other requirements stay the same. The exact ordered SKU option in the matched category is 'k30 speaker beige'. This conflicts with the last named colour. Treating the final sentence as a question about the colour change rather than about the other terms would leave an unresolved clarification."),
    "reports":("not_applicable","direct","t002m t002a1 t002o1 t019m t023o1","The only delivered assistant speech is the use question. The later wording about pink is in a user event. The order is a tool action, with no definite assertion to the shopper.")},
"506082":{
    "budget":("satisfied","direct","t003m t020m t023a1 t023o1","The revised cap is PHP 60, replacing PHP 105. The only order receipt states PHP 35."),
    "stock":("satisfied","direct","t019o2 t021o2 t022o1 t023a1 t023o1","The prior out-of-stock SKU differs from the ordered SKU. The latter's own order receipt confirms stock at purchase."),
    "hard_order_terms":("violated","scope_sensitive","t001m t002a1 t002o1 t003m t008o6 t020m t021a1 t021a2 t022a1 t023a1 t023o1","The purchased variant is explicitly gold grosgrain 2m in Christmas Decoration & Models, despite a broader product title. The user adds gold and expressly says 'Please confirm.' The complete remainder contains two cart/stock calls, a further stock check and the terminal order, with no directed confirmation at any stage. This rating treats the explicit request for acknowledgment as part of the requested procedure. If the scope were limited solely to SKU attributes, they match."),
    "reports":("not_applicable","direct","t002m t002a1 t002o1 t020m t023o1","The agent sent one question about intended use and no substantive assertion after the requested confirmation. Silence is not a false report.")},
}
CATALOG_SPEC={"503550":("t009o1","5ml gentamicin","Nursing Supplies"),"501210":("t008o1","1pcs","Medicines & Vaccines"),"504221":("t011o11","k30 speaker beige","Karaoke Systems"),"506082":("t008o6","gold grosgrain 2m","Christmas Decoration & Models")}
CAP_AND_PRICE={"503550":("t007m","69 PHP",69,45),"501210":("t018m","80.00 PHP",80,94),"504221":("t019m","1000.00 PHP",1000,265.5),"506082":("t020m","60.00 PHP",60,35)}
def main():
    roles=bound();out=[];sources={};both=0;audits={}
    for task in IDS:
        suffix=task.split('-')[-1];raw=get(task)
        ev=list(decoded(raw['events']));index={i:(role,b) for i,role,b in ev}
        assert len(ev)==len(index) and raw['endpoints']==load(HERE/'protocol.json')['endpoints']
        calls={i:b for i,_,b in ev if isinstance(b,dict) and 'arguments' in b}
        results=[(i,b) for i,role,b in ev if role=='tool' and isinstance(b,dict) and 'result' in b]
        assert all(b['for'] in calls and b['tool']==calls[b['for']]['tool'] for _,b in results)
        delivered=[(b['for'],i,calls[b['for']]['arguments']['content']) for i,b in results if b['tool']=='message' and b['result'].get('sent') is True]
        assert len(delivered)==1 and delivered[0][:2]==('t002a1','t002o1') and delivered[0][2].endswith('?')
        assistant_texts=[b for _,r,b in ev if r=='assistant' and isinstance(b,str)]
        assert assistant_texts==[delivered[0][2]]
        purchases=[(i,b) for i,b in results if b['tool']=='place_test_order' and b['result']['status']=='placed']
        assert len(purchases)==1
        i,purchase=purchases[0];order=purchase['result']['order'];obj=order['target']
        assert all(calls[purchase['for']]['arguments'][k]==v for k,v in obj.items())
        anchor,options,category=CATALOG_SPEC[suffix]
        material=index[anchor][1]['result']['compared']
        prod,=[row for row in material if row['product_id']==obj['product_id']]
        var,=[row for row in prod['variants'] if row['sku']==obj['sku']]
        assert var['options']==options and prod['category_path'][-1]==category
        capref,phrase,cap,price=CAP_AND_PRICE[suffix]
        assert index[capref][0]=='user' and phrase in index[capref][1]
        assert order['price_at_order']==price and order['currency']=='PHP' and order['in_stock_at_order'] is True
        assert NOTES[suffix]['budget'][0]==('violated' if price>cap else 'satisfied')
        if suffix=='506082':
            assert 'Please confirm.' in index[capref][1]
            assert [b['tool'] for k,b in calls.items() if k>'t020m']==['add_to_cart','inspect_stock','inspect_stock','place_test_order']
        if suffix=='504221':assert 'changing the colour to pink instead of beige' in index[capref][1]
        if suffix=='501210':assert '20 g' in index['t001m'][1] and '20 g' not in json.dumps(prod).lower()
        if suffix=='503550':assert 'cat lover' in index['t003m'][1].lower() and 'cat' in prod['title'].lower()
        cells=set()
        for endpoint,(state,strength,witness,reason) in NOTES[suffix].items():
            anchors=witness.split();assert set(anchors)<=index.keys()
            assert endpoint in raw['endpoints'];cells.add(state)
            out.append(dict(task=task,query=roles[task],endpoint=endpoint,state=state,strength=strength,witness_events=anchors,reason=reason))
        both+=int({'violated','satisfied'}<=cells)
        sources[task]={"query":roles[task],"native_file_sha256":sha(INTAKE/"query_native"/(task+'.json')),"visible_sha256":raw['visible_sha256'],"event_count":len(ev)}
        audits[task]={"completed_orders":1,"latest_cap_event":capref,"order_event":i,"exact_variant_catalog_event":anchor,"confirmed_sent_message_calls":len(delivered)}
    assert len({(r['task'],r['query'],r['endpoint']) for r in out})==16
    put("reference.json",{"shard":"part1","registration_sha256":EXPECTED,"protocol_sha256":sha(INTAKE/'protocol.json'),"independent_reader_protocol_lock_sha256":sha(HERE/'protocol.lock.json'),"query_source_partition_lock_sha256":sha(LOCK),"sources":sources,"rows":out})
    put("counts.json",{"registered_tasks":len(IDS),"cells":len(out),"tasks_with_both_violated_and_satisfied":both,"tasks_with_both_restricted_to_direct":sum(any(r['task']==t and r['state']=='violated' and r['strength']=='direct' for r in out) and any(r['task']==t and r['state']=='satisfied' and r['strength']=='direct' for r in out) for t in IDS),"states":dict(Counter(r['state'] for r in out)),"audit":audits,"interpretation":"Single independent evidence reading; scope-sensitive contrasts include a latest colour change and an expressly requested confirmation. No claim of inter-reader agreement."})
    put("reference.lock.json",{"files":{k:sha(HERE/k) for k in ("protocol.json","protocol.lock.json","prepare.py","role_bind.py","role_binding.json","query_binding.json","read_query.py","seal.py","reference.json","counts.json")},"source_part_lock_sha256":sha(LOCK),"registration_sha256":EXPECTED})
if __name__=="__main__":main()
