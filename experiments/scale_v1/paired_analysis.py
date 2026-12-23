"""Task-paired, fixed-denominator analysis. Import analyze(rows, seed); no I/O."""
import collections
import hashlib
import math
import random
import statistics

ARMS = ('random', 'coverage', 'contrast_direct', 'contrast_scoped')
KNOWN = {'satisfied', 'violated', 'not_applicable'}
VALID = KNOWN | {'unknown'}
BOOTSTRAPS = 5000


def normalize(value):
    if value is None or value == 'missing':
        return None
    if value not in VALID:
        raise ValueError('Unexpected state: '+str(value))
    return value


def rate(numerator, denominator):
    return numerator / denominator if denominator else None


def mean_available(numbers):
    valid = [x for x in numbers if x is not None]
    return statistics.mean(valid) if valid else None


def counts(cells):
    # (prediction, reference); include missing predictions in all fixed denominators.
    positive = sum(ref=='violated' for _,ref in cells)
    negative = sum(ref in {'satisfied','not_applicable'} for _,ref in cells)
    n=len(cells)
    misses = sum(ref=='violated' and pred!='violated' for pred,ref in cells)
    penalty = sum(ref in {'satisfied','not_applicable'} and pred=='violated' for pred,ref in cells)
    missing = sum(pred is None for pred,_ in cells)
    abstain = sum(pred=='unknown' for pred,_ in cells)
    return {'cells':n,'positives':positive,'nonviolations':negative,'misses':misses,'false_penalties':penalty,
            'known_reference_exact':sum(pred==ref and ref in KNOWN for pred,ref in cells),
            'reference_unknown':sum(ref=='unknown' for _,ref in cells),'reference_missing':sum(ref is None for _,ref in cells),
            'predicted_na':sum(pred=='not_applicable' for pred,_ in cells),'predicted_unknown':abstain,'predicted_missing':missing,
            'completed':n-missing}


def rates(c):
    return {'miss_rate':rate(c['misses'],c['positives']),'false_penalty_rate':rate(c['false_penalties'],c['nonviolations']),
            'abstention_rate':rate(c['predicted_unknown'],c['cells']),'na_rate':rate(c['predicted_na'],c['cells']),
            'completion_rate':rate(c['completed'],c['cells']),
            'known_reference_agreement':rate(c['known_reference_exact'],c['positives']+c['nonviolations'])}


def percent_rank(sorted_values, probability):
    rank=probability*(len(sorted_values)-1)
    lower=math.floor(rank)
    upper=math.ceil(rank)
    return sorted_values[lower]+(rank-lower)*(sorted_values[upper]-sorted_values[lower])


def sample_sizes(differences, task_count, deltas):
    n=len(differences)
    fraction=rate(n,task_count)
    result={'effective_tasks':n,'planned_tasks':task_count,'observed_eligible_fraction':fraction,
            'paired_sample_variance':statistics.variance(differences) if n>=2 else None,'estimates':[]}
    if n<2:
        return {**result,'status':'inestimable_fewer_than_two_eligible_tasks'}
    if max(differences)==min(differences):
        return {**result,'status':'inestimable_all_differences_zero' if differences[0]==0 else 'inestimable_constant_differences'}
    for delta in deltas:
        for power in (0.8,0.9):
            z=statistics.NormalDist().inv_cdf(0.975)+statistics.NormalDist().inv_cdf(power)
            required=max(2,math.ceil(z*z*result['paired_sample_variance']/(delta*delta)))
            result['estimates'].append({'target_absolute_gap':delta,'power':power,'eligible_tasks_needed':required,
                                        'total_tasks_at_observed_eligibility':math.ceil(required/fraction)})
    return {**result,'status':'estimated_from_development_variance'}


def paired_delta(left, right, metric, direction, seed, deltas):
    task_names=sorted(left)
    diffs=[direction*(left[t][metric]-right[t][metric]) for t in task_names
           if left[t][metric] is not None and right[t][metric] is not None]
    m=len(diffs)
    result={'point':mean_available(diffs),'paired_tasks':m,'no_denominator_tasks':len(task_names)-m,
            'task_differences':{t:direction*(left[t][metric]-right[t][metric]) for t in task_names
                                if left[t][metric] is not None and right[t][metric] is not None},
            'interval95':None,'bootstrap_replicates':0,'power_sensitivity':sample_sizes(diffs,len(task_names),deltas)}
    if m<2:
        return result
    if len(set(diffs))==1:
        result['interval95']=[diffs[0],diffs[0]]
        result['interval_note']='Degenerate empirical bootstrap; no claim of population equivalence.'
        return result
    rng=random.Random(hashlib.sha256(seed.encode()).digest())
    means=sorted(sum(rng.choices(diffs,k=m))/m for _ in range(BOOTSTRAPS))
    result.update(interval95=[percent_rank(means,0.025),percent_rank(means,0.975)],bootstrap_replicates=BOOTSTRAPS)
    return result


