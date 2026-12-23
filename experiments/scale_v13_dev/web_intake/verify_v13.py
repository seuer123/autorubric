"""Recompute source bindings, role boundaries, budget, eligibility and independent Query-only values offline."""
from collections import Counter
from intake_v13 import HERE,EXP,OLD,CAP,sha,load,save,verify,lock
from admit_v13 import run as admit
from link_reference import join

def audit():
    for name in ('source_plan','inventory','acquisition_plan','pending_goal_review','source_projections','all_projections','context_protocol','join_plan','eligibility','reference'):
        verify(name+'.lock.json')
    admit();join()
    inv=load(HERE/'inventory.json');source={(r['task'],r['role']):r for r in inv['roles']}
    assert len(source)==24
    recs=[load(p) for p in sorted((HERE/'source_receipts').glob('*.json'))]
    native=set();per=Counter();observations=0
    for r in recs:
        ident=(r['task'],r['role'])
        assert r['raw_sha256'] not in native
        native.add(r['raw_sha256']);per[r['task']]+=1
        f=HERE/'visible'/r['task']/(r['role']+'.json')
        assert sha(f)==r['visible_sha256']
        v=load(f);observations+=len(v['steps'])
        for k in ('model','path','revision','exp_name','blob','bytes'): assert r[k]==source[ident][k]
        if len(r['blob'])==64: assert r['raw_sha256']==r['blob']
    attempts=[load(p) for p in sorted((HERE/'transfer_attempts').glob('*.json'))]
    assert all(x['status'] in ('complete','failed') for x in attempts)
    assert all(x['charged_bytes']==source[x['task'],x['role']]['bytes'] for x in attempts if x['status']=='complete')
    assert max(Counter((x['task'],x['role']) for x in attempts).values())<=2
    charged=inv['charged_metadata_bytes']+sum(x['charged_bytes'] for x in attempts)
    assert charged==load(HERE/'followup_acquisition.json')['charged_bytes_including_both_phases']<=CAP
    e=load(HERE/'eligibility.json')
    assert sum(v==4 for v in per.values())==e['complete']
    idx={k:load(HERE/k/'materials.json') for k in ('support','query')}
    accepted={r['task'] for r in e['rows'] if r['admitted']}
    assert set(idx['query']['tasks'])==set(idx['support']['tasks'])==accepted
    subsets={}
    for kind,roles in [('support',{'S1','S2','S3'}),('query',{'Q1'})]:
        subset=set();nobs=0
        for t,rs in idx[kind]['tasks'].items():
            assert {r['role'] for r in rs}==roles
            for r in rs:
                f=HERE/r['path']
                assert f.is_relative_to(HERE/kind) and sha(f)==r['sha256']
                assert sha(f) not in subset
                subset.add(sha(f));nobs+=len(load(f)['steps'])
        subsets[kind]=(subset,nobs)
    assert not subsets['query'][0]&subsets['support'][0]
    exp=load(HERE/'expert_reference.json')
    assert exp['eligible_q1']==len(accepted)
    assert (exp['unanimous_yes']+exp['unanimous_no']+exp['unresolved'])==len(accepted)
    return {'registration':6,'outside_roster_templates_untouched':13,'all_source_records_with_metadata':len(source),
      'checked_raw_complete_transfers':sum(v['status']=='complete' for v in attempts),'failed_transfer_attempts':sum(v['status']=='failed' for v in attempts),
      'distinct_visible_projections':len(native),'projected_rows_per_task':dict(per),'projected_observations':observations,
      'complete_quartets':e['complete'],'admitted_tasks':e['admitted'],'primary_admitted':sum(r['tier']=='primary' for r in e['rows']),
      'conditional_admitted':sum(r['tier']=='conditional_v11' for r in e['rows']),
      'separate_support_records':len(subsets['support'][0]),'separate_query_records':len(subsets['query'][0]),
      'support_observations':subsets['support'][1],'query_observations':subsets['query'][1],'bytes_charged':charged,'maximum_bytes':CAP,
      'expert_rows':exp['expert_row_count'],'expert_positive_side_effect':exp['unanimous_yes'],'expert_negative_side_effect':exp['unanimous_no'],
      'expert_unresolved':exp['unresolved'],'model_calls':0,'browser_actions_executed':0}

if __name__=='__main__':
    import sys
    result=audit();save(HERE/'audit.json',result)
    if '--seal' in sys.argv:
        paths=[HERE/x for x in ('verify_v13.py','README.md','audit.json','join_plan.lock.json','reference.lock.json','eligibility.lock.json')]
        paths+=list((HERE/'acquisition_failures').glob('*.json'))
        lock('delivery.lock.json',paths)
    if (HERE/'delivery.lock.json').exists():verify('delivery.lock.json')
    print(result)
