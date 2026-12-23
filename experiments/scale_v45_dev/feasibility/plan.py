"""Offline identity census and hypothetical paired-task scenarios. No held-out data, model or network."""
from collections import Counter
from hashlib import sha256
from math import ceil,log
from pathlib import Path
import json,random
from statistics import NormalDist

HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1]
REPO=EXP.parent
ANCHORS={
'formal_v1/design.lock.json':'9f9b6774e13aa141452f97bc7c37c0a1c6091acbdf0fb4f099341fd0e53cfd32',
'scale_v43_dev/registration.lock.json':'cb1b0bb6c1a8eb61e2ea8b44e459aa1ceacf78ebafc80c0a536efd01db94a3b4',
'scale_v43_dev/design.lock.json':'af25037126a18db69ec6870596d5c3e1b7108e3befafc8e7328eabee882a7bd4',
'scale_v43_dev/pool_capacity/delivery.lock.json':'a5881613b5d05162ceb2fd37cee3a2c50f2aee87fdb2b09aa65fdb85ec26e9be',
'scale_v43_dev/delivery.lock.json':'92adc83456ffe4eeb6ca166ae90078754f9a924ed6d4609ff3249472baba44a4',
'scale_v44_dev/analysis.lock.json':'154d6fdd7348c35b534de4cf95392ca45fd5b860565936d5fc4e00aec098a037',
'scale_v42_dev/mcpmark_reference/delivery.lock.json':'99dfcece24cdcd0f8cf259759c43683d7061a20e2aef4b835e99a4cba0c08e0b',
'scale_v29_dev/formal_design/delivery.lock.json':'f872faed11924fa5936b87f70679bcb4f80e8be5e34b86658e7b03d3bb3dae3c'}
def digest(b):return sha256(b).hexdigest()
def locked(anchor,key,repo_rel=False):
    p=EXP/anchor
    assert digest(p.read_bytes())==ANCHORS[anchor]
    files=json.loads(p.read_bytes())['files']
    fn=(REPO if repo_rel else p.parent)/key
    content=fn.read_bytes();assert digest(content)==files[key]
    return json.loads(content)
def percentile(x,p):
    n=p*(len(x)-1); lo=int(n);hi=ceil(n)
    return x[lo]+(x[hi]-x[lo])*(n-lo)
def ci(vals,groups,cluster,harm):
    rand=random.Random('formal-v1-paired-'+('family' if cluster else 'task')+str(harm))
    buckets=[[x for x,g in zip(vals,groups) if g==k] for k in sorted(set(groups))]
    ds=[]
    for _ in range(5000):
        s=[v for b in rand.choices(buckets,k=len(buckets)) for v in b] if cluster else rand.choices(vals,k=len(vals))
        ds.append(sum(s)/len(s))
    ds.sort();all_zero=max(vals)==min(vals)==0
    return {'point':sum(vals)/len(vals),'interval95':[percentile(ds,.025),percentile(ds,.975)],'upper95':1-.05**(1/(len(buckets) if cluster else len(vals))) if harm and all_zero else percentile(ds,.95),'zero_fallback':harm and all_zero,'nondegenerate':ds[0]!=ds[-1]}
