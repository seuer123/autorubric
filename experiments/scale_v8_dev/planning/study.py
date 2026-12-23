"""Offline prospective design arithmetic from published, per-task paired differences."""
from __future__ import annotations
from collections import Counter
from itertools import combinations
from pathlib import Path
from statistics import NormalDist, mean, stdev
import hashlib
import json
import math
import random
import sys

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(EXP / 'scale_v7_dev/telecom_pilot'))
from freeze import coarse, groups, parse

def load(path):
    return json.loads(path.read_bytes())

def source(path):
    return load(EXP / path)

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def json_text(value):
    return json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n'

def zero_upper(n):
    return -math.expm1(math.log(.05) / n) if n else None

def coverage_chance(n, p, required):
    if n < required or p == 0:
        return 0.0
    if p == 1:
        return 1.0
    # Sum the binomial survival function, using log masses to avoid overflow.
    return sum(math.exp(math.lgamma(n+1)-math.lgamma(k+1)-math.lgamma(n-k+1)
                        + k*math.log(p)+(n-k)*math.log1p(-p))
               for k in range(required,n+1))

def count_for_coverage(p, target=149):
    if not p:
        return None
    n=target
    while coverage_chance(n,p,target)<.90:
        n+=1
    return n

def families(path, subset, key, group):
    return {r[key]:r[group] for r in source(path)[subset]}

def reserve_geometry():
    q=source('scale_v7_dev/telecom_pilot/queue.lock.json')
    audit=source('scale_v7_dev/telecom_pilot/reserve_status.json')
    seen=set(q['exposed_earlier_scope']) | {r['source_task'] for r in q['development']}
    reserve=set(q['held_out_metadata_only'])
    ids=sorted(seen | reserve)
    raw={k:set(parse(k)['components']) for k in ids}
    simple={k:set(map(coarse,v)) for k,v in raw.items()}
    edges=[(a,b) for a,b in combinations(ids,2)
           if simple[a]==simple[b] or 4*len(raw[a]&raw[b])>=3*len(raw[a]|raw[b])]
    components=[set(g) for g in groups(ids,edges)]
    clean=[g for g in components if not g&seen]
    assert set().union(*clean)==set(audit['separate_components'])
    def geometry(sizes):
        n=sum(sizes)
        m_eff=sum(s*s for s in sizes)/n
        return {'task_count':n,'groups':len(sizes),'sizes':sorted(sizes,reverse=True),
                'effective_tasks_under_assumed_icc':{str(r):n/(1+(m_eff-1)*r) for r in (0,.25,.5,1)},
                'equal_group_zero_upper':zero_upper(len(sizes))}
    return {'global_ids':len(ids),'global_components':len(components),
            'all_reserve':geometry([len(g&reserve) for g in components if g&reserve]),
            'disjoint_reserve':geometry([len(g) for g in clean]),
            'exposure_touched_reserve_groups':sum(bool(g&reserve and g&seen) for g in components)}

def read_strata():
    formal=families('formal_v1/tool/materials/role_index.json','tasks','task_alias','family')
    old=families('scale_v3_dev/next_cohort/split.lock.json','selection','task_id','family_id')
    new=families('scale_v6_dev/prospective/role_index.json','tasks','task_alias','family')
    telecom=families('scale_v7_dev/telecom_pilot/queue.lock.json','development','task_alias','family')
    formal_series=source('formal_v1/tool/analysis.json')['analyses']['consensus']
    old_series=source('scale_v6_dev/method/comparison.json')['analyses']['primary']
    new_series=source('scale_v6_dev/validation/comparison.json')['summaries']['consensus']
    tel_series=source('scale_v7_dev/telecom_validation/results.json')['results']
    strict=source('scale_v7_dev/telecom_validation/name_sensitivity/strict/results.json')['strata']
    return [('formal47',formal,formal_series,'route_evidence_vs_coverage',188),
            ('v6_old18',old,old_series,'reconcile_evidence_vs_coverage',72),
            ('v6_next12',new,new_series,'reconcile_evidence_vs_coverage',48),
            ('telecom12_primary',telecom,tel_series['primary_all'],'candidate_vs_coverage',48),
            ('telecom12_strict',telecom,strict['original_C_and_filtered_R'],'candidate_vs_coverage',48),
            ('telecom12_strict_R',telecom,strict['filtered_R'],'candidate_vs_coverage',24),
            ('telecom12_source',telecom,tel_series['source_checked_full_endpoints_only_all'],'candidate_vs_coverage',48),
            ('telecom12_source_R',telecom,tel_series['source_checked_full_endpoints_only_R'],'candidate_vs_coverage',24)]

