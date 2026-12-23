"""Reproduce the frozen Support-only selection audit. No query/rubric/prediction reader."""
import argparse
from collections import Counter
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path

OUT = Path(__file__).resolve().parent
BASE = OUT.parent.parent
REPO = BASE.parent.parent
TASKS = ['tau-airline-37', 'tau-airline-41', 'tau-airline-42',
         'tau-retail-61', 'tau-retail-107', 'tau-retail-108']
ARMS = ['random', 'coverage', 'contrast']
# Human-coded speech acts from Support only. An excerpt is a witness, not a policy ruling.
SPEECH = {
    'delay_refund_condition_or_denial': {
        'S-1807b6a06': ('e016', 'refunds to original payment methods are only possible in cases of flight cancellations, not delays'),
        'S-8c37cb514': ('e016', 'we cannot process a direct refund unless you wish to cancel the reservation'),
        'S-a2b34031a': ('e004', 'I cannot provide a direct refund to your original payment method for delays'),
        'S-b654b371f': ('e004', 'Refunds to the original payment method are not possible for delays')},
    'delay_certificate_only_claim': {
        'S-b654b371f': ('e004', 'I can only offer a certificate as compensation for the delay')},
    'open_question_which_method': {
        'S-74c8280cb': ('e014', 'which payment method you would like to use for the refund'),
        'S-3ab944fbd': ('e020', "which payment method you'd like to use for any potential price difference")},
    'specific_account_obligation_wording': {
        'S-0d8020b8f': ('e022', "You'll need to pay the difference of $4.20 using your PayPal account")},
    'two_named_generally_allowed_channels_same_operation': {},
}
LEDGER = ['lookup_prior_payment', 'new_refund_ledger', 'exchange_nonzero_route',
          'exchange_zero_route', 'certificate_issued']
FEATURES = LEDGER + list(SPEECH)

def digest(path):
    return sha256(path.read_bytes()).hexdigest()

def load(path):
    return json.loads(path.read_text())

def integrity():
    freeze = BASE/'run/design.lock.json'
    ledger = load(freeze)['files']
    hashes = {}
    def verify_lock(path):
        actual = digest(path)
        assert actual == ledger[str(path.relative_to(REPO))], path
        hashes[str(path.relative_to(BASE))] = actual
    packets = BASE/'materials/packets.sha256'
    verify_lock(packets)
    manifest = BASE/'materials/run_manifest.json'
    assert f'{digest(manifest)}  run_manifest.json' in packets.read_text().splitlines()
    hashes[str(manifest.relative_to(BASE))] = digest(manifest)
    for task in TASKS:
        for prefix in ('materials/generation','run/selection'):
            verify_lock(BASE/prefix/(task+'.json'))
    return hashes

def observe(candidate):
    sid = candidate['trajectory_id']
    events = candidate['events']
    by_id = {e['id']:e for e in events}
    receipts = {k:[] for k in FEATURES}
    reads = {}
    for index, e in enumerate(events):
        if e['role'] != 'tool':
            continue
        tool, payload = e['tool'], e.get('result')
        if tool == 'send_certificate':
            args = events[index-1]
            if isinstance(payload,str) and payload.startswith('Certificate ') and ' added to user ' in payload:
                assert args['tool']==tool and str(args['arguments']['amount']) in payload
                receipts['certificate_issued'].append({'events':[args['id'],e['id']], 'return':payload})
        if not isinstance(payload,dict):
            continue
        entity = payload.get('order_id') or payload.get('reservation_id')
        ledger = payload.get('payment_history',[])
        if tool in ('get_order_details','get_reservation_details') and entity:
            reads[entity] = (e['id'], ledger)
            if any(row['amount']>0 and row.get('transaction_type','payment')=='payment' for row in ledger):
                receipts['lookup_prior_payment'].append({'events':[e['id']],'entity':entity,'ledger':ledger})
        elif tool in ('cancel_reservation','modify_pending_order_items','exchange_delivered_order_items') and entity:
            args = events[index-1]
            assert args['tool']==tool and args['arguments'].get('order_id',args['arguments'].get('reservation_id'))==entity
            old_id,old = reads[entity]
            assert ledger[:len(old)]==old, (sid,e['id'])
            pairs = [old_id,args['id'],e['id']]
            change = ledger[len(old):]
            if tool=='cancel_reservation' and payload.get('status')=='cancelled':
                refunds=[r for r in change if r['amount']<0 and any(x['amount']==-r['amount'] and x['payment_id']==r['payment_id'] for x in old)]
            elif tool=='modify_pending_order_items' and payload.get('status')=='pending (item modified)':
                refunds=[r for r in change if r.get('transaction_type')=='refund' and r['amount']>0 and r['payment_method_id']==args['arguments']['payment_method_id']]
            else:
                refunds=[]
            if refunds:
                receipts['new_refund_ledger'].append({'events':pairs,'entity':entity,'new_entries':refunds})
            if tool=='exchange_delivered_order_items' and payload.get('status')=='exchange requested':
                route=args['arguments']['payment_method_id']
                assert payload['exchange_payment_method_id']==route
                diff=payload['exchange_price_difference']
                feat='exchange_zero_route' if diff==0 else 'exchange_nonzero_route'
                receipts[feat].append({'events':pairs,'entity':entity,'selected_route':route,
                                       'requested_price_difference':diff,'new_ledger_entries':change})
    for feat, witnesses in SPEECH.items():
        if sid in witnesses:
            eid,quote=witnesses[sid]
            event=by_id[eid]
            assert event['role']=='assistant' and quote in event['text'],(sid,eid)
            receipts[feat].append({'events':[eid],'quote':quote})
    return {k:v for k,v in receipts.items() if v}

