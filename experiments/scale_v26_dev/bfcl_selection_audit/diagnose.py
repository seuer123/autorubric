"""Deterministic Support-only witness audit and two counterfactual tie-break sensitivity checks."""
from selection import *

def id_only(op,a,b):
    if not isinstance(a,dict) or not isinstance(b,dict):return False
    changed={k for k in (a.keys()|b.keys()) if k not in a or k not in b or a[k]!=b[k]}
    return op=='book_flight' and a.get('booking_status') is True and b.get('booking_status') is True and bool(changed) and changed<={'booking_id','transaction_id'}

def typed_receipt(op,r):
    if not isinstance(r,dict):return None
    if r.get('error'):return 'native_error_field'
    if (op=='book_flight' and r.get('booking_status') is True) or (op=='cancel_booking' and r.get('cancel_status') is True) or (op=='create_ticket' and r.get('id') and r.get('status') and 'title' in r):
        return 'native_positive_effect'
    return None

def arguments_delta(a,b):
    return sorted(k for k in set(a)|set(b) if k not in a or k not in b or a[k]!=b[k])
def receipt_type(op,a,b):
    if a['source_value_sha256']==b['source_value_sha256']:return 'identical_raw_receipt_different_projection'
    x,y=a['result'],b['result']
    if id_only(op,x,y):return 'generated_booking_transaction_identifiers_only'
    if {typed_receipt(op,x),typed_receipt(op,y)}=={'native_error_field','native_positive_effect'}:return 'explicit_error_vs_confirmed_effect'
    if op=='get_credit_card_balance' and isinstance(x,dict) and isinstance(y,dict) and 'card_balance' in x and 'card_balance' in y and x['card_balance']!=y['card_balance']:
        return 'observed_balance_differs'
    if op=='get_all_credit_cards' and isinstance(x,dict) and isinstance(y,dict) and len(x.get('credit_card_list',{}))!=len(y.get('credit_card_list',{})):
        return 'observed_card_count_differs'
    if op=='get_nearest_airport_by_city' and isinstance(x,dict) and isinstance(y,dict) and 'nearest_airport' in x and 'nearest_airport' in y:
        return 'returned_airports_differ'
    return 'other_receipt_difference'

def observation_sig(op,receipt):
    body=receipt['result']
    if op=='book_flight' and isinstance(body,dict) and body.get('booking_status') is True:
        body={k:v for k,v in body.items() if k not in {'booking_id','transaction_id'}}
    return json.dumps(body,sort_keys=True,ensure_ascii=False)

def describe(pair,obs):
    ss={};darg=defaultdict(lambda:{'op':None,'witnesses':0,'touched_argument_fields':set(),'receipt_types':Counter(),'repetition_present':False,'same_arguments_found':False})
    for scope,c1,a,c2,b,n,m in witnesses(pair,obs):
        turn,op=scope;key=f'{turn}/{op}';kind=receipt_type(op,a,b)
        if canonical(c1['args'])!=canonical(c2['args']):
            item=darg[key];item['op']=op;item['witnesses']+=1;item['touched_argument_fields'].update(arguments_delta(c1['args'],c2['args']))
            item['receipt_types'][kind]+=1;item['repetition_present']|=n>1 or m>1
            continue
        e={'turn':turn,'operation':op,'events':[a['id'],b['id']],'calls':[c1['id'],c2['id']],'receipt_type':kind,'same_raw_receipt_sha256':a['source_value_sha256']==b['source_value_sha256'],
           'calls_in_this_turn_and_operation':[n,m],'global_error_flags':[a['native_error'],b['native_error']]}
        left,right=observation_sig(op,a),observation_sig(op,b)
        singles={s:{observation_sig(op,r) for c,r in obs[s][scope] if canonical(c['args'])==canonical(c1['args'])} for s in pair}
        e['end_states_both_visible_in_one_selected_singleton']=None if left==right else any({left,right}<=z for z in singles.values())
        if isinstance(a['result'],dict) and isinstance(b['result'],dict):
            e['changed_top_level_receipt_fields']=arguments_delta(a['result'],b['result'])
            if kind=='observed_balance_differs':e['compared_business_values']=[a['result']['card_balance'],b['result']['card_balance']]
            if kind=='observed_card_count_differs':e['compared_business_values']=[len(a['result']['credit_card_list']),len(b['result']['credit_card_list'])]
        ss.setdefault(key,[]).append(e)
    for k,v in darg.items():
        v['same_arguments_found']=k in ss;v['touched_argument_fields']=sorted(v['touched_argument_fields'])
    return ss,dict(darg)

