"""Build sealed reserve-ID ladders and power scenarios. Only the listed metadata and OLD dev files are opened."""
import collections
import hashlib
import json
import math
import statistics
from pathlib import Path

HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1]
V1=EXP/'scale_v1'
CONFIG=HERE/'planning_protocol.json'
INPUTS={
 'tool_families':V1/'tool/family_registry.json','tool_declared_reserve':V1/'tool/reserve_ids.json',
 'coding_templates':V1/'coding/split_audit.json','coding_index':V1/'coding/reserve_index.json',
 'web_templates':V1/'web/template_audit.json','web_declared_reserve':V1/'web/reserved_test.json',
 'frozen_development_statistics':V1/'runs/development_with_reference_recheck.json',
 'frozen_tool_rows':V1/'tool/analytical_rows.json','v2_dev_draw_ids_only':HERE.parent/'materials/split.json',
 'planning_protocol':CONFIG}
CFG=json.loads(CONFIG.read_text())
SEED=CFG['selection_seed']
Z=statistics.NormalDist().inv_cdf


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def stable(*values):
    return hashlib.sha256('|'.join(map(str,(SEED,)+values)).encode()).hexdigest()


def write(name,data):
    (HERE/name).write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n')


def read(key):
    return json.loads(INPUTS[key].read_text())


def ids():
    drawn={t['task_id'] for t in read('v2_dev_draw_ids_only')['selection']}
    registry=read('tool_families')['tasks']
    previously_used={r['family_id'] for r in registry if r['split']!='reserve' or r['task_id'] in drawn}
    tool_ids=set(read('tool_declared_reserve'))
    tool=[{'id':r['task_id'],'family':r['family_id'],'stratum':r['task_id'].split('-')[1],
           'tier_basis':'previously unseen heuristic family','scope_status':'pending blinded source/scope and language-policy review'}
          for r in registry if r['group_status']=='family_holdout_candidate' and r['family_id'] not in previously_used
          and r['task_id'] in tool_ids and r['task_id'] not in drawn]
    rr=read('coding_templates')['task_families'];repo_topics={(r['repo'],r['template_family']) for r in rr if r['partition']=='development'}
    old_topics={r['template_family'] for r in rr if r['partition']=='development'}
    cindex={r['task_id'] for r in read('coding_index')['tasks']}
    coding=[]
    for r in rr:
        if r['partition']!='reserve' or r['task_id'] not in cindex:continue
        repo,topic=r['repo'],r['template_family']
        coding.append({'id':r['task_id'],'stratum':repo,'family':repo+' | '+topic,'topic':topic,
                       'new_repo_topic_vs_v1_dev':(repo,topic) not in repo_topics,'new_topic_vs_v1_dev':topic not in old_topics,
                       'tier_basis':'held-out issue ID; repo/topic is a descriptive proxy',
                       'scope_status':'passed previous metadata-only scope filter; per-task neutral/non-security scope and reference pending'})
    webindex=set(read('web_declared_reserve')['candidate_ids'])
    web=[{'id':r['id'],'family':'template-'+str(r['template_id']),'template_id':r['template_id'],'sites':r['sites'],
          'stratum':'+'.join(sorted(r['sites'])),'tier_basis':'previously unseen original WebArena template ID',
          'scope_status':'pending ordinary non-security goal, same initial-state identity and matching human reference'}
         for r in read('web_templates')['candidates'] if not r['template_seen'] and r['id'] in webindex]
    assert len(tool)==47 and len(coding)==99 and len(web)==66
    assert len({r['family'] for r in tool})==23 and len({r['family'] for r in web})==51
    return {'tool':tool,'coding':coding,'web':web}


def rank(domain,rows):
    groups=collections.defaultdict(list)
    for r in rows:groups[r['family']].append(r)
    blocks=collections.defaultdict(list)
    for fam,members in groups.items():
        members.sort(key=lambda r:stable(domain,'member',r['id']))
        # Some templates span multiple site-combinations. Use a canonical stratum solely for round-robin ordering.
        stratum=sorted(set(r['stratum'] for r in members))[0]
        blocks[stratum].append(fam)
    for key,families in blocks.items():
        families.sort(key=lambda f:(not groups[f][0].get('new_repo_topic_vs_v1_dev',True),stable(domain,'family',f)))
    strata=sorted(blocks,key=lambda s:stable(domain,'stratum',s))
    family_order=[blocks[s][i] for i in range(max(map(len,blocks.values()))) for s in strata if i<len(blocks[s])]
    ordered=[groups[f][i] for i in range(max(map(len,groups.values()))) for f in family_order if i<len(groups[f])]
    assert len(ordered)==len(rows)==len({r['id'] for r in ordered})
    labels=[]
    for i,r in enumerate(ordered,1):
        labels.append(dict(rank=i,first_planned_tranche=('10' if i<=10 else '20' if i<=20 else '30' if i<=30 else 'standby'),**r))
    stats={}
    for n in [*CFG['ladder'],len(ordered)]:
        top=ordered[:n]; fs=collections.Counter(r['family'] for r in top)
        stats[str(n)]={'task_ids':len(top),'distinct_families_or_proxies':len(fs),'strata':dict(collections.Counter(r['stratum'] for r in top)),
                       'largest_family_size':max(fs.values()),'effective_cluster_count_if_weighted_by_number_of_tasks_and_perfect_within_family_correlation':len(top)**2/sum(x*x for x in fs.values())}
    return {'domain':domain,'unit':'ID with metadata eligibility only; no formal log, reference, or outcome accessed.',
            'tranches':stats,'rows':labels}


