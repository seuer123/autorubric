"""Join the locked 12-task forecast, consensus and source certificates. No model calls."""
from collections import Counter
import importlib.util
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
DEV = HERE.parent
EXP = DEV.parent
REPO = EXP.parent
COHORT = DEV / 'prospective'
SOURCE = DEV / 'validation_source_audit'
READ = COHORT / 'reference_study'
TOOL = EXP / 'formal_v1/tool'
sys.path.insert(0, str(EXP/'scale_v3_dev'))
from compare import check_lock, evaluate, load, save, sha


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    instance = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(instance)
    return instance


formal = module('fixed_task_uncertainty', TOOL/'analyze.py')
sensitivity = module('fixed_missing_bounds', TOOL/'missing_sensitivity.py')


def keyed(rows, domain, key):
    result = {key(row):row for row in rows}
    if len(result) != len(rows) or result.keys() != domain:
        raise ValueError('Missing, repeated or unexpected planned position')
    return result


def analyze():
    binding = {
        DEV/'protocol.lock.json':DEV, DEV/'method/method.lock.json':REPO, COHORT/'materials.lock.json':COHORT,
        COHORT/'reference_protocol.lock.json':REPO, SOURCE/'delivery.lock.json':SOURCE,
        **{HERE/(s+'.lock.json'):REPO for s in ('design','generation','evaluation_inputs','predictions')},
        **{READ/(s+'.lock.json'):REPO for s in ('inputs','first_readings','reference')}
    }
    for lock, base in binding.items():
        check_lock(lock, base)
    plan = load(DEV/'protocol.json')
    arms, pairs = plan['arms'], plan['comparisons']
    cand, baseline = pairs[0]
    roles = load(COHORT/'role_index.json')['tasks']
    family = {r['task_alias']:r['family'] for r in roles}
    domain = {r['task_alias']:r['domain'] for r in roles}
    grid = {(r['task_alias'], q['blind_query_alias'], ep) for r in roles for q in r['reference'] for ep in ('C','R')}
    assert len(family)==12 and len(grid)==48
    def position(row):
        return row['task'],row['query'],row['endpoint']
    reference = keyed(load(READ/'labels.json')['rows'],grid,position)
    certificates = keyed(load(SOURCE/'endpoint_states.json')['rows'],grid,position)
    state = {k:r['state'] for k,r in reference.items()}
    pred = keyed(load(HERE/'predictions.json')['rows'],{(k,a) for k in grid for a in arms},
                 lambda row:(position(row),row['arm']))
    def forecast(k,a):
        return pred[k,a]['state']
    datasets = {'consensus':state}
    for ep in ('C','R'):
        datasets[ep] = {k:v for k,v in state.items() if k[2]==ep}
    for service in sorted(set(domain.values())):
        datasets[service] = {k:v for k,v in state.items() if domain[k[0]]==service}
    for read in ('first','second'):
        datasets['reader_'+read] = {k:r['reader_states'].get(read) for k,r in reference.items()}
    certified = {k:r['state'] for k,r in certificates.items() if r['state'] is not None}
    if certified:
        datasets['source_certified'] = certified
    complete = set(family)-{k[0] for k in grid if any(forecast(k,a) is None for a in (cand,baseline))}
    if complete:
        datasets['complete_paired_tasks'] = {k:v for k,v in state.items() if k[0] in complete}
    summaries = {name:evaluate(pred,refs,arms,pairs,'v6-prospective-'+name) for name,refs in datasets.items()}
    primary = cand+'_vs_'+baseline
    main = summaries['consensus']['contrasts'][primary]
    estimates = {m:formal.uncertainty(v['task_differences'],family,m=='extra_false_penalty') for m,v in main.items()}
    records = [(k,v,forecast(k,cand),forecast(k,baseline)) for k,v in state.items()]
    bounds = {m:sensitivity.bounds(records,m) for m in ('miss','false')}
    changes = [dict(task=k[0],query=k[1],endpoint=k[2],reference=v,candidate=a,coverage=b,source_state=certified.get(k))
               for k,v,a,b in sorted(records) if a!=b]
    actual_wins = {k[0] for k,v,a,b in records if v==certified.get(k)=='violated' and a=='violated'
                   and b is not None and b!='violated'}
    direct = summaries['consensus']['contrasts'][cand+'_vs_reconcile_direct']['miss_reduction']['point']
    paired = summaries.get('complete_paired_tasks',{}).get('contrasts',{}).get(primary,{}).get('miss_reduction',{}).get('point')
    miss, false = main['miss_reduction']['point'], main['extra_false_penalty']['point']
    gates = {'fresh_macro_miss_at_least_five_points':None if miss is None else miss>=.05,
             'fresh_extra_false_within_two_points':None if false is None else false<=.02,
             'positive_over_same_pair_direct':None if direct is None else direct>0,
             'two_distinct_source_verified_gain_tasks':len(actual_wins)>=2,
             'complete_case_gain_positive':None if paired is None else paired>0}
    selection = load(HERE/'selection.json')
    assert set(selection)==set(family)
    result = dict(summaries=summaries,uncertainty=estimates,missing_bounds=bounds,complete_paired_tasks=len(complete),
        gates=gates,development_promotion=all(v is True for v in gates.values()),verified_win_tasks=sorted(actual_wins),
        reference_counts=dict(Counter(state.values())),reference_resolution=dict(Counter(r['resolution'] for r in reference.values())),
        source_agreement=dict(Counter(str((v,state[k])) for k,v in certified.items())),changed_cells=changes,
        source_known_counts=dict(Counter(certified.values())),selection_changed=sum(s['selected']!=s['coverage'] for s in selection.values()),
        index_available=sum(s['indexed'] for s in selection.values()),
        files={str(path.relative_to(REPO)):sha(path) for path in [*binding, Path(__file__).resolve(),TOOL/'analyze.py',
            TOOL/'missing_sensitivity.py',EXP/'scale_v3_dev/compare.py',EXP/'scale_v1/paired_analysis.py']})
    save(HERE/'comparison.json',result)
    save(HERE/'comparison.lock.json',{'files':{str(path.relative_to(REPO)):sha(path) for path in
         [HERE/'comparison.json', *[REPO/p for p in result['files']]]}})
    print('Verified 192 forecasts, 48 consensus positions and 48 independent source-audit positions.')


if __name__=='__main__':
    analyze()
