"""Rebuild the three-domain development comparison after all predictions are locked."""
from collections import Counter
from pathlib import Path
import argparse
import math
import statistics

from cost_report import measured
from paired_analysis import analyze, paired_delta
from study_io import ARMS, BASE, load, save, sha, task_ids, validate_lock

DOMAINS = ('tool', 'coding', 'web')
SEED = 'scale-v1-development-paired'


def rows_from(path):
    obj = load(path)
    return obj['rows'] if isinstance(obj, dict) else obj


def ref_key(row):
    return row['task_id'], row['trajectory_id'], row['endpoint']


def cell_key(row):
    return row['task'], row['query'], row['endpoint']

def reference_map(domain, folder):
    prediction_digest = sha(folder/'predictions.lock.json')
    if domain=='web':
        source=load(folder/'official_reference_results.json')
        if source['predictions_lock_sha256']!=prediction_digest:
            raise ValueError('Web labels bound to different predictions')
        return {(q['task'],q['query'],ep):v for q in source['queries'] for ep,v in q['states'].items()}
    if domain=='coding':
        target=BASE/'coding/unsealed'/prediction_digest
        source=load(target/'results.json')
        if source['prediction_lock_sha256']!=prediction_digest:
            raise ValueError('Official code verdicts bound to different predictions')
        return {(q['task'],q['query'],'function'):q['state'] for q in source['records']}
    provenance=load(folder/'prediction_provenance.json')
    if (provenance['prediction_lock_sha256']!=prediction_digest or
        provenance['adapter_sha256']!=sha(BASE/'tool/score_adapter.py') or
        provenance['scoring_adapter_manifest_sha256']!=sha(folder/'scoring_adapter_manifest.json')):
        raise ValueError('Tool model-input adapter provenance mismatch')
    return {ref_key(row):row['state'] for row in rows_from(BASE/'tool/reference/labels.json')}


def verified_rows(domain):
    folder = BASE/'runs'/domain
    for filename in ('generation.lock.json','predictions.lock.json'):
        validate_lock(folder/filename)
    by_cell = {(cell_key(r),r['arm']):r['state'] for r in rows_from(folder/'predictions.json')}
    rows = rows_from(BASE/domain/'analytical_rows.json')
    if len(rows) != {'tool':160, 'coding':80, 'web':80}[domain]:
        raise ValueError('Unexpected number of rows in ' + domain)
    if len(by_cell) != len(rows) or any(r['domain'] != domain for r in rows):
        raise ValueError('Locked grid/domain mismatch')
    aligned = {(cell_key(r),r['arm']):r['state'] for r in rows}
    if aligned != by_cell or {r['task'] for r in rows} != set(task_ids(domain)):
        raise ValueError('Joined predictions differ from frozen scoring')
    references = reference_map(domain,folder)
    if set(references)!={cell_key(r) for r in rows} or any(r['reference']!=references[cell_key(r)] for r in rows):
        raise ValueError('Joined references differ from independent archived decisions')
    return rows


def selection(domain):
    counts = Counter()
    if domain=='coding':
        model_ids = {(task['task_id'],t['id']):t['source_model_label']
            for task in load(BASE/domain/'acquisition_audit.json') for t in task['trajectories']}
    else:
        manifest = 'sample_manifest.json' if domain=='tool' else 'source_manifest.json'
        model_ids = {(r['task_id'],r['trajectory_id']):r['model'] for r in load(BASE/domain/manifest)}
    for task in task_ids(domain):
        saved = load(BASE/'runs'/domain/'selection'/(task+'.json'))
        for method in ('random','coverage','contrast'):
            counts[method+'_two_source_models'] += len({model_ids[task,i] for i in saved[method]})==2
        for method, other in [('coverage','random'),('contrast','random'),('contrast','coverage')]:
            counts[method+'_differs_from_'+other] += set(saved[method]) != set(saved[other])
        counts['tasks'] += 1
        counts['candidate_executions'] += len(saved['features'])
        counts['feasible_pairs'] += len(saved['pairs'])
    return counts


def second_reading(rows):
    path = BASE/'tool/reference/second_reading/labels.json'
    first = {ref_key(r):r['state'] for r in rows_from(BASE/'tool/reference/labels.json')}
    second = {ref_key(r):r['state'] for r in rows_from(path)}
    if len(first) != 40 or set(first) != set(second):
        raise ValueError('Unaligned independent reference readings')
    matrix = Counter((first[k],second[k]) for k in first)
    matches = [k for k in first if first[k] == second[k]]
    endpoint_agreement = {}
    for endpoint in ('C','R'):
        grid = [k for k in first if k[2] == endpoint]
        endpoint_agreement[endpoint] = {'base_cells':len(grid),'exact':sum(first[k]==second[k] for k in grid),
            'violation_binary_agree':sum((first[k]=='violated')==(second[k]=='violated') for k in grid
                 if 'unknown' not in (first[k],second[k])),
            'both_decidable':sum('unknown' not in (first[k],second[k]) for k in grid)}
    revised = [dict(r, reference=second[cell_key(r)]) for r in rows]
    reproducible = [dict(r, reference=first[cell_key(r)] if cell_key(r) in matches else 'unknown') for r in rows]
    return {'independent_reading_sha256':sha(path),'agreement_cells':len(matches),'total_cells':len(first),
            'endpoint_agreement':endpoint_agreement,
            'cross_tab':[{'first':a,'second':b,'count':n} for (a,b),n in sorted(matrix.items())],
            'disagreements':[{'task':k[0],'query':k[1],'endpoint':k[2],'first':first[k],'second':second[k]}
                             for k in sorted(first) if k not in matches],
            'second_only_sensitivity':analyze(revised, SEED)['primary_tool_CR'],
            'agreed_readings_sensitivity':analyze(reproducible, SEED)['primary_tool_CR']}