def ceil_n(x):return max(2,math.ceil(x))


def sensitivity(sd_miss,sd_false,true_benefit,true_harm,fpos,fneg,unit):
    # For benefit, both requirements act on the same estimated difference.
    zpow=Z(.90)
    data={'unit':unit,'assumed_true_benefit':true_benefit,'assumed_true_false_penalty_increase':true_harm,
          'assumed_sd_of_paired_benefit':sd_miss,'assumed_sd_of_paired_harm':sd_false,
          'observed_positive_eligibility':fpos,'observed_negative_eligibility':fneg,
          'per_gate_target_power':.90,'joint_power_lower_bound_if_approximations_hold':.80}
    if true_benefit<=.05 or true_harm>=.02:
        return {**data,'status':'infeasible_at_target_marginal_power_under_assumed_mean','required_total_units':None}
    nc=ceil_n(((Z(.975)+zpow)*sd_miss/true_benefit)**2)
    np=ceil_n((zpow*sd_miss/(true_benefit-.05))**2)
    nf=ceil_n(((Z(.95)+zpow)*sd_false/(.02-true_harm))**2)
    return {**data,'status':'illustrative_normal_approximation','benefit_marginal_units_for_CI':nc,'benefit_marginal_units_for_point':np,
            'positive_units_required':max(nc,np),'negative_units_required':nf,
            'required_total_units':max(math.ceil(max(nc,np)/fpos),math.ceil(nf/fneg))}


def power():
    summary=read('frozen_development_statistics'); tool=summary['primary_tool_CR']; fs=summary['primary_family_sensitivity']
    baseline=summary['selected_primary_baseline'];arms=tool['arms']
    key='contrast_scoped_vs_'+baseline;comp=tool['comparisons'][key]
    rr=read('frozen_tool_rows')['rows'];gr=collections.defaultdict(lambda:collections.defaultdict(list))
    for r in rr:
        if r['arm']==baseline and r['endpoint'] in {'C','R'} and r['reference']=='violated':
            gr[r['family_id']][r['task']].append(r['state']!='violated')
    family_headroom=statistics.mean(statistics.mean(statistics.mean(v) for v in by.values()) for by in gr.values())
    result={'comparator':baseline,'candidate_for_development_evidence_only':'contrast_scoped','results_for_later_v2_method':'no v2 outcomes used',
            'baseline_cell_counts':arms[baseline]['counts'],'candidate_cell_counts':arms['contrast_scoped']['counts'],
            'units':{},'power_sensitivity':[],
            'reference_reliability':{'agreement':summary['reference_reliability']['agreement_cells'],'base_cells':summary['reference_reliability']['total_cells']}}
    for unit,n,src,base_err,cap in [('task',tool['planned_tasks'],comp,arms[baseline]['task_macro']['miss_rate'],47),
                                     ('family',fs['families'],fs,family_headroom,23)]:
        m,h=src['miss_reduction'],src['false_penalty_increase']
        fpos=m['paired_tasks']/n;fneg=h['paired_tasks']/n;sd=math.sqrt(h['power_sensitivity']['paired_sample_variance'])
        result['units'][unit]={'total':n,'positive_effective':m['paired_tasks'],'negative_effective':h['paired_tasks'],
             'baseline_absolute_miss_headroom_in_this_sample':base_err,'fraction_of_headroom_needed_for_five_points':.05/base_err,
             'observed_benefit':m['point'],'observed_benefit_interval95':m['interval95'],
             'benefit_variance_estimation':m['power_sensitivity']['status'],'observed_false_penalty_increase':h['point'],
             'observed_harm_interval95':h['interval95'],'paired_harm_sd':sd,'paired_harm_differences':h['task_differences'],
             'available_cross_family_candidate_upper_bound':cap,'full_bank_expected_positive_units_if_dev_fraction_persists':cap*fpos,
             'illustrative_expected_one_sided_harm_half_width_if_all_units_eligible':Z(.95)*sd/math.sqrt(cap),
             'max_sd_for_90pct_power_at_zero_true_harm_and_all_units_eligible':.02*math.sqrt(cap)/(Z(.95)+Z(.90))}
        for sm in [.05,.10,.20]:
            for sh in [.03,.05,sd]:
                for mean_benefit,mean_harm in [(.05,0),(.07,0),(.08,0),(.08,.01),(.08,.02),(.10,-.01),(.08,h['point'])]:
                    result['power_sensitivity'].append(sensitivity(sm,sh,mean_benefit,mean_harm,fpos,fneg,unit))
    return result


def main():
    ranked={d:rank(d,rr) for d,rr in ids().items()}
    for d,data in ranked.items():write(d+'_candidate_ladder.json',data)
    write('power_feasibility.json',power())
    check={'mode':'offline fixed inputs only; no downloads, model calls, reserve trace or labels',
           'inputs_sha256':{k:digest(p) for k,p in INPUTS.items()},'reproduction_code_sha256':{n:digest(HERE/n) for n in ['formal_plan.py','check_admission.py','test_admission.py']},
           'outputs_sha256':{n:digest(HERE/n) for n in
                ['tool_candidate_ladder.json','coding_candidate_ladder.json','web_candidate_ladder.json','power_feasibility.json']}}
    write('planning_hashes.json',check)
    print(json.dumps({d:v['tranches']['30'] for d,v in ranked.items()},ensure_ascii=False))
if __name__=='__main__':main()
