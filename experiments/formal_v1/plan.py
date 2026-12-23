"""Size the tool holdout using sealed development statistics and source-only availability."""
from collections import defaultdict
from pathlib import Path
from statistics import mean, stdev
import sys

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
sys.path[:0] = [str(EXP/'scale_v1'), str(EXP/'scale_v2_dev/formal_planning')]
from study_io import load, save, sha
from formal_plan import sensitivity

def main():
    fixed = EXP/'scale_v4/holdout_capacity.json'
    development = EXP/'scale_v4/tool_comparison.json'
    legacy = EXP/'scale_v3_dev/next_cohort/formal_sensitivity.json'
    family_file = EXP/'scale_v3_dev/next_cohort/split.lock.json'
    held = load(fixed)
    f = {r['task_id']:r['family_id'] for r in load(family_file)['selection']}
    comp = load(development)['by_subset']['all_both']['contrasts']['grounded_boundary_vs_coverage']
    results = {}
    for unit in ('task','family'):
        strata = {t:(t if unit=='task' else g) for t,g in f.items()}
        stat = {}
        for metric, v in comp.items():
            groups = defaultdict(list)
            for t,d in v['task_differences'].items():
                groups[strata[t]].append(d)
            vals = [mean(r) for r in groups.values()]
            stat[metric] = {'eligible_units':len(vals),'unit_count':len(set(strata.values())),
                            'mean':mean(vals),'sd':stdev(vals),'eligible_fraction':len(vals)/len(set(strata.values()))}
        pos = stat['miss_reduction']
        neg = stat['extra_false_penalty']
        scenarios = {}
        for name, gap, harm in [('observed_development_means',pos['mean'],neg['mean']),
                                ('eight_pp_no_harm_assumption',.08,0.)]:
            scenarios[name] = sensitivity(pos['sd'],neg['sd'],gap,harm,pos['eligible_fraction'],neg['eligible_fraction'],unit)
        results[unit] = {'statistics':stat,'scenarios':scenarios}
    eligible = [r for r in held['rows'] if r['supports_eight_plus_two']]
    save(HERE/'sample_design.json', {'domain':'tool','primary_unit':'task',
        'design':'Census of all structurally eligible IDs in a source-fixed, new-family lookup frame; fixed because precision cannot be guaranteed from the pilot. All admitted task and family outcomes are reported, even if underpowered.',
        'ordered_ids':[r['task_id'] for r in eligible], 'target_tasks':len(eligible),'target_families':len({r['family'] for r in eligible}),
        'source_limits':{'code':'First 30 reserved ordinary issues; 26 with 4+2 complete. Audit distinct-patch and nonempty patch stratum separately.',
                         'web':'First 10 untouched official templates with 3+1. Report source scope, query independence, context and strict start-tree strata.'},
        'v4_development_scenarios':results,'alternative_pilot_scenarios':str(legacy.relative_to(EXP)),
        'caution':'V4 and V3 estimate variation on older generators and seen families, not formal power for the new indexed selector. A source census is not a precision guarantee. 90 across domains is a planning estimate.',
        'inputs':{str(p.relative_to(EXP)):sha(p) for p in [fixed,development,legacy,family_file,Path(__file__)]}})
    print('Reserved',len(eligible),'tasks; 8-point gain/no harm would require',
          {k:v['scenarios']['eight_pp_no_harm_assumption']['required_total_units'] for k,v in results.items()})

if __name__=='__main__':
    main()