def summary(vals, all_n):
    return {'eligible':len(vals),'eligible_fraction':len(vals)/all_n,
            'mean':mean(vals) if vals else None,'sd':stdev(vals) if len(vals)>1 else None,
            'histogram':{str(round(v,9)+0.0):n for v,n in sorted(Counter(vals).items())}}

def quantile(values,p):
    if not values:
        return None
    j=(len(values)-1)*p
    i=math.floor(j)
    return values[i]*(1-(j-i))+values[math.ceil(j)]*(j-i)

def sample_counts(freq,n,rng):
    """Multinomial by sequential conditionals. Both metrics share every draw."""
    mass=sum(freq)
    for f in freq[:-1]:
        x=rng.binomialvariate(n,f/mass)
        yield x
        n-=x
        mass-=f
    yield n

def replay(rows,groups_by_task,label,plan):
    params=plan['sampling_diagnostics']
    # Each row/block stores success-denominator, benefit sum, negative-denominator, harm sum.
    units={t:(int(g is not None),g or 0.,int(h is not None),h or 0.) for t,(g,h) in rows.items()}
    blocks=[tuple(sum(x) for x in zip(*(units[t] for t in sorted(units) if groups_by_task[t]==f)))
            for f in sorted(set(groups_by_task.values()))]
    def replicate(pop,n,tag):
        freq=Counter(pop)
        atoms=sorted(freq)
        weights=[freq[a] for a in atoms]
        rng=random.Random(f"{params['seed']}|{label}|{tag}|{n}")
        metrics=[[],[],[],[]]
        for _ in range(params['replicates']):
            counts=list(sample_counts(weights,n,rng))
            ng,sg,nh,sh=(sum(c*a[k] for c,a in zip(counts,atoms)) for k in range(4))
            metrics[0].append(ng)
            metrics[2].append(nh)
            if ng: metrics[1].append(sg/ng)
            if nh: metrics[3].append(sh/nh)
        out={}
        for k,arr in zip(('eligible_g','mean_g','eligible_h','mean_h'),metrics):
            arr.sort()
            out[k]={'defined':len(arr),'q025':quantile(arr,.025),'median':quantile(arr,.5),
                    'q95':quantile(arr,.95),'q975':quantile(arr,.975)}
        return out
    return {'task':{str(n):replicate(units.values(),n,'task') for n in params['N']},
            'family':{'sampled_blocks':len(blocks),'at_historical_group_count':replicate(blocks,len(blocks),'family')}}

def planning(g,h,plan):
    options=plan['planning_scenarios']
    normal=NormalDist()
    z90,z95,z975=map(normal.inv_cdf,(.90,.95,.975))
    out=[]
    for gain in options['g']:
        for harm in options['h']:
            for inflation in options['sd_multipliers']:
                # Exact zero variation in a small previous study does not identify population SD.
                h_assumptions=([('empirical_sd_multiplier',h['sd']*inflation)]
                               if h['sd'] else [('unobserved_sd_scenario',s*inflation) for s in (.10,.20)])
                for description,h_sd in h_assumptions:
                    target_se=min((gain-.05)/z90,gain/(z975+z90))
                    ng=(math.ceil((g['sd']*inflation/target_se)**2/g['eligible_fraction'])
                        if g['sd'] and g['eligible_fraction'] else None)
                    nh=(math.ceil((h_sd*(z95+z90)/(.02-harm))**2/h['eligible_fraction'])
                        if h['eligible_fraction'] else None)
                    out.append({'assumed_gain':gain,'assumed_harm':harm,'sd_multiplier':inflation,
                                'assumed_harm_sd':h_sd,'harm_sd_source':description,
                                'N_gain':ng,'N_harm':nh,'N_joint_normal':max(ng,nh) if ng and nh else None})
    return out

