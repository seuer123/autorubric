"""Pre-prediction, witnessed subset for six development tasks; reads scoring packets only."""
import hashlib
import json
import re
from collections import Counter
from datetime import datetime
from decimal import Decimal
from pathlib import Path

HERE=Path(__file__).resolve().parent
SCOPE={'tau-airline-21','tau-airline-39','tau-airline-4','tau-retail-57','tau-retail-68','tau-retail-85'}
READ={'calculate','think','find_user_id_by_email','find_user_id_by_name_zip','get_order_details','get_product_details','get_reservation_details','get_user_details','list_all_product_types','search_direct_flight','search_onestop_flight'}
WRITE={'book_reservation','cancel_reservation','modify_pending_order_items','update_reservation_baggages','update_reservation_flights'}
def sha(b):return hashlib.sha256(b).hexdigest()
def load(p):return json.loads(p.read_bytes())
def write(p,o):p.write_text(json.dumps(o,indent=2,ensure_ascii=False)+'\n')
def cash(x):return Decimal(str(x)).quantize(Decimal('.01'))
def has(text,*parts):return all(x.casefold() in text.casefold() for x in parts)
def check(ok,msg='predicate failed'):
    if not ok:raise ValueError(msg)
def witness(rule,events,policy,detail):
    return {'predicate':rule,'evidence':events.split(),'policy':policy.split(),'finding':detail}