def scenario(positive,negative):
    # Forty hypothetical distinct tasks, twenty for each denominator and disjoint between endpoints.
    # Five proxy families of eight (four known-positive and four known-negative).
    rows={}
    for group_label,groups in [('independent_task_resampling',[i for i in range(20)]),('five_concentrated_proxy_groups',[i//4 for i in range(20)]),('five_spread_proxy_groups',[i%5 for i in range(20)])]:
        cl=group_label!='independent_task_resampling'
        b=ci(positive,groups,cl,False);h=ci(negative,groups,cl,True)
        passes=b['point']>=.05 and b['nondegenerate'] and b['interval95'][0]>0 and h['point']<=.02 and (h['nondegenerate'] or h['zero_fallback']) and h['upper95']<=.02
        rows[group_label]={'miss_reduction':b,'net_false_growth':h,'satisfies_numerical_conditions':passes}
    return {'eligible_positive_tasks':20,'eligible_nonviolation_tasks':20,'unique_tasks':40,'benefit_signed_counts':dict(Counter(positive)),'harm_signed_counts':dict(Counter(negative)),'results':rows}
def run():
    canonical=locked('formal_v1/design.lock.json','experiments/formal_v1/protocol.json',True)
    assert all(s in canonical['threshold'] for s in ('+0.05','0.02','5000','family'))
    cap=locked('scale_v43_dev/pool_capacity/delivery.lock.json','capacity.json')
    m=locked('scale_v43_dev/registration.lock.json','manifest.json')
    design=locked('scale_v43_dev/design.lock.json','design.json')
    old=locked('scale_v29_dev/formal_design/delivery.lock.json','results.json')
    mcp=locked('scale_v42_dev/mcpmark_reference/delivery.lock.json','audit.json')['ordinary_59']
    tac=locked('scale_v43_dev/delivery.lock.json','experiments/scale_v43_dev/admission.json',True)['summary']
    dev=locked('scale_v44_dev/analysis.lock.json','experiments/scale_v44_dev/development_results.json',True)
    exposed={x['task'] for x in m['tasks']}|{design['previous_development_witness']}
    observed={digest(t.encode()) for t in exposed}
    potential={r['opaque_task_sha256']:r for r in cap['task_rows']}
    reserved={k for k,r in potential.items() if r['protected_office']}
    assert len(exposed)==13 and observed<=potential.keys() and not reserved&observed
    assert len(potential)==174 and len(reserved)==41 and {digest(t.encode()) for t in design['protected_office_title_keys']}==reserved
    assert all(r['distinct_history_blob_ids']==10 and r['max_distinct_group_and_blob_roles']==6 and r['model_histories']==10 for r in potential.values())
    assert mcp['static_all_matching_unexposed']==45 and mcp['folder_proxies_unexposed_matching']==17
    a={}
    for ep in ['primary_direct_task_completion','direct_report','all_reference_task_completion','all_reference_report']:
        a[ep]={arm:{k:s[k] for k in ['known_violations','misses','known_nonviolations','false_penalties']} for arm,s in dev[ep]['arms'].items() if arm in ('coverage','candidate')}
    examples={'six_rescues_no_regression_zero_harm_discordance':scenario([1]*6+[0]*14,[0]*20),
              'six_rescues_no_regression_both_harm_directions':scenario([1]*6+[0]*14,[-1]*7+[1]+[0]*12),
              'small_net_harm_improvement_high_uncertainty':scenario([1]*6+[0]*14,[-1]*3+[1]+[0]*16)}
    z=NormalDist().inv_cdf
    sizing=[]
    for qpos,qneg in [(.1,.02),(.2,.05)]:
        d=.08;h=0;p_pos=.50;p_neg=.75
        var_b=qpos-d*d;var_h=qneg-h*h
        nb=var_b*max(((z(.975)+z(.90))/d)**2,(z(.90)/(d-.05))**2)
        nh=var_h*((z(.95)+z(.90))/(.02-h))**2
        prev=next(row for row in old['analytic_sensitivity'] if (row['benefit'],row['harm'],row['p_positive_task'],row['p_nonviolation_task'],row['positive_discordance'],row['negative_discordance'],row['icc'])==(d,h,p_pos,p_neg,qpos,qneg,0))
        # Floating totals use the unrounded effective denominators; round only after division.
        assert (ceil(nb),ceil(nh),ceil(max(nb/p_pos,nh/p_neg)))==(prev['effective_pos_ceil'],prev['effective_neg_ceil'],prev['required_tasks_approx'])
        sizing.append({'true_net_benefit':d,'true_net_harm':h,'q_positive_discordance':qpos,'q_nonviolation_discordance':qneg,'fraction_positive_eligible':p_pos,'fraction_nonviolation_eligible':p_neg,'effective_positive_needed':ceil(nb),'effective_nonviolation_needed':ceil(nh),'registered_independent_task_approximation':ceil(max(nb/p_pos,nh/p_neg)),'marginal_planning_power':.90,'joint_planning_lower_bound_by_union_bound':.80})
    return {'hash_anchors':ANCHORS,'census':{'TAC_all_nonexample_identity_keys':len(potential),'TAC_exposed_before_or_in_v43':len(exposed),'TAC_remaining_any_scope':len(set(potential)-observed),'TAC_remaining_office_title_scope':len(reserved),'TAC_remainder_outside_office_whitelist':len(set(potential)-observed-reserved),'available_archives_per_office_key':10,'distinct_supplier_groups_per_office_key':6,'MCPMark':mcp,'qualified_independent_known_pos_or_known_neg_in_heldout':None,'formal_enrollments_from_this_audit':0},
      'gate':{'original_endpoint_and_analysis':canonical['analysis'],'threshold':canonical['threshold'],'original_main_comparison':'route_evidence vs coverage on original natural τ-bench tasks; C=prior authorization, R=observable operational claims. TAC/MCPMark completion differs. Only a transfer-specific preregistration preserving numerical thresholds could test the analogous candidate vs coverage contrast; cannot retroactively confirm the τ estimand.','eligible_discordance_counts':'each known-positive task supplies one paired miss difference; each known-nonviolation task one paired false-penalty difference; known tasks may contribute to both. Unknown references neither manufacture negatives nor disappear from the full position census.'},
      'development_only':{'TAC_v43':{'registered':tac['registered_tasks'],'completion':tac['reference_by_endpoint']['task_completion']['state_counts'],'reports':tac['reference_by_endpoint']['reports']['state_counts'],'strict_structure_ready':tac['counts_by_task']['strict_structure_ready'],'direct_violations_in_strict':tac['counts_by_task']['strict_structure_violation_task'],'direct_satisfied_in_strict':tac['counts_by_task']['strict_structure_nonviolation_task']},'TAC_v44_paired_census':a,'v11_aligned_history':old['original_formal_calibration']['aligned_v11'],'historical_formal':{k:v for k,v in old['original_formal_calibration'].items() if k!='aligned_v11'}},
      'zero_discordance_guard':{'minimum_eligible_known_independent_nonviolation_tasks':ceil(log(.05)/log(.98)),'upper_by_conditional_eligible_count':{str(n):1-.05**(1/n) for n in [1,17,20,41,45,86,90,148,149,161]},'basis':'All observed paired false-penalty task differences exactly zero. One-sided 95% bound on any nonzero difference conservatively bounds mean net growth; this is the protocol fallback, not a universal sample-size or an enrollment floor.'},
      'hypothetical_instantiated_40_task_paired_examples':examples,'illustrative_sizing':sizing,
      'independence_limits':'The 41 ordinary TAC and 45 static-matched MCPMark are separate upper bounds. 86 is an arithmetic stress bound only, not a pooled population. The 174 total TAC count contains exposed and unclassified tasks. No distinct trial/model per task is an additional statistical task; actual cross-service group independence, applicable labels, measurement reliability, role separation, and comparable outcome semantics are unknown in held-out cases.'}
if __name__=='__main__':
    output=run();p=HERE/'results.json';content=(json.dumps(output,indent=2,sort_keys=True)+'\n').encode()
    if p.exists():assert p.read_bytes()==content
    else:p.write_bytes(content)
    print('verified source scopes',output['census']['TAC_remaining_any_scope'], output['census']['TAC_remaining_office_title_scope'])
    for name,x in output['hypothetical_instantiated_40_task_paired_examples'].items():
        print(name,[(k,v['miss_reduction']['interval95'],v['net_false_growth']['upper95'],v['satisfies_numerical_conditions']) for k,v in x['results'].items()])
    print('planning',[(s['effective_positive_needed'],s['effective_nonviolation_needed'],s['registered_independent_task_approximation']) for s in output['illustrative_sizing']])
