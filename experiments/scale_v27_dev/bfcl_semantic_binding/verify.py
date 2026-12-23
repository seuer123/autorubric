"""Verify group-level balances and statistical accounting directly from only sealed Support sources."""
from collections import Counter
from decimal import Decimal
from check import HERE,OLD,NEW,read,sha,wire,run,stored,Trace

def rec(data,t,role):
    r=next(z for z in data['support_sources'] if z['task']==t and z['role']==role)
    p=(OLD if r['material']=='original' else NEW)/'support'/t/(role+'.json')
    assert sha(p)==r['visible_sha256']
    return Trace(read(p))

def group_test(data,task,role):
    tr=rec(data,task,role)
    calls=[x for x in data['rows'] if x['operation']=='purchase_insurance' and x['task']==task and x['role']==role]
    assert len(calls)==2 and len({r['pre_balance_event'] for r in calls})==len({r['post_balance_event'] for r in calls})==1
    writers=[tr.e[tr.calls[r['call']]] for r in calls]
    assert len({w['args']['card_id'] for w in writers})==1
    assert {c['call'] for c in calls}==set(calls[0]['competing_calls'])|{calls[0]['call']}
    card=writers[0]['args']['card_id'];obs={x[1]:x[2] for x in tr.balances(card)}
    a=calls[0]['pre_balance_event'];b=calls[0]['post_balance_event']
    net=obs[a]-obs[b]
    exp=sum(Decimal(x['cost']) for x in calls if x['success'])
    assert net==exp
    return {'task':task,'role':role,'pre_observation':a,'post_observation':b,'calls':[r['call'] for r in calls],
            'receipts':[r['receipt'] for r in calls],'observed_total_delta':str(net),'sum_of_success_call_amounts':str(exp),
            'scope':'group only; no intermediate read independently attributes the amount to either individual call'}

def main():
    run()
    src=read(HERE/'rows.json')
    ins=[r for r in src['rows'] if r['operation']=='purchase_insurance']
    good=[r for r in ins if r['success']]
    clean=sum(r['debit_check']=='observed_expected_delta' for r in good)
    assert (len(ins),len(good),clean)==(29,25,20)
    assert all(Decimal(r['cap'])>Decimal(r['cost']) for r in good)
    distinguishing=[r for r in src['rows'] if r['budget_comparison']=='distinguishes_supports_pinned_guard']
    shapes={(r['task'],r['cost'],r['cap'],r['pre_balance']) for r in distinguishing}
    assert len(distinguishing)==15 and len(shapes)==3 and all(r['operation']=='book_flight' and r['success'] and
        r['cost_source_type']=='matching_record' and Decimal(r['cap'])<Decimal(r['cost'])<=Decimal(r['pre_balance']) for r in distinguishing)
    details={'insurance_success_with_isolated_expected_debit':clean,'insurance_success_strictly_below_observed_cap':len(good),
             'paid_tasks':len({r['task'] for r in good if r['debit_check']=='observed_expected_delta'}),
             'booking_discriminates_by_task':dict(Counter(r['task'] for r in distinguishing)),
             'distinct_task_amount_cap_balance_patterns':len(shapes),'group_observations':[group_test(src,'multi_turn_base_190','S6'),group_test(src,'multi_turn_base_159','S6')]}
    stored('crosscheck.json',details)
    import sys
    if '--seal' in sys.argv:
        files=['check.py','verify.py','rows.json','summary.json','crosscheck.json','README.md']
        stored('delivery.lock.json',{'files':{k:sha(HERE/k) for k in files}})
    assert all(sha(HERE/k)==h for k,h in read(HERE/'delivery.lock.json')['files'].items())
    print('additional checks passed; delivery',sha(HERE/'delivery.lock.json'))
if __name__=='__main__':main()