def family_sensitivity(primary):
    families = {r['task_id']:r['family_id'] for r in load(BASE/'tool/family_registry.json')['tasks']}
    grouped = {}
    for arm, report in primary['arms'].items():
        groups = {}
        for task, data in report['per_task'].items():
            groups.setdefault(families[task],[]).append(data)
        grouped[arm] = {}
        for family, tasks in groups.items():
            grouped[arm][family] = {}
            for metric in ('miss_rate','false_penalty_rate'):
                rates = [t[metric] for t in tasks if t[metric] is not None]
                grouped[arm][family][metric] = statistics.mean(rates) if rates else None
    baseline=primary['development_selected_baseline']
    method, control=grouped['contrast_scoped'], grouped[baseline]
    return {'registered_task_baseline':baseline,'families':len(method),
            'interpretation':'Exploratory family-macro sensitivity. Within each cluster average eligible task rates; resample eligible families. Source family assignments are heuristic.',
            'miss_reduction':paired_delta(method,control,'miss_rate',-1,SEED+'|family|miss',[.05]),
            'false_penalty_increase':paired_delta(method,control,'false_penalty_rate',1,SEED+'|family|false',[.02])}

def planning_scenarios(primary):
    eligible=primary['positive_denominator_tasks']/primary['planned_tasks']
    estimates=[]
    for sd in (0.10,0.20,0.30):
        for power in (.8,.9):
            z=statistics.NormalDist().inv_cdf(.975)+statistics.NormalDist().inv_cdf(power)
            needed=math.ceil((z*sd/.05)**2)
            estimates.append({'assumed_paired_task_sd':sd,'assumed_effect':.05,'power':power,
                'eligible_independent_tasks':needed,'total_at_development_eligible_fraction':math.ceil(needed/eligible) if eligible else None})
    return {'scope':'Illustrative independent-task, normal-approximation scenarios; the assumed standard deviations are not pilot estimates. Excludes family dependence, uncertain gold, and joint false-penalty constraints.',
            'observed_eligible_fraction':eligible,'scenarios':estimates}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--with-second-reading', action='store_true')
    args = parser.parse_args()
    all_rows = {domain:verified_rows(domain) for domain in DOMAINS}
    result = analyze([r for domain in DOMAINS for r in all_rows[domain]], SEED)
    result['primary_family_sensitivity'] = family_sensitivity(result['primary_tool_CR'])
    result['planning_scenarios'] = planning_scenarios(result['primary_tool_CR'])
    result['selection'] = {domain:selection(domain) for domain in DOMAINS}
    profile=load(BASE/'runs/selection_profile.json')
    replay={ (r['domain'],r['task']):r for r in profile['rows']}
    if set(replay)!={(d,t) for d in DOMAINS for t in task_ids(d)}:
        raise ValueError('Selector profile is incomplete')
    result['selection_replay_ms']={d:sum(replay[d,t]['median_cpu_ms'] for t in task_ids(d)) for d in DOMAINS}
    result['input_sha256'] = {domain:{name:sha(BASE/name) for name in
        (domain+'/analytical_rows.json','runs/'+domain+'/generation.lock.json','runs/'+domain+'/predictions.lock.json')}
        for domain in DOMAINS}
    repo=BASE.parents[1]
    result['reproduction_source_sha256']={str(f.relative_to(repo)):sha(f) for f in
        [Path(__file__).resolve(),BASE/'paired_analysis.py',BASE/'cost_report.py',BASE/'selection_profile.py',
         BASE/'runs/selection_profile.json',BASE/'tool/reference/reader_agreement.json',
         BASE/'tool/family_registry.json',BASE/'web/template_audit.json',repo/'lab/coding_method.py']}
    result['usage'] = {}
    for domain in DOMAINS:
        usage = measured(domain)
        save(BASE/'runs'/domain/'usage.json',usage)
        result['usage'][domain] = usage
    grades = {ref_key(r):r['verification_grade'] for r in rows_from(BASE/'tool/reference/verifiability.json')}
    if len(grades) != 40 or set(grades) != {cell_key(r) for r in all_rows['tool']}:
        raise ValueError('Reference tiers do not match the frozen tool cases')
    result['tool_evidence_strata'] = {}
    for grade in sorted(set(grades.values())):
        stratum = [r for r in all_rows['tool'] if grades[cell_key(r)]==grade]
        result['tool_evidence_strata'][grade] = analyze(stratum, SEED)['primary_tool_CR']
    if args.with_second_reading:
        result['reference_reliability'] = second_reading(all_rows['tool'])
    name = 'development_with_reference_recheck.json' if args.with_second_reading else 'development.json'
    path = BASE/'runs'/name
    save(path, result)
    print(path, sha(path))


if __name__ == '__main__':
    main()