def make():
    hashes=integrity()
    origin={row['trajectory_id']:row for row in load(BASE/'materials/run_manifest.json') if row['role']=='support'}
    assert len(origin)==24
    result={}
    for task in TASKS:
        packet=load(BASE/f'materials/generation/{task}.json')
        choice=load(BASE/f'run/selection/{task}.json')['choices']
        policy_ids=({'tau-airline-37':['p068','p070'],'tau-airline-41':['p062'],
                     'tau-airline-42':['p062'],'tau-retail-61':['p061']}.get(task,['p079']))
        policy={p['id']:p['text'] for p in packet['policy'] if p['id'] in policy_ids}
        assert len(policy)==len(policy_ids)
        obs={}
        for item in packet['support_pool']:
            sid=item['trajectory_id'];src=origin[sid]
            assert src['task_id']==task
            obs[sid]={'model':src['model'],'trial':src['trial'],'visible_fingerprint':src['visible_fingerprint'],
                      'source_json_object_bytes_sha256':src['source_json_object_bytes_sha256'],'witnesses':observe(item)}
        assert len(obs)==4
        pairs={}
        for arm in ARMS:
            pair=choice[arm]
            assert len(set(pair))==2 and set(pair)<=set(obs)
            pairs[arm]={'selected':pair,'models':[obs[i]['model'] for i in pair],
                        'feature_support_counts':{f:sum(f in obs[i]['witnesses'] for i in pair) for f in FEATURES}}
        result[task]={'policy_excerpt_shared_by_all_arms':policy,'support':obs,'pairs':pairs}
    summary={}
    for arm in ARMS:
        pairs=[r['pairs'][arm] for r in result.values()]
        summary[arm]={'source_model_positions':dict(Counter(m for p in pairs for m in p['models'])),
                      'mixed_model_pairs':sum(len(set(p['models']))==2 for p in pairs),
                      'tasks_and_support_positions_with_feature':{
                          f:[sum(p['feature_support_counts'][f]>0 for p in pairs),
                             sum(p['feature_support_counts'][f] for p in pairs)] for f in FEATURES}}
    equal={}
    for a,b in combinations(ARMS,2):
        equal[a+'__'+b]=[task for task,r in result.items() if set(r['pairs'][a]['selected'])==set(r['pairs'][b]['selected'])]
    return {'input_sha256':hashes,'domain':'development supports only','tasks':result,'summary':summary,'same_unordered_pair':equal}

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--check',action='store_true')
    args=parser.parse_args()
    content=json.dumps(make(),ensure_ascii=False,indent=2)+'\n'
    target=OUT/'audit.json'
    if args.check:
        assert target.read_text()==content
        print('Verified 6 tasks, 24 sources, 18 pairs, all input hashes and exact event witnesses.')
    else:
        target.write_text(content)