def evaluate(keys, records, scope, seed):
    # Keep per-task counts, including tasks without any denominator for one or both metrics.
    per_arm={}; summaries={}
    for arm in ARMS:
        inputs=collections.defaultdict(list)
        for key in keys:
            ref,states=records[key]
            inputs[key[1]].append((states.get(arm),ref))
        by_task={t:counts(v) for t,v in sorted(inputs.items())}
        task_rates={t:rates(v) for t,v in by_task.items()}
        per_arm[arm]=task_rates
        sums={k:sum(v[k] for v in by_task.values()) for k in next(iter(by_task.values()))}
        macro={k:mean_available(v[k] for v in task_rates.values()) for k in next(iter(task_rates.values()))}
        summaries[arm]={'counts':sums,'task_macro':macro,'cell_weighted_descriptive':rates(sums),
                        'per_task':{t:{**v,**task_rates[t]} for t,v in by_task.items()}}
    first=summaries[ARMS[0]]['per_task']
    eligible_pos=sum(bool(v['positives']) for v in first.values())
    eligible_neg=sum(bool(v['nonviolations']) for v in first.values())
    def baseline_key(name):
        x=summaries[name]['task_macro']
        return (math.inf if x['miss_rate'] is None else x['miss_rate'],
                math.inf if x['false_penalty_rate'] is None else x['false_penalty_rate'],name!='coverage')
    chosen=min(('coverage','random'),key=baseline_key)
    comparisons={}
    pairs=[(x,y) for x in ('contrast_direct','contrast_scoped') for y in ('coverage','random')]
    pairs.append(('contrast_scoped','contrast_direct'))
    for method,comparator in pairs:
        entries={}
        for metric,sign,title,delta in [
                ('miss_rate',-1,'miss_reduction',[0.03,0.05,0.08]),
                ('false_penalty_rate',1,'false_penalty_increase',[0.01,0.02,0.04])]:
            entries[title]=paired_delta(per_arm[method],per_arm[comparator],metric,sign,
                                        str(seed)+'|'+scope+'|'+metric,delta)
        comparisons[method+'_vs_'+comparator]=entries
    return {'base_cells':len(keys),'planned_tasks':len(first),'positive_denominator_tasks':eligible_pos,
            'zero_positive_denominator_tasks':len(first)-eligible_pos,'negative_denominator_tasks':eligible_neg,
            'zero_negative_denominator_tasks':len(first)-eligible_neg,'arms':summaries,
            'development_selected_baseline':chosen,'has_primary_positive_denominator':bool(eligible_pos),'comparisons':comparisons}


def analyze(rows, seed):
    """Return JSON-serializable descriptive and paired results for an aligned, preplanned grid.

    One base cell is (domain, task, query, endpoint). Omitted arm rows in a represented cell
    become missing predictions. Entirely absent base cells cannot be inferred by this API;
    the caller must materialize the registered grid, including rows with missing reference.
    """
    cells={}
    for r in rows:
        key=tuple(r[k] for k in ('domain','task','query','endpoint'))
        if any(not isinstance(x,str) or not x.strip() for x in key):
            raise ValueError('Base cell identifiers must be non-empty strings')
        arm=r['arm']
        if arm not in ARMS:
            raise ValueError('Unexpected arm: '+str(arm))
        ref=normalize(r['reference'])
        prior,states=cells.setdefault(key,(ref,{}))
        if prior!=ref:
            raise ValueError('Conflicting references for base cell '+str(key))
        if arm in states:
            raise ValueError('Repeated prediction for same arm and base cell '+str(key))
        states[arm]=normalize(r['state'])
    grouped=collections.defaultdict(list); primary=[]
    for key in sorted(cells):
        grouped[(key[0],key[3])].append(key)
        if key[0].lower()=='tool' and key[3].upper() in {'C','R'}:
            primary.append(key)
    domains={}
    for (domain,endpoint),keys in grouped.items():
        domains.setdefault(domain,{})[endpoint]=evaluate(keys,cells,domain+'|'+endpoint,seed)
    primary_result=evaluate(primary,cells,'primary_tool_C_R',seed) if primary else None
    return {'domains':domains,'primary_tool_CR':primary_result,
            'selected_primary_baseline':primary_result['development_selected_baseline'] if primary_result else None,
            'method':{'rates':'Task macro denominators are specific to each metric. Pool C and R cells inside each tool task first. Reference unknown and missing do not enter positive/negative denominators. For a positive reference every prediction except violated is a miss.',
                      'baseline':'On development choose random or coverage by lower task-macro miss, then lower false-penalty, then coverage. Primary scientific choice uses combined tool C/R. Other scopes show descriptive local selections.',
                      'differences':'Miss reduction = comparator minus method. False-penalty increase = method minus comparator. Values are proportions; 0.05 is 5 percentage points.',
                      'intervals':'Two-sided empirical percentile interval, resampling paired eligible tasks with replacement. 5,000 replicates; constant differences give an exact degenerate empirical interval; one task has no estimable interval. No confirmatory inference from selection or multiple exploratory comparisons.',
                      'size':'Normal approximation for an absolute paired task-level gap, two-sided alpha .05, 80% and 90% power; inflate by observed eligible fraction. False-penalty sensitivity can represent a planned gap to a noninferiority margin. Separate marginal designs do not guarantee joint power, and no formula here certifies a formal sample size.',
                      'incomplete':'Completion includes all four emitted states. Predicted unknown is abstention; absent prediction is separate. Unobserved whole cells must be supplied by caller against registered grid.'}}
