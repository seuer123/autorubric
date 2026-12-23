"""Plan the next tool study without opening any of the 38 quarantined tasks."""
from collections import defaultdict
from math import ceil, log
from pathlib import Path
from statistics import mean, stdev
import sys

HERE=Path(__file__).resolve().parent
EXP=HERE.parent
sys.path[:0]=[str(EXP/'scale_v2_dev/formal_planning'),str(EXP/'scale_v1')]
from formal_plan import sensitivity
from study_io import load,save,sha


def design(contrast,families,unit):
    stats={}
    total=len(families) if unit=='task' else len(set(families.values()))
    for metric,values in contrast.items():
        groups=defaultdict(list)
        for task,value in values['task_differences'].items():
            groups[task if unit=='task' else families[task]].append(value)
        units=[mean(x) for x in groups.values()]
        stats[metric]=dict(eligible=len(units),mean=mean(units) if units else None,
                           sd=stdev(units) if len(units)>1 else None)
    pos,neg=stats['miss_reduction'],stats['extra_false_penalty']
    scenarios=[]
    for name,gain,harm in [('8pp benefit and zero extra harm',.08,0.),('observed development means',pos['mean'],neg['mean'])]:
        if None in (gain,harm,pos['sd'],neg['sd']) or not pos['sd'] or not neg['sd']:
            estimate=dict(status='finite pilot did not identify both population variances')
        else:
            estimate=sensitivity(pos['sd'],neg['sd'],gain,harm,pos['eligible']/total,neg['eligible']/total,unit)
        scenarios.append(dict(assumption=name,estimate=estimate))
    return dict(total=total,paired=stats,scenarios=scenarios)


def main():
    old=HERE/'method/comparison.json'
    new=HERE/'validation/comparison.json'
    old_split=EXP/'scale_v3_dev/next_cohort/split.lock.json'
    new_split=HERE/'prospective/role_index.json'
    scopes=[('old18',load(old)['analyses']['primary'],{r['task_id']:r['family_id'] for r in load(old_split)['selection']}),
            ('new12',load(new)['summaries']['consensus'],{r['task_alias']:r['family'] for r in load(new_split)['tasks']})]
    output={label:{u:design(data['contrasts']['reconcile_evidence_vs_coverage'],families,u)
                   for u in ('task','family')} for label,data,families in scopes}
    save(HERE/'precision.json',dict(development_only=output,
        if_all_paired_harm_differences_zero=dict(one_sided95_upper_positive_difference_probability_for_38=1-.05**(1/38),
             independent_eligible_units_needed_for_two_percent=ceil(log(.05)/log(.98)),
             scope='Conservative distribution-free bound on mean harm through P(D>0) for a bounded paired difference in [-1,1], assuming independent eligible units with no positive differences observed. With heterogeneous signed differences the actual paired interval can differ. The 38 remaining original tasks share two retail families.'),
        notes='The two cohorts remain separate. Normal approximations are scenarios, not evidence of power or forecasts of performance on the next cohort. No count of telecom, bank, code or web tasks is added as if they supplied a valid independent reference for the original tool endpoints.',
        sources={str(p.relative_to(EXP.parent)):sha(p) for p in [Path(__file__).resolve(),old,new,old_split,new_split,
                                                                 EXP/'scale_v2_dev/formal_planning/formal_plan.py']}))


if __name__=='__main__':
    main()