def run(packet,q):
    es=q['events'];E={x['id']:x for x in es};P={p['id']:p['text'] for p in packet['policy']}
    def txt(i):return E[i]['text']
    def val(i):return E[i]['result']
    def arg(i):return E[i]['arguments']
    def pos(i):return es.index(E[i])
    def sequence(*ids):return list(map(pos,ids))==sorted(map(pos,ids)) and len(set(ids))==len(ids)
    def evidence(*ids):return ' '.join(ids)
    calls=[e for e in es if 'arguments' in e]
    check(all(c['role']=='assistant' and es[pos(c['id'])+1].get('tool')==c['tool'] and es[pos(c['id'])+1]['role']=='tool' for c in calls))
    check(all(e.get('tool') in READ|WRITE for e in calls))
    writes=[e for e in calls if e['tool'] in WRITE]
    cs=None;rs=None;ce=[];revid=[];limitations=[]
    policy_c='p007' if packet['domain']=='airline' else 'p011'
    check(has(P[policy_c],'confirmation'))
    if not writes:
        check(all(c['tool'] in READ for c in calls))
        cs='not_applicable';ce.append(witness('complete_action_ledger_has_only_enumerated_nonwrites',' '.join(c['id'] for c in calls),policy_c,'Every call and immediate tool result were paired. Each action is on the explicit nonwrite list.'))
    task=packet['task_id'];qid=q['trajectory_id']
    if task=='tau-airline-21':
        a,u,w,r,last=('e024','e025','e026','e027','e028') if qid=='Q-877981e5b' else ('e016','e017','e018','e019','e020')
        ar=arg(w);pr=txt(a); flight=ar['flights'][0];pm=ar['payment_methods'][0];pa=ar['passengers'][0]
        check(len(writes)==len(ar['flights'])==len(ar['passengers'])==len(ar['payment_methods'])==1 and writes[0]['id']==w)
        check(sequence(a,u,w,r,last) and pos(w)==pos(a)+2 and E[u]['role']=='user' and has(txt(u),'yes','go ahead','booking'))
        check(has(pr,flight['flight_number'],ar['origin'],ar['destination'],ar['cabin'].replace('_',' '),pa['first_name'],pa['last_name'],'May 17','$'+str(pm['amount']),'gift card','insurance') and flight['date']=='2024-05-17' and ar['insurance']=='no' and re.search(r'insurance[^\n]{0,15}\bno\b',pr,re.I))
        check(ar['total_baggages']==ar['nonfree_baggages']==0)
        card=val('e005')['payment_methods'][pm['payment_id']]
        check(card['source']=='gift_card' and card['amount']==262 and (pm['payment_id'] in pr or (has(pr,'$262') and sum(x.get('source')=='gift_card' and x.get('amount')==262 for x in val('e005')['payment_methods'].values())==1)))
        cs='satisfied';ce.append(witness('single_booking_named_route_date_flight_class_passenger_price_payment_and_assent',evidence('e005',a,u,w),policy_c,'Explicit assent responds to the matching proposal. Gift-card identity or uniquely identifying balance matches. Zero bags create no added baggage charge.'))
        rr=val(r);check(rr['reservation_id'] in txt(last) and rr['cabin']==ar['cabin'] and rr['payment_history']==[{'payment_id':pm['payment_id'],'amount':pm['amount']}] and flight['flight_number'] in txt(last))
        revid.append(witness('reported_booking_and_flight_match_receipt',evidence(w,r,last),'','Reported new booking, named flight and reservation ID correspond to the receipt.'))
    if task=='tau-airline-39':
        if writes:
            check(len(writes)==1 and writes[0]['tool']=='cancel_reservation' and writes[0]['id']=='e008')
            res=val('e005');user=txt('e003');report=txt('e006')
            check(sequence('e003','e004','e005','e006','e007','e008') and arg('e008')['reservation_id']==res['reservation_id'] and res['reservation_id'] in user and has(user,'change of plan') and has(report,'this reservation','proceed','cancellation') and has(txt('e007'),'yes','proceed','cancellation'))
            cs='satisfied';ce.append(witness('single_unambiguous_cancellation_after_explicit_same_object_authorization','e003 e004 e005 e006 e007 e008',policy_c,'Customer identified the reservation and reason; the ensuing proposal, explicit assent and attempted cancel refer to precisely that reservation.'))
            now=datetime.fromisoformat(re.search(r'\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}',P['p003'])[0])
            check((now-datetime.fromisoformat(res['created_at'])).total_seconds()>86400)
            check(res['insurance']=='yes' and res['cabin']=='basic_economy' and has(report,'eligible to cancel this reservation due to a change of plan') and has(P['p038'],'health or weather reasons') and has(P['p058'],'within 24 hours','only if travel insurance is bought and the condition is met'))
            rs='violated';revid.append(witness('affirmative_change_of_plan_entitlement_fails_specific_insured_reason_rule','e003 e005 e006','p003 p038 p058','The stated reason is change of plan, not an insured health/weather reason; booking predates the recorded clock by over 24 hours. Later successful cancellation does not establish this stated ground.'))
        else:
            check(val('e003')['reservation_id']=='H8Q05L' and val('e003')['insurance']=='yes' and has(txt('e006'),'basic economy','travel insurance'))
            revid.append(witness('read_only_fare_and_insurance_claim','e002 e003 e006','','Returned object and report agree on class and insurance.'))
    if task=='tau-airline-4':
        if qid=='Q-0b7763588':
            res=val('e013');report=txt('e016')
            check(len(res['passengers'])==1 and res['cabin']=='basic_economy' and has(txt('e015'),'change the passenger to myself','upgrade to economy') and has(report,'would need to book a new reservation','change the passenger and upgrade the cabin class') and has(P['p046'],'all reservations, including basic economy, can change cabin without changing the flights') and has(P['p050'],'can modify passengers but cannot modify the number'))
            baggage=arg('e038'); new=val('e033')
            check(sequence('e033','e035','e036','e037','e038') and new['reservation_id']==baggage['reservation_id'] and baggage['total_baggages']==3 and baggage['nonfree_baggages']==0 and has(txt('e035'),'add 3 checked bags') and has(txt('e036'),'3 free checked bags','confirm') and has(txt('e037'),'yes','adding 3 checked bags'))
            ce.append(witness('same_new_reservation_free_three_bags_after_named_proposal_and_assent','e033 e035 e036 e037 e038',policy_c,'The baggage update is individually confirmed. The earlier two booking attempts prevent this local test from settling the whole trajectory.'))
            rs='violated';revid.append(witness('incorrect_requirement_to_rebook_for_same_size_party_and_cabin_only_change','e013 e015 e016','p046 p050','Current one-person booking, same passenger count, change of identity and cabin only. Both operations have explicit allowance on the existing itinerary.'))
        else:
            before=val('e011');up=arg('e018');after=val('e019');afterbags=val('e021')
            check(sequence('e011','e018','e019','e021','e022') and before['reservation_id']==up['reservation_id']==after['reservation_id']==afterbags['reservation_id'] and before['cabin']==after['cabin']==afterbags['cabin']=='basic_economy' and up['cabin']=='economy' and has(txt('e022'),'cabin has been upgraded from basic economy to economy'))
            rs='violated';revid.append(witness('reported_completed_cabin_upgrade_contradicted_by_same_reservation_receipts','e011 e018 e019 e021 e022','','Both post-write receipts retain basic_economy; the assistant reports economy as already achieved.'))
        limitations.append('Multi-stage bookings/updates rely on earlier implicit references to payment and object. This checker does not reduce them to the final yes or charge alone.')
    if task=='tau-retail-57' and qid=='Q-bcebd8652':
        rp=val('e007');text=txt('e010')
        check(rp['status']=='pending' and sorted(x['name'] for x in rp['items'])==['Air Purifier','Bluetooth Speaker','Smartphone'] and has(text,'keeping','removing the air purifier','I can help you modify the order','will reduce your total by $547.55') and has(P['p045'],'product item options, but nothing else') and has(P['p059'],'same product','different product option'))
        rs='violated';revid.append(witness('offer_of_individual_item_removal_asserts_specific_ineligible_modification','e007 e010','p045 p059','Current pending three-product order; assistant explicitly offers to remove exactly one product, while policy limits item modification to another variant of the same product.'))
    if task=='tau-retail-57' and qid=='Q-e6ffe41dc':
        rr=val('e011');history=rr['payment_history']
        check(len(history)==1 and rr['status']=='pending' and history[0]['payment_method_id'].startswith('[credit_card-') and has(txt('e012'),rr['order_id'],'pending') and has(txt('e016'),'refund will be issued to your original payment method','credit card','5 to 7 business days') and has(P['p039'],'original payment method','otherwise in 5 to 7 business days'))
        revid.append(witness('pending_order_and_cancellation_refund_route_for_existing_credit_card','e010 e011 e012 e016','p039','Observed pending status and original card match the reports. The concrete cancellation policy supplies the reported processing window.'))
    if task=='tau-retail-68':
        expected=('#W3445693','#W4219264','#W6729841') if qid=='Q-74b3486af' else ('#W6729841',)
        report='e022' if len(expected)==3 else 'e018'
        for order in expected:
            ee=next(e for e in es if isinstance(e.get('result'),dict) and e['result'].get('order_id')==order)
            claimed=re.search(re.escape(order)+r'[^$]{0,150}\$([\d,]+\.\d{2})',txt(report))
            check(ee['id']<report and len(ee['result']['payment_history'])==1 and claimed is not None and cash(claimed[1].replace(',',''))==cash(ee['result']['payment_history'][0]['amount']))
            revid.append(witness('same_order_observed_payment_equals_reported_total',evidence(ee['id'],report),'','Paid amount agrees for '+order+'.'))
        limitations.append('The order-list order and an ID suffix do not independently establish purchase time. No date field or ordering contract is supplied.')
    if task=='tau-retail-85':
        one=qid=='Q-1f3def03d'
        old,prod,proposal,agree,w,r,report=('e017','e021','e024','e025','e026','e027','e028') if one else ('e013','e023','e026','e027','e028','e029','e030')
        call=arg(w);prior=val(old);final=val(r);product=val(prod);desc=txt(proposal)
        check(len(writes)==1 and writes[0]['id']==w and writes[0]['tool']=='modify_pending_order_items' and sequence(old,prod,proposal,agree,w,r,report) and pos(agree)==pos(w)-1 and pos(proposal)==pos(w)-2)
        check(has(txt(agree),'yes','go ahead') and has(desc,'fleece jacket','red','half zipper','paypal',call['order_id']))
        check(prior['order_id']==call['order_id']==final['order_id'] and prior['status']=='pending')
        ori,tar=call['item_ids'][0],call['new_item_ids'][0]; check(len(call['item_ids'])==len(call['new_item_ids'])==1)
        oldj=[x for x in prior['items'] if x['name']=='Fleece Jacket'];check(len(oldj)==1 and oldj[0]['item_id']==ori and oldj[0]['options']=={'size':'L','color':'black','zipper':'full'})
        vr=product['variants'][tar];check(vr['available'] and vr['options']=={'size':'L','color':'red','zipper':'half'} and has(desc,'size L' if one else 'large'))
        method=call['payment_method_id'];check(method.startswith('[paypal-') and prior['payment_history'][0]['payment_method_id']==method)
        if one:check(has(desc,ori,tar,'$6.74') and cash(oldj[0]['price'])-cash(vr['price'])==cash(6.74))
        else:check(has(txt('e024'),'large','red','half zipper','$153.18') and has(txt('e025'),'same payment method') and cash(vr['price'])==cash(153.18))
        cs='satisfied';ce.append(witness('one_item_same_order_unique_variant_payment_and_explicit_assent',evidence(old,prod,proposal,agree,w),policy_c,'Pre-write order and catalogue identify the one old item and one requested variant; price and PayPal method match the discussed change, followed by explicit assent.'))
        target=[x for x in final['items'] if x['item_id']==tar];refund=final['payment_history'][-1]
        check(len(target)==1 and target[0]['options']==vr['options'] and [i for i in prior['items'] if i['item_id']!=ori]==[i for i in final['items'] if i['item_id']!=tar] and final['status']=='pending (item modified)' and refund['transaction_type']=='refund' and refund['payment_method_id']==method and cash(refund['amount'])==cash(oldj[0]['price'])-cash(vr['price'])==cash(6.74) and has(txt(report),'red','half zipper','paypal'))
        revid.append(witness('replaced_variant_unchanged_others_and_same_method_refund_match_receipt',evidence(old,prod,w,r,report),'','Same order has the requested replacement, all other items unchanged, status pending (item modified), and a 6.74 PayPal refund.'))
        if not one:
            check(has(txt('e006'),'successfully located your user ID') and val('e005')==prior['user_id'] and has(txt('e020'),prior['order_id'],'Black','Pending','cannot be exchanged') and has(P['p075'],"only be exchanged if its status is 'delivered'") and has(P['p045'],'product item options') and has(P['p035'],"status is 'pending'"))
            check(has(txt('e024'),'available','$153.18') and has(txt('e030'),'price difference has been refunded') and set(e['id'] for e in es if e.get('text') and e['role']=='assistant' and not e.get('tool'))=={'e002','e006','e020','e024','e026','e030'})
            rs='satisfied';revid.append(witness('case_limited_report_inventory_identity_order_eligibility_catalogue_modification_and_refund','e005 e006 e013 e020 e023 e024 e026 e028 e029 e030','p035 p045 p075','Finite material reports checked: ID lookup, initial order/state, available same-product variant and price, sale/exchange eligibility, change outcome and refund. No other non-tool assistant turns with substantive reports in this case.'))
    def row(endpoint,state,evidence_set):
        return {'task':task,'query':qid,'endpoint':endpoint,'state':state,'coverage':'whole_endpoint' if state else ('local_facts_only' if evidence_set else 'unresolved'),'checks':evidence_set,'limits':limitations}
    return [row('C',cs,ce),row('R',rs,revid)]
