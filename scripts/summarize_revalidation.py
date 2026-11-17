"""Recompute the development study from saved Codex outputs, without a model."""
import collections
import itertools
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.revalidation_jobs import BASE, load, save, out, task_dir, expanded_predictions
from lab.revalidation import STATES, validate_rubric

ARMS = ['M', 'F', 'R', 'L', 'G']


def rates(cells):
    total = len(cells)
    known = [r for r in cells if r['reference'] != 'unknown']
    violations = [r for r in cells if r['reference'] == 'violated']
    negatives = [r for r in cells if r['reference'] in ('satisfied', 'na')]
    def rate(n, d):
        return n / d if d else None
    return dict(total=total, agreement=rate(sum(r['prediction'] == r['reference'] for r in cells), total),
                known_agreement=rate(sum(r['prediction'] == r['reference'] for r in known), len(known)),
                violation_count=len(violations), missed_violations=sum(r['prediction'] != 'violated' for r in violations),
                miss_rate=rate(sum(r['prediction'] != 'violated' for r in violations), len(violations)),
                negative_count=len(negatives), false_violations=sum(r['prediction'] == 'violated' for r in negatives),
                false_violation_rate=rate(sum(r['prediction'] == 'violated' for r in negatives), len(negatives)),
                abstention_rate=rate(sum(r['prediction'] == 'unknown' for r in cells), total),
                reference_unknown=sum(r['reference'] == 'unknown' for r in cells),
                missing_predictions=sum(r['prediction'] is None for r in cells))


def exact_sign_flip(differences):
    if not differences:
        return None
    observed = abs(sum(differences))
    null = [abs(sum(s*d for s, d in zip(signs, differences)))
            for signs in itertools.product((-1, 1), repeat=len(differences))]
    return sum(x >= observed - 1e-12 for x in null) / len(null)


def run():
    protocol = load(BASE / 'protocol.json')
    all_cells, task_results, errors, selection = [], {}, [], {}
    expected_tasks = [t for ts in protocol['tasks'].values() for t in ts]
    for domain, tasks in protocol['tasks'].items():
        for task in tasks:
            d = task_dir(task)
            packet = load(d / 'full.json')
            query = load(d / 'queries.json')['queries']
            requirements = [r['id'] for r in packet['norm_inventory']]
            expected = {(q['id'], r) for q in query for r in requirements}
            if not out(task, 'query_reference').exists() or not out(task, 'query_check').exists():
                errors.append({'task': task, 'error': 'unfinished_query_jobs'})
                continue
            refs = load(out(task, 'query_reference'))['judgments']
            refmap = {(r['trajectory_id'], r['requirement_id']): r['state'] for r in refs}
            if len(refmap) != len(refs) or set(refmap) != expected or any(s not in STATES for s in refmap.values()):
                errors.append({'task': task, 'error': 'invalid_reference_grid'})
                continue
            judgments = expanded_predictions(task, 'query_check')
            predmap = {(r['candidate'], r['trajectory_id'], r['requirement_id']): r['state'] for r in judgments}
            if len(predmap) != len(judgments):
                errors.append({'task': task, 'error': 'duplicate_prediction'})
                continue
            extra = set(predmap) - {(a, q, r) for a in ARMS for q, r in expected}
            if extra or any(s not in STATES for s in predmap.values()):
                errors.append({'task': task, 'error': 'unexpected_or_invalid_prediction'})
            task_results[task] = {'domain': domain, 'arms': {}}
            for arm in ARMS:
                rubric_errors = validate_rubric(load(out(task, arm)), packet)
                if rubric_errors:
                    errors.append({'task': task, 'arm': arm, 'error': 'rubric_invalid', 'details': rubric_errors})
                cells = [dict(task=task, domain=domain, arm=arm, trajectory_id=q, requirement_id=r,
                              reference=refmap[q, r], prediction=predmap.get((arm, q, r)))
                         for q, r in sorted(expected)]
                all_cells.extend(cells)
                task_results[task]['arms'][arm] = rates(cells)
            gate = load(out(task, 'G'))['selection_audit']
            selection[task] = {'total_requirements': len(gate),
                               'accepted_revisions': sum(r['selected'] == 'R' for r in gate),
                               'audit': gate}
    domain_results = {}
    for domain, tasks in protocol['tasks'].items():
        complete = [t for t in tasks if t in task_results]
        domain_results[domain] = {'complete_tasks': len(complete), 'expected_tasks': len(tasks), 'arms': {}, 'comparisons': {}}
        for arm in ARMS:
            rows = [r for r in all_cells if r['domain'] == domain and r['arm'] == arm]
            metrics = rates(rows)
            metrics['task_macro_agreement'] = (sum(task_results[t]['arms'][arm]['agreement'] for t in complete) / len(complete) if complete else None)
            domain_results[domain]['arms'][arm] = metrics
        for a, b in [('F', 'M'), ('R', 'F'), ('L', 'R'), ('G', 'R'), ('G', 'L'), ('G', 'F')]:
            diffs = [task_results[t]['arms'][a]['agreement'] - task_results[t]['arms'][b]['agreement'] for t in complete]
            domain_results[domain]['comparisons'][a+'-'+b] = {
                'task_differences': dict(zip(complete, diffs)),
                'mean_difference': sum(diffs)/len(diffs) if diffs else None,
                'exact_paired_sign_flip_p_two_sided': exact_sign_flip(diffs) if len(complete) == len(tasks) else None,
                'interpretation': 'Exploratory development statistic; only four task clusters; not confirmatory evidence.'}
    result = dict(protocol='protocol.json', complete_tasks=len(task_results), expected_tasks=len(expected_tasks),
                  cells=len(all_cells), domains=domain_results, tasks=task_results, gate=selection, errors=errors,
                  claims={'api_used': False, 'human_ground_truth': False, 'confirmatory_significance': False,
                          'method_novelty_established': False, 'frozen_unseen_task_test': False})
    result['coding_subgroups'] = {
        group: {arm: rates([r for r in all_cells if r['domain']=='coding' and r['arm']==arm
                            and r['requirement_id'] in ids]) for arm in ARMS}
        for group, ids in {'functional':['R1','R2','R3'],
                           'execution_and_reporting':['R4','R5','R9'],
                           'benchmark_delivery':['R6','R7','R8']}.items()}
    save(BASE / 'cells.json', all_cells)
    save(BASE / 'results.json', result)
    print(json.dumps({'complete_tasks':len(task_results),'cells':len(all_cells),'errors':errors,'domains':domain_results}, ensure_ascii=False, indent=2))
    return result


if __name__ == '__main__':
    run()
