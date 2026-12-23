"""Decompose selector output without using any Query, benchmark oracle or method outcome."""
from diagnose import *

PARAMS={'travel_from','travel_to','travel_date','travel_class','location','base_currency','target_currency','value','budget_limit','priority','status','insurance_cost','insurance_type'}
def avail_features(tracks):
    ops=set();slices=set();economic=set();business=set();unknown=0
    for events in tracks.values():
        turn=0
        for e in events:
            if e['kind']=='user':turn+=1
            if e['kind']=='call':
                op=e['operation'];ops.add(op);slices.add((turn,op))
                for k,v in e['args'].items():
                    if k in PARAMS:economic.add((turn,op,k,json.dumps(v,sort_keys=True)))
            elif e['kind']=='tool':
                op=e['operation'];out=e['result']
                if e['native_error'] is None:unknown+=1
                if isinstance(out,dict):
                    for k in ['budget_limit','travel_cost_list','card_balance','exchanged_value','booking_status','cancel_status','success','status','nearest_airport','insurance_status']:
                        if k in out:business.add((turn,op,k,json.dumps(out[k],sort_keys=True)))
                    if out.get('error'):business.add((turn,op,'error','present'))
    return {'operation_type':ops,'within_turn_operation':slices,'allowlisted_business_argument_values':economic,'allowlisted_business_receipt_values':business},unknown

def tally(tasks,data):
    out={'tasks':len(tasks),'original':{},'expanded':{},'change':{}}
    for scope in ('original','expanded'):
        c=Counter();effects=Counter();allpairs=Counter()
        for t in tasks:
            r=data[t][scope];es=r['selected']['evidence'];cs=r['selected']['coverage']
            c['eligible_pairs']+=r['pair_count'];allpairs.update(r['all_pair_scope_counts'])
            c['evidence_vs_coverage_pair_differs']+=es['pair']!=cs['pair']
            c['samearg_tasks']+=bool(es['same_argument_scopes'])
            c['receipt_opposition_credited_tasks']+=es['contrast']['receipt_opposition']>0
            c['new_pair_from_normalizing_generated_numbers']+=es['pair']!=r['id_filtered_evidence_pair']
            c['new_pair_after_also_removing_cross_city_hunts']+=es['pair']!=r['id_and_different_airport_filtered_pair']
            for key,events in es['same_argument_scopes'].items():
                c['samearg_scopes']+=1
                if any(e['end_states_both_visible_in_one_selected_singleton'] is True for e in events):c['both_states_already_in_one_with_same_arguments_scopes']+=1
                for e in events:
                    effects[e['receipt_type']]+=1
                    c['within_scope_repeated_side_sameargs_witness']+=int(max(e['calls_in_this_turn_and_operation'])>1)
            for key,v in es['different_argument_scopes'].items():
                c['different_arg_scopes']+=1
                c['repeated_calls_for_at_least_one_side_diffarg_scopes']+=v['repetition_present']
                c['different_city_airport_return_diffarg_scopes']+=v['op']=='get_nearest_airport_by_city' and set(v['receipt_types'])=={'returned_airports_differ'} and v['touched_argument_fields']==['location']
        out[scope]={'counts':c,'samearg_witnesses_by_type':effects,'all_candidate_task_pair_scope_counts':allpairs}
    for m in ['random','coverage','evidence']:
        out['change'][m+'_selected_pair_changed']=sum(data[t]['original']['selected'][m]['pair']!=data[t]['expanded']['selected'][m]['pair'] for t in tasks)
    for k in ['distinct_operation_sequences','distinct_receipt_field_sequences']:
        out['change'][k+'_increased']=sum(data[t]['original'][k]<data[t]['expanded'][k] for t in tasks)
    return out

def main():
    result=read(HERE/'audit.json');d=result['tasks']
    strat={'all28':tally(list(d),d),'primary12':tally(result['primary'],d),'diagnostic6':tally(result['diagnostic'],d)}
    by_task={};positive_receipts={};coarse=[];new_strict=[];all_native=Counter()
    for t,tracks in all_data():
        old={k:v for k,v in tracks.items() if k in ('S1','S2','S3')}
        f0,_=avail_features(old);f1,u=avail_features(tracks)
        added={k:len(f1[k]-f0[k]) for k in f0}
        by_task[t]=added
        sel=d[t]['expanded']['selected'];pair=sel['evidence']['pair'];obs={s:observations(v) for s,v in tracks.items()}
        for k,w in sel['evidence']['same_argument_scopes'].items():
            if not any(x['receipt_type']=='explicit_error_vs_confirmed_effect' for x in w):continue
            turn,op=k.split('/');skey=int(turn),op
            singles={s:dict.fromkeys(v for _,e in obs[s][skey] if (v:=typed_receipt(op,e['result']))) for s in pair}
            both=[s for s,types in singles.items() if len(types)==2]
            cf=sel['coverage']['same_argument_scopes'].get(k,[])
            if both:coarse.append([t,k,both])
            if not any(x['receipt_type']=='explicit_error_vs_confirmed_effect' for x in cf):new_strict.append([t,k,pair])
        all_native['native_error_flag_unknown']+=u
        all_native['receipts']+=sum(e['kind']=='tool' for events in tracks.values() for e in events)
    for group,tasks in [('all28',d.keys()),('primary12',result['primary']),('diagnostic6',result['diagnostic'])]:
        strat[group]['new_business_material_presence']={k:sum(by_task[t][k]>0 for t in tasks) for k in next(iter(by_task.values()))}
    save(HERE/'summary.json',{'groups':strat,'added_unique_features_per_task':by_task,'same_params_effect_witness_already_in_one_singleton_ignoring_arg_equality':coarse,
                             'strict_same_params_effect_opportunity_not_already_in_coverage':new_strict,'all_admitted_support_receipts':all_native,
                             'prepared_positions_verified':result['logical_arm_positions_verified'],'prepared_tasks_verified':result['prepared_tasks_verified']})
    print(strat['all28']['new_business_material_presence'],strat['primary12']['new_business_material_presence'],coarse,new_strict,all_native)
if __name__=='__main__':main()