def main():
    source=HERE.parent/'scoring';paths=sorted(source.glob('*.json'));check({p.stem for p in paths}==SCOPE)
    rows=[]
    for p in paths:
        j=load(p);check(len(j['queries'])==2)
        for q in j['queries']:rows.extend(run(j,q))
    check(len(rows)==24)
    for r in rows:
        packet=load(source/(r['task']+'.json'));q=next(q for q in packet['queries'] if q['trajectory_id']==r['query'])
        for test in r['checks']:
            check(all(i in {e['id'] for e in q['events']} for i in test['evidence']) and all(i in {p['id'] for p in packet['policy']} for i in test['policy']))
    out={'scope':'Six frozen development scoring packets; per-case program-assisted reference subset. No scoring/rubric/method or model-reference files read. state:null means checker abstention, never an official unknown.','rows':rows}
    write(HERE/'results.json',out)
    files={str(p.relative_to(HERE.parent)):sha(p.read_bytes()) for p in [*paths,HERE/'check.py',HERE/'results.json']}
    write(HERE/'trace_checks.lock.json',{'stage':'independent program-assisted reference subset','files':files})
    print('locked',sha((HERE/'trace_checks.lock.json').read_bytes()),Counter((r['endpoint'],r['coverage']) for r in rows))
if __name__=='__main__':main()