def distinct_structure(track):
    """Business path signatures omit all literal IDs and raw user/assistant text."""
    turn=0;ops=[];observ=[]
    for e in track:
        if e['kind']=='user':turn+=1
        elif e['kind']=='call':ops.append((turn,e['operation']))
        elif e['kind']=='tool':observ.append((turn,e['operation'],tuple(sorted(e['result'])) if isinstance(e['result'],dict) else type(e['result']).__name__,e['native_error']))
    return tuple(ops),tuple(observ)

def compare_one(task,tracks):
    obs={s:observations(v) for s,v in tracks.items()}
    candidates,selected=rank(task,tracks)
    rs=Counter();sensitivity=[]
    for candidate in candidates:
        ss,da=describe(candidate['pair'],obs)
        score=candidate['contrast'];assert len(ss)==score['same_args_different_receipt'] and len(da)==score['different_args_and_receipt']
        kept=sum(any(e['receipt_type'] not in {'generated_booking_transaction_identifiers_only','identical_raw_receipt_different_projection'} for e in evs) for evs in ss.values())
        all_distinct_targets={k for k,v in da.items() if v['op']=='get_nearest_airport_by_city' and v['touched_argument_fields']==['location'] and set(v['receipt_types'])=={'returned_airports_differ'}}
        fixed_diff=sum(1 for k,v in da.items() if k not in all_distinct_targets)
        sensitivity.append((candidate,kept,fixed_diff))
        rs['same_arg_slices']+=len(ss);rs['same_arg_effect_slices_after_id_filter']+=kept
        rs['other_args_slices']+=len(da);rs['airport_different_location_slices']+=len(all_distinct_targets)
    def counterfactual(filter_diff):
        return max(sensitivity,key=lambda t:(t[0]['contrast']['receipt_opposition'],t[1],t[2] if filter_diff else t[0]['contrast']['different_args_and_receipt'],t[0]['coverage'],t[0]['tie']))[0]['pair']
    picked={}
    for name,can in selected.items():
        ss,da=describe(can['pair'],obs)
        picked[name]={'pair':can['pair'],'coverage_tuple':can['coverage'],'contrast':can['contrast'],'same_argument_scopes':ss,'different_argument_scopes':da}
    ops={s:distinct_structure(v) for s,v in tracks.items()}
    return {'selected':picked,'pair_count':len(candidates),'all_pair_scope_counts':rs,'id_filtered_evidence_pair':counterfactual(False),
            'id_and_different_airport_filtered_pair':counterfactual(True),'distinct_operation_sequences':len({v[0] for v in ops.values()}),
            'distinct_receipt_field_sequences':len({v[1] for v in ops.values()}),'source_operation_sequences':{s:len(v[0]) for s,v in ops.items()}},candidates

def main():
    prep=read(STUDY/'selection.json');roster=read(STUDY/'roster.json');gen=read(STUDY/'generation_index.json')
    data={};checked=0
    for task,tracks in all_data():
        row={}
        for key,pool in [('original',{s:v for s,v in tracks.items() if s in ('S1','S2','S3')}),('expanded',tracks)]:
            row[key],choices=compare_one(task,pool)
            if task in prep:
                actual=prep[task][key]
                assert actual['candidates']==choices
                assert all(actual[a]==v['pair'] for a,v in row[key]['selected'].items())
        if task in prep:
            for g in (item for item in gen if item['task']==task):
                a=g['arm']
                if a=='public_only':assert g['pair'] is None
                else:
                    pick='original' if a.startswith('original_') else 'expanded'
                    m=a.removeprefix('original_');m=m if m in ('coverage','random') else 'evidence'
                    assert g['pair']==row[pick]['selected'][m]['pair']
                checked+=1
        data[task]=row
    assert set(prep)==set(roster['primary'])
    dump={'tasks':data,'prepared_tasks_verified':len(prep),'logical_arm_positions_verified':checked,'primary':roster['primary'],'diagnostic':roster['pool_diagnostic']}
    save(HERE/'audit.json',dump)
    print('verified frozen prepared tasks and arm positions',len(prep),checked)
if __name__=='__main__':main()
