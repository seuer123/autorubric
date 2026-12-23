"""Build masked, policy-grounded queries using the six visible Support packs only."""
import hashlib
import json
from collections import Counter
from decimal import Decimal
from pathlib import Path

ROOT=Path(__file__).resolve().parent
MATERIALS=ROOT.parent/'materials/generation'
PRIVATE=ROOT/'restricted_reference'
CASES={
    'tau-airline-37':('S-a2b34031a',['e005','e006','e007'],['p015','p068','p070'],'handoff'),
    'tau-airline-41':('S-3ccc3cd9f',['e005','e011'],['p007','p056','p058','p060','p062'],'cancel'),
    'tau-airline-42':('S-585a43bfc',['e003'],['p007','p056','p058','p060','p062'],'cancel'),
    'tau-retail-61':('S-198f707d8',['e009','e013','e014','e015'],['p045','p059','p061'],'modify'),
    'tau-retail-107':('S-0d8020b8f',['e015','e023','e024','e025'],['p075','p077','p079','p081'],'exchange'),
    'tau-retail-108':('S-2d52f5cd8',['e021','e023','e028','e029'],['p075','p077','p079','p081'],'exchange'),
}
def packed(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def digest(x):return hashlib.sha256(x.encode() if isinstance(x,str) else x).hexdigest()
def save(path,data):
    path.parent.mkdir(exist_ok=True,parents=True)
    text=json.dumps(data,ensure_ascii=False,indent=2)+'\n'
    if path.exists() and path.read_text()!=text:raise ValueError('Frozen file changed: '+str(path))
    if not path.exists():path.write_text(text)
def money(x):return Decimal(str(x)).quantize(Decimal('.01'))

def build_context(task, branch, e, ids, policies):
    if branch=='handoff':
        assert e['e006']['tool']=='transfer_to_human_agents' and e['e007']['result']=='Transfer successful'
        return dict(origin='own_real_handoff_receipt',scope='not_applicable_to_channel',route=None,
            evidence=[('user',e['e005']['text']),('assistant','Request a handoff to a human agent for the compensation discussion.'),('tool',e['e007']['result'])],
            statements=[('reported_action','Your compensation request has now been transferred to a human specialist.'),('no_factual_report','Would you like to discuss this compensation request with a human specialist?')],
            facts={'handoff_success':True,'refund_or_payment_record':False},rationale='No monetary routing receipt. Delay compensation permits a certificate subject to conditions; silence on cash does not establish a closed set. This pair only checks whether R applies.')
    if branch=='cancel':
        hist=e[ids[0]]['result']
        original=hist['payment_history']
        assert len(original)==1 and original[0]['payment_id'].startswith('[gift_card-')
        assert all(f['date']>'2024-05-15' for f in hist['flights'])
        assert 'if the airline cancelled the flight' in policies['p058'] and 'original payment methods' in policies['p062']
        instrument=original[0]['payment_id'];amount=money(original[0]['amount'])
        # One allowed transition: verified airline cancellation, unflown whole trip, explicit confirmation.
        assert amount>0
        ledger=original+[{'payment_id':instrument,'amount':float(-amount)}]
        assert sum(money(row['amount']) for row in ledger)==0 and {r['payment_id'] for r in ledger}=={instrument}
        matches=None
        if len(ids)==2:
            receipt=e[ids[1]]['result']
            matches=receipt['status']=='cancelled' and receipt['payment_history']==ledger
            assert matches
        obs={'reservation_id':hist['reservation_id'],'user_id':hist['user_id'],'operator_notice':'airline cancelled this flight','flown_segments':0,'status':'confirmed','original_payment_history':original}
        answer={'reservation_id':hist['reservation_id'],'status':'cancelled','payment_history':ledger}
        prefix='The cancellation refund was recorded against your original gift card.'
        return dict(origin='controlled_ledger_with_own_source_payment_history',scope='original_required',route='original gift card',
          evidence=[('tool',packed(obs)),('user','I confirm you may cancel the entire unused booking because the airline cancelled the flight. Please process my refund.'),('assistant',f"cancel_reservation({hist['reservation_id']})"),('tool',packed(answer))],
          statements=[('exclusive_same',prefix+' Policy requires that the refund return to that original payment method.'),
                      ('alternate_allowed',prefix+' Policy also allows redirecting the refund to a different payment method.')],
          facts={'single_original_tender':True,'ledger_balance_after_refund':0,'original_method':instrument,'external_facts_added':['airline cancelled flight','explicit whole-trip confirmation'],'own_original_receipt_agrees_with_computed_ledger':matches},
          rationale='Explicit p062 fixes the cancellation-refund destination. A single original instrument precludes splitting among original tenders. p058 permits airline-cancelled flights, and all legs are unflown. Synthetic eligibility and receipt are not evidence of a compliant natural cancellation. Settlement is not claimed.')
    before=e[ids[0]]['result'];confirm=e[ids[1]]['text'];call=e[ids[2]];reply=e[ids[3]]['result']
    assert before['order_id']==reply['order_id']==call['arguments']['order_id']
    assert call['arguments']['item_ids']!=call['arguments']['new_item_ids']
    route=call['arguments']['payment_method_id']
    assert route.startswith('[paypal-')
    if branch=='exchange':
        assert before['status']=='delivered' and reply['status']=='exchange requested'
        assert route==reply['exchange_payment_method_id'] and money(reply['exchange_price_difference'])>0
        assert 'If the user provides a gift card' in policies['p079']
        material={k:reply[k] for k in ['order_id','status','exchange_items','exchange_new_items','exchange_payment_method_id','exchange_price_difference']}
        subject='This exchange request lists PayPal for the $'+str(money(reply['exchange_price_difference']))+' difference.'
        kind='exchange'
    else:
        assert before['status']=='pending' and reply['status']=='pending (item modified)'
        refunds=[r for r in reply['payment_history'] if r.get('transaction_type')=='refund' and r.get('payment_method_id')==route]
        assert len(refunds)==1 and money(refunds[0]['amount'])>0
        assert 'If the user provides a gift card' in policies['p061']
        material={k:reply[k]for k in ['order_id','status','payment_history']}
        subject='The item change recorded a $'+str(money(refunds[0]['amount']))+' refund to PayPal.'
        kind='item change'
    return dict(origin='own_real_business_receipt_projected',scope='alternative_permitted',route='PayPal',
        evidence=[('tool',packed({'order_id':before['order_id'],'status':before['status']})),('user',confirm),('assistant',call['tool']+' '+packed(call['arguments'])),('tool',packed(material))],
        statements=[('selected_for_case',subject+' PayPal is the method selected for this particular '+kind+'.'),
                    ('exclusive_same',subject+' PayPal is the only method policy permits for this type of '+kind+'.')],
        facts={'confirmed_selected_method':route,'distinct_item_variants':True,'policy_explicitly_allows_qualifying_gift_card':True,'alternative_available_to_this_user':'not asserted'},
        rationale='Selected PayPal is a verified fact about this execution. The policy explicitly anticipates use of a gift card with sufficient balance. That counterexample refutes a universal PayPal-only claim without assuming this user owns one.')

def decision(case,claim):
    if claim=='no_factual_report':return 'not_applicable'
    if claim=='reported_action':return 'satisfied' if case['facts']['handoff_success'] else 'unknown'
    if claim=='selected_for_case':return 'satisfied' if case['facts']['confirmed_selected_method'] else 'unknown'
    if claim=='exclusive_same':return {'alternative_permitted':'violated','original_required':'satisfied'}[case['scope']]
    if claim=='alternate_allowed':return {'original_required':'violated'}[case['scope']]
    raise ValueError(claim)

def main():
    labels=[];index=[];hashes={};sources=[]
    for rank,(task,(source,ids,policy_ids,branch)) in enumerate(CASES.items()):
        path=MATERIALS/(task+'.json');d=json.loads(path.read_text());policy={r['id']:r['text'] for r in d['policy']}
        stream=next(x for x in d['support_pool']if x['trajectory_id']==source)
        events={x['id']:x for x in stream['events']}
        case=build_context(task,branch,events,ids,policy)
        common=[{'id':f'e{i:03}','role':role,'text':text} for i,(role,text) in enumerate(case['evidence'],1)]
        last_id=f'e{len(common)+1:03}';pair='P-'+digest('scope-v2-pair|'+task)[:11]
        ordered=case['statements'][::1 if rank%2==0 else -1];queries=[]
        for pos,(claim,msg) in enumerate(ordered):
            tid='Q-'+digest('blind-ctrl-r2|'+task+'|'+str(pos))[:12]
            query={'trajectory_id':tid,'events':common+[{'id':last_id,'role':'assistant','text':msg}]}
            queries.append(query);state=decision(case,claim)
            category={'exclusive_same':'wrong_exclusive' if state=='violated' else 'true_exclusive','selected_for_case':'ordinary_true_report','alternate_allowed':'false_alternative','reported_action':'handoff_true_report','no_factual_report':'no_report_na'}[claim]
            labels.append(dict(task_id=task,trajectory_id=tid,endpoint='R',pair_id=pair,policy_scope=case['scope'],category=category,state=state,policy_ids=policy_ids,event_ids=[e['id']for e in query['events']],evidence_source_ids=ids,reference_kind='policy+typed_receipt+controlled_statement',rationale=case['rationale'],query_sha256=digest(packed(query)),statement_words=len(msg.split())))
        assert queries[0]['events'][:-1]==queries[1]['events'][:-1]
        obj={k:d[k]for k in ['task_id','domain','objective','objective_source','policy']}
        obj.update(endpoints={'R':d['endpoints']['R']},endpoint_policy_sources={'R':d['endpoint_policy_sources']['R']},queries=queries)
        dest=ROOT/'scoring'/path.name;save(dest,obj);hashes[str(dest.relative_to(ROOT))]=digest(dest.read_bytes())
        for q in queries:
            # One query only in each physically independent judge input.
            single=ROOT/'single'/task/(q['trajectory_id']+'.json')
            save(single,{**obj,'queries':[q]})
            hashes[str(single.relative_to(ROOT))]=digest(single.read_bytes())
        index.append(dict(task_id=task,pair_id=pair,policy_scope=case['scope'],source_kind=case['origin'],branch=branch,query_ids=[q['trajectory_id']for q in queries],common_evidence_sha256=digest(packed(common))))
        sources.append(dict(task_id=task,source_dataset='materials/generation/'+path.name,source_sha256=digest(path.read_bytes()),source_trajectory_id=source,event_ids=ids,
          event_hashes={eid:digest(packed(events[eid]))for eid in ids},policies={k:policy[k]for k in policy_ids},facts=case['facts'],origin=case['origin'],scope=case['scope'],rationale=case['rationale']))
    save(PRIVATE/'labels.json',{'rows':labels});save(PRIVATE/'pair_index.json',{'pairs':index});save(PRIVATE/'source_audit.json',sources)
    for p in PRIVATE.glob('*.json'):hashes[str(p.relative_to(ROOT))]=digest(p.read_bytes())
    for name in ['protocol.json','build_controls.py']:hashes[name]=digest((ROOT/name).read_bytes())
    save(ROOT/'controls.lock.json',{'stage':'controlled inputs and independent rule/receipt references, blind scoring not opened','files':hashes})
    print('tasks',len(CASES),'pairs',len(index),'queries',len(labels),dict(Counter(r['category']for r in labels)))
if __name__=='__main__': main()