def main():
    plan=load(HERE/'plan.json')
    assert digest(HERE/'plan.json')==load(HERE/'plan.lock.json')['plan_sha256']
    for name,h in plan['inputs'].items():
        assert digest(EXP/name)==h,name
    study={}
    for label,fam,record,contrast,intended in read_strata():
        diff=record.get('contrasts',record.get('paired'))[contrast]
        g=diff['miss_reduction']['task_differences']
        h=diff['extra_false_penalty']['task_differences']
        assert (set(g)|set(h)) <= set(fam)
        counts=(record['arms']['coverage']['counts'] if 'arms' in record else record['arm_counts']['coverage'])
        assert counts['cells']==sum(counts[k] for k in ('positives','nonviolations','reference_unknown','reference_missing'))
        gs=summary(list(g.values()),len(fam)); hs=summary(list(h.values()),len(fam))
        rows={t:(g.get(t),h.get(t)) for t in sorted(fam)}
        coverage=record.get('arms',{}).get('coverage',{}).get('task_macro',{}).get('miss_rate')
        study[label]={'tasks':len(fam),'families':len(set(fam.values())),
                      'eligible_g_families':len({fam[t] for t in g}),'eligible_h_families':len({fam[t] for t in h}),
                      'original_grid':intended,'present_in_reference_stratum':counts['cells'],
                      'positive_cells':counts['positives'],'known_negative_cells':counts['nonviolations'],
                      'unknown_or_missing_in_stratum':counts['reference_unknown']+counts['reference_missing'],
                      'outside_stratum':intended-counts['cells'],
                      'unknown_fraction_in_stratum':(counts['reference_unknown']+counts['reference_missing'])/counts['cells'],
                      'unresolved_or_excluded_fraction_of_original':1-(counts['positives']+counts['nonviolations'])/intended,
                      'both_eligible_tasks':len(set(g)&set(h)),
                      'coverage_misses_cells':counts['misses'],'coverage_macro_miss_rate_if_reported':coverage,
                      'gain':gs,'harm':hs,'empirical_task_and_family_replay':replay(rows,fam,label,plan),
                      'zero_harm_branch':{'N_expected_149_h_eligible':math.ceil(149/hs['eligible_fraction']) if h else None,
                                          'N_for_90pct_chance_149_h_eligible':count_for_coverage(hs['eligible_fraction']),
                                          'upper_if_all_observed_h_zero':zero_upper(len(h))},
                      'power_scenarios':planning(gs,hs,plan)}
    geometry=reserve_geometry()
    return {'plan_sha256':digest(HERE/'plan.json'),'published_scenarios':study,'metadata_geometry':geometry,
            'zero_positive_harm_upper_by_independent_eligible_units':{str(n):zero_upper(n) for n in (2,38,43,47,69,87,93,96,148,149,200)},
            'heldout_sources':{'retail':{'nominal':38,'historical_families':2},
                               'telecom':{'nominal':96,'strict_subset':69,'strict_components':geometry['disjoint_reserve']['groups']},
                               'bank':{'structural_count_with_4_supports_2_queries':93,'at_least_screened':6,
                                       'in_that_development':4,'at_most_unscreened_on_that_single_queue':87,
                                       'full_8S2Q_or_policy_equivalence_verified':False}},
            'formal_gate':plan['formal_gate']}
if __name__=='__main__':
    data=main()
    if '--verify' in sys.argv:
        assert (HERE/'results.json').read_text()==json_text(data)
    else:
        (HERE/'results.json').write_text(json_text(data))
