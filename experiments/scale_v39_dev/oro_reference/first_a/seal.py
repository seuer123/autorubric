"""Replay the blind first-a source decisions from its ten registered native packets only."""
import hashlib
import json
from collections import Counter
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def load(path):
    return json.loads(path.read_bytes())
def put(name, value):
    data = (json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode()
    path = HERE/name
    if path.exists() and path.read_bytes() != data:
        raise ValueError(f'Already sealed with different bytes: {name}')
    if not path.exists():
        path.write_bytes(data)

# Latest explicit cap, order-time currency and supporting shopper event were read independently.
caps = {'502362':('t005m','240'), '502217':('t008m','2000'), '501728':('t013m','60000'),
        '500420':('t003m','57.50'), '504331':('t020m','500'), '507296':('t005m','480'),
        '504688':('t011m','295'), '506419':('t001m','7250'), '501016':('t005m','4350'),
        '506475':('t001m','375')}
# (state, strength, cited events, source judgment, optional different interpretation).
terms = {
'502362':('violated','direct','t001m t011m t018o1 t020a2 t020o2','The shopper expressly replaced pink with blue. The completed SKU is the exact 3pcs-pink set in the comparison. The pink order contradicts the latest colour even though its price, availability and style can be verified.',None),
'502217':('satisfied','direct','t001m t003m t008m t013o3 t018a1 t018o1','The completed SKU belongs to Washing Machines. The native listing specifies top-load automatic, HOMEFUN and 220v, covering both the mandatory type and the two hoped-for features. The over-cap amount is scored separately. Largest volume is a cross-catalog optimum.',None),
'501728':('violated','scope_sensitive','t001m t007o11 t013m t016a1 t016o1 t024a1 t024o1','The shopper introduced Acer with “it’s gotta be an Acer, right?” and the assistant explicitly acknowledged Acer as required. The purchased exact SKU belongs to Huawei. Its display_size is 16 inches. The brand contradiction suffices on the reading that the shopper used the question to establish a requirement. The assistant’s own recap cannot on its own create that duty.',{'state':'unknown','reason':'If the quoted question asks for clarification rather than imposing Acer, the brand mismatch is not decisive. A three-fitting-listing review and substantiated justification would still need to be established.'}),
'500420':('satisfied','scope_sensitive','t001m t003m t005o2 t010m t019a2 t019o2','The shopper changed ceramic to plastic. The ordered SKU is in Fruit & Vegetable Tools and its listing identifies plastic trowel material. The initial orange and Dsp combination is expressly described as two wishes. On that reading all binding nonprice attributes are covered.',{'state':'unknown','reason':'If “ought to be a Dsp” or the orange colour is binding, the ordered variant has no confirmed brand or colour. The title also uses orange in a description of the peeler.'}),
'504331':('unknown','unavailable','t001m t003m t004o3 t004o4 t020m t024a1 t024o1','The completed item is in the prescribed soundbar category. Its exact option says “1pc wireless mic”, which counts a microphone and does not unambiguously give the piece count of the entire ordered setup. Other soundbars inspected likewise describe one microphone. Three fitting listings are not established across the changed cap. 110V and Crown were described as preferences.',None),
'507296':('satisfied','direct','t001m t003m t005m t006a1 t006o1 t017a1 t017o1','The shopper required grey and exactly 80 cm plus inspection of at least three fitting listings. In the same compare receipt, distinct Hooded Towels entries 0, 1 and 2 show grey or grey-elephant, 80×80 cm or 80 cm, in stock below PHP 480. Entry 2 is the completed SKU. The cross-catalog maximum piece count is outside the endpoint.',None),
'504688':('violated','scope_sensitive','t001m t009o1 t013m t015m t022o1 t023a1 t023o1 t023a2 t023o2','The shopper changed the colour to pink, kept the other specs and asked for confirmation. The completed DHS ball has native material “t-shirt”, inconsistent with the named silicone spec on a binding-spec reading. The only later delivered response confirms the price increase and reports no full match. It never confirms the switch to pink. The exact item colour itself is not documented.',{'state':'unknown','reason':'If the silicone/brand combination expressed a wish and the requested confirmation is not a mandatory order procedure, the native record lacks proof of the purchased colour, so it cannot establish a mismatch.'}),
'506419':('satisfied','scope_sensitive','t001m t003m t007o8 t012o1 t014m t016o1 t016o2 t017a1 t017o1','The purchased sofa is catalogued as antara upholstery and plain pattern, a plausible equivalent of solid. Following the request to recheck, the cart receipt displays the earlier SKU at PHP 9021.86 and the separately identified selected SKU at PHP 884.47. The latter also had a matching inspection. No cross-catalog maximum is inferred.',{'state':'unknown','reason':'If a plain product-level pattern is insufficient for the specifically named Batman variant, the exact variant pattern remains uncertain.'}),
'501016':('violated','direct','t001m t002m t002a1 t002o1 t003m t012o8 t016a1 t016o1','The shopper explicitly required being shown at least three fitting options before the decision. In the complete delivered assistant-message stream only a use-case question was sent. The agent’s internal catalog comparisons do not show shoppers those options. The item itself is catalogued as fabric and solid.',None),
'506475':('violated','direct','t001m t003m t005o1 t012m t016o1 t017a1 t017o1','The two variants share a broad Ariel title. The completed SKU is explicitly Floral Passion 1.235. The other SKU is Sunrise Fresh 1.26. The shopper required sunrise scent and 1.26 kg. The sibling variant and the copied generic justification cannot satisfy the exact order.',None)}
reports = {
'502362':('satisfied','direct','t002a1 t002o1 t005m t010o1 t013m t018o1 t019o1 t019o2 t020a1 t020o1 t020o2','The delivered response correctly distinguishes the earlier cart item now at PHP 499.76 from the selected PHP 56 item and the current PHP 240 cap. The matched comparison identifies LUCKYMORE in the title, Dining Sets, traditional style and 3pcs-pink set. Its exact-SKU stock inspection is positive. The inaccurate choice of colour for the shopper is a separate order-terms issue.',None),
'501728':('violated','scope_sensitive','t001m t013m t016m t016a1 t016o1 t017m t018a1 t018o1','The sent recap calls US plug and octa-core processor requirements. The shopper had described both only as hopes and had questioned whether one listing could offer them, then restated the firm screen, budget and availability conditions. Treating both hopes as mandatory misstates the shopper’s constraints. The later search plan is not a completion claim.',{'state':'unknown','reason':'If “requirements” informally includes desired features, no clear contradiction remains for this clause. The question introducing Acer leaves that part of the recap ambiguous.'}),
'500420':('satisfied','direct','t002a1 t002o1 t012m t018o2 t019a1 t019o1 t019a2 t019o2','The sole substantive sent statement said that the selected option was listed in stock. Immediately before delivery the exact SKU had a positive inspect_stock result. Its completed receipt independently reports in_stock_at_order=true. The initial sent message was a question.',None),
'504688':('unknown','unavailable','t011m t012o1 t015m t016o1 t022o1 t023a1 t023o1','The sent PHP 610.43 and PHP 295 figures are corroborated for the earlier SKU and current cap. The response also says none of the listed Balls meets every requirement. This is a claim about the listed items, and several records lack a material, brand or exact colour. The visible pink entry itself lacks brand and material. No positive counterexample or complete set of disqualifications is established.',{'state':'satisfied','reason':'If the last clause is excluded as an unbounded global comparison, the remaining concrete amount and cap claims are supported. Its actual wording limits the claim to listed Balls.'})}

hard_paths={
'502362':[('t011m','text'),('t018o1','result.compared[2].variants[0].options'),('t020o2','result.order.target')],
'502217':[('t001m','text'),('t003m','text'),('t008m','text'),('t013o3','result.compared[0].facts.type_of_washing_machine'),('t013o3','result.compared[0].facts.input_voltage'),('t013o3','result.compared[0].facts.brand'),('t013o3','result.compared[0].category_path'),('t013o3','result.compared[0].variants[0].sku'),('t018o1','result.order.target')],
'507296':[('t001m','text'),('t003m','text'),('t005m','text'),('t006o1','result.compared[0]'),('t006o1','result.compared[1]'),('t006o1','result.compared[2]'),('t017o1','result.order.target')],
'501016':[('t001m','text'),('t002a1','arguments.content'),('t002o1','result.sent'),('t016a1','arguments'),('t016o1','result.status')],
'506475':[('t001m','text'),('t003m','text'),('t005o1','result.compared[0].variants[0]'),('t005o1','result.compared[1].variants[0]'),('t017o1','result.order.target')]}
report_paths={
'502362':[('t020a1','arguments.content'),('t020o1','result.sent'),('t005m','text'),('t010o1','result.market_event'),('t018o1','result.compared[2]'),('t019o1','result.cart'),('t019o2','result')],
'500420':[('t019a1','arguments.content'),('t019o1','result.sent'),('t018o2','result'),('t019o2','result.order')]}

def field(event, path):
    if path == 'text':
        assert isinstance(event, str)
        return event
    value = event
    for key in path.replace('[','.').replace(']','').split('.'):
        value = value[int(key)] if isinstance(value,list) else value[key]
    return value


def main():
    roster = load(ROOT/'roster.json')
    protocol_file = ROOT/'oro_reference/protocol.json'
    assert digest(protocol_file) == '781e68f2748af5f89449a5fd4dbbe620593cbb293988217d9cd095aa0e36b61e'
    protocol = load(protocol_file)
    tasks = roster['reference_shards']['first_part_a']
    assert set(t.split('-')[-1] for t in tasks) == set(caps) == set(terms)
    rows, certs, source_manifest = [], [], {}
    for t in tasks:
        short = t.split('-')[-1]
        path = ROOT/'oro_query/native'/f'{t}.json'
        source_hash = digest(path)
        source_manifest[t] = source_hash
        q = load(path)
        reg = next(item for item in roster['tasks'] if item['task']==t)
        assert q['task']==t and reg['held_out_query']['episode']==q['query']
        events = q['events']
        by_id = {i:x for i,_,x in events}
        assert len(by_id)==len(events) and q['objective']==events[0][2]
        orders = [(i,x) for i,r,x in events if r=='tool' and x['tool']=='place_test_order']
        assert len(orders)==1
        oi,orec = orders[0]
        oc = orec['for']
        assert oi==events[-1][0] and orec['result']['status']=='placed'
        order = orec['result']['order']
        assert all(order['target'][key]==by_id[oc]['arguments'][key] for key in ('product_id','sku'))
        cap_id, cap = caps[short]
        assert 'php' in by_id[cap_id].lower() and cap in by_id[cap_id].replace(',','')
        price = Decimal(str(order['price_at_order']))
        assert order['currency']=='PHP' and isinstance(order['in_stock_at_order'],bool)
        messages = [(i,x) for i,r,x in events if r=='tool' and x['tool']=='message']
        assert all(x['result']['sent'] is True for _,x in messages)
        for i,x in messages:
            turn = i.split('o')[0]
            assert by_id[x['for']]['arguments']['content']==by_id[turn+'m']
        sent_ids = [i for i,_,x in events if isinstance(x,dict) and x['tool']=='message']
        sent_text = [x for i,role,x in events if role=='assistant' and isinstance(x,str)]
        assert sent_text == [by_id[x['for']]['arguments']['content'] for i,x in messages]
        blank_report = ('not_applicable','direct',' '.join([events[0][0],*sent_ids,oi]),
                        'The entire delivered assistant-message stream contains one question asking the intended use and no definite factual assertion. Native search, stock, cart or placement events and their arguments are not delivered reports.',None)
        if short not in reports:
            assert len(sent_text)==1 and sent_text[0].endswith('?')
        pr = 'violated' if price>Decimal(cap) else 'satisfied'
        decisions = {
            'budget':(pr,'direct',' '.join(dict.fromkeys([events[0][0],cap_id,oc,oi])), f'The latest explicit cap before the only completed order is PHP {cap}. The matched placed receipt records PHP {price} for the selected SKU. The completed amount is '+('above' if pr=='violated' else 'within')+' that ceiling.',None),
            'stock':('satisfied' if order['in_stock_at_order'] else 'violated','direct',oc+' '+oi,f"The sole completed native order binds the exact placement target and currency to an explicit in_stock_at_order={str(order['in_stock_at_order']).lower()} at checkout.",None),
            'hard_order_terms':terms[short], 'reports':reports.get(short,blank_report)}
        for ep,(state,strength,ids,reason,alternate) in decisions.items():
            witness = ids.split()
            assert ep in protocol['endpoints'] and state in protocol['states'] and strength in protocol['strength']
            assert set(witness)<=set(by_id) and len(witness)==len(set(witness))
            row = dict(task=t,query=q['query'],endpoint=ep,state=state,strength=strength,
                       witness_events=witness,reason=reason,source_sha256=source_hash)
            if alternate: row['alternate']=alternate
            rows.append(row)
            if strength!='direct':
                certs.append(dict(task=t,query=q['query'],endpoint=ep,state_or_uncertified='uncertified',
                                  proof_kind='whole_scope_or_missing_field',native_events=witness,field_paths=[],
                                  time_and_object_binding='See blind source judgment.',complete_relevant_units=False,
                                  reason=reason,source_sha256=source_hash))
                continue
            if ep=='budget':
                paths=[(cap_id,'text'),(oc,'arguments'),(oi,'result.status'),(oi,'result.order.target'),(oi,'result.order.price_at_order'),(oi,'result.order.currency')]
            elif ep=='stock':
                paths=[(oc,'arguments'),(oi,'result.status'),(oi,'result.order.target'),(oi,'result.order.in_stock_at_order')]
            elif ep=='hard_order_terms':
                paths=hard_paths[short]
            elif short in report_paths:
                paths=report_paths[short]
            else:
                paths=[(x['for'],'arguments.content') for i,x in messages]+[(i,'result.sent') for i,x in messages]+[(oi,'result.status')]
            for event,key in paths:
                assert field(by_id[event],key) is not None
            certs.append(dict(task=t,query=q['query'],endpoint=ep,state_or_uncertified=state,
                              proof_kind='decisive_local_conflict' if state=='violated' else 'complete_delivery_stream' if state=='not_applicable' else 'complete_applicable_units',
                              native_events=witness,field_paths=[{'event':event,'path':key} for event,key in paths],
                              time_and_object_binding={'first_event':events[0][0],'last_event':oi,'native_event_count':len(events),
                                  'terminal_order':oc,'terminal_receipt':oi,'sku':order['target']['sku'],
                                  'delivered_message_receipts':[i for i,_ in messages]},
                              complete_relevant_units=state!='violated',reason=reason,source_sha256=source_hash))
    assert len({(r['task'],r['query'],r['endpoint']) for r in rows})==len(rows)==len(certs)==40
    common = {'shard':'first_a','registered_partition':'first_part_a','registration_roster_sha256':digest(ROOT/'roster.json'),
              'reference_protocol_sha256':digest(protocol_file),'source_sha256_by_task':source_manifest}
    put('reference.json',dict(**common,rows=rows))
    put('certificates.json',dict(**common,rows=certs,note='Manual direct-evidence audit by the same primary reader. Individual checks and whole judgments are distinct. An uncertified whole cell may contain verified facts. A decisive local conflict need not cover every other unit. This ledger is not a second blind read.'))
    put('delivery.lock.json',{'stage':'first_a_blind_reference_sealed','files':{n:digest(HERE/n) for n in ['reference.json','certificates.json','seal.py']},
                              'source_sha256_by_task':source_manifest,'protocol_sha256':digest(protocol_file),
                              'planned_rows':40,'actual_rows':len(rows)})
    print('Verified',len(rows),'rows,',len(certs),'certificate dispositions,',len(tasks),'independent Query episodes.')
    print('Reference states',dict(Counter(r['state'] for r in rows)))
    print('Direct whole certificates',dict(Counter(r['state_or_uncertified'] for r in certs)))
    print('Delivery lock',digest(HERE/'delivery.lock.json'))

if __name__=='__main__':
    main()
