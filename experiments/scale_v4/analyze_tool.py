"""Compare the decision-test generator with locked tool predictions on the same 18 tasks."""
from collections import Counter, defaultdict
from pathlib import Path
import random
from statistics import mean
import sys

HERE = Path(__file__).resolve().parent
V3 = HERE.parent / 'scale_v3_dev'
sys.path.insert(0, str(V3))
from compare import EXP, check_lock, evaluate, grid, load, prediction, save, sha
from paired_analysis import percent_rank

BEFORE = V3 / 'next_cohort'
NEW = HERE / 'tool'
ARM = 'grounded_boundary'
CONTROLS = ('coverage', 'grounded_direct', 'random', 'grounded_ledger')
ARMS = (*CONTROLS, ARM)
PAIRS = [(ARM, other) for other in CONTROLS]


def by_family(contrasts, families):
    result = {}
    for name, metrics in contrasts.items():
        result[name] = {}
        for metric, estimate in metrics.items():
            deltas = estimate['task_differences']
            groups = defaultdict(list)
            for task, family in families.items():
                if task in deltas:
                    groups[family].append(deltas[task])
                else:
                    groups[family]
            ids = sorted(groups)
            rng = random.Random('decision-test-18-' + metric)
            draws = []
            for _ in range(5000):
                sample = [v for f in rng.choices(ids, k=len(ids)) for v in groups[f]]
                if sample:
                    draws.append(mean(sample))
            draws.sort()
            result[name][metric] = {
                'eligible_families': sum(bool(g) for g in groups.values()),
                'all_families': len(groups),
                'interval95': [percent_rank(draws, q) for q in (.025, .975)] if draws else None,
                'equal_family_point': mean(mean(g) for g in groups.values() if g) if draws else None,
            }
    return result


def analyze():
    for directory in (BEFORE / 'study', NEW):
        for lock in ('design', 'generation', 'evaluation_inputs', 'predictions'):
            check_lock(directory / (lock + '.lock.json'), EXP.parent)
    check_lock(BEFORE / 'materials.lock.json', BEFORE)
    old_analysis = load(BEFORE / 'analysis.json')
    for name, digest in old_analysis['bindings'].items():
        assert sha(BEFORE / name) == digest, name
    events, _ = grid(BEFORE / 'scoring')
    before = prediction(BEFORE / 'study', events, CONTROLS)
    after = prediction(NEW, events, [ARM])
    pred = {**before, **after}
    rows = load(BEFORE / 'joined.json')
    refs = {(r['task'], r['query'], r['endpoint']): r['primary'] for r in rows}
    assert len(rows) == len(refs) == 72 and set(refs) == set(events)
    assert all(r['primary'] == r['repeat'] for r in rows)
    cases_file = BEFORE / 'trace_checks' / 'cells.json'
    checks = load(BEFORE / 'check_comparison.json')
    assert sha(cases_file) == checks['inputs']['trace_checks/cells.json']
    cases = {(r['task_id'], r['trajectory_id'], r['endpoint']): r['state']
             for r in load(cases_file)['cells']}
    assert cases.keys() == refs.keys()
    determined = {key: value for key, value in cases.items() if value is not None}
    assert all(refs[k] == value for k, value in determined.items())
    by_subset = {}
    for name, subset in [('all', refs), ('direct_evidence', determined)]:
        for endpoint in ('both', 'C', 'R'):
            selected = {k: v for k, v in subset.items() if endpoint == 'both' or k[2] == endpoint}
            by_subset[name + '_' + endpoint] = evaluate(pred, selected, ARMS, PAIRS, 'v4' + name + endpoint)
    all_cases = by_subset['all_both']
    direct = by_subset['direct_evidence_both']['arms']
    families = {r['task_id']: r['family_id'] for r in load(BEFORE / 'split.lock.json')['selection']}
    selections = load(BEFORE / 'study' / 'selection.json')
    changed_pair = {t for t, s in selections.items() if s['coverage'] != s['grounded']}
    assert selections.keys() == families.keys()
    selection_groups = {}
    for title, changed_selection in (('same_pair', False), ('different_pair', True)):
        group_refs = {k: v for k, v in refs.items() if (k[0] in changed_pair) == changed_selection}
        if group_refs:
            group = evaluate(pred, group_refs, ARMS, PAIRS, 'v4selection' + title)
            selection_groups[title] = {'tasks': group['tasks'], 'cells': group['cells'],
                'counts': {a: data['counts'] for a,data in group['arms'].items()}}
    gates = {}
    changed = []
    for comparator in CONTROLS:
        delta = all_cases['contrasts'][ARM + '_vs_' + comparator]
        contributors = [t for t, value in delta['miss_reduction']['task_differences'].items() if value > 0]
        gates[comparator] = {
            'positive_macro_miss_reduction': delta['miss_reduction']['point'] > 0,
            'extra_false_penalty_point_within_two_pp': delta['extra_false_penalty']['point'] <= .02,
            'no_extra_direct_evidence_misses': direct[ARM]['counts']['misses'] <= direct[comparator]['counts']['misses'],
            'tasks_with_lower_miss_rate': contributors,
        }
        for key in sorted(refs):
            new_state = pred[key, ARM]['state']
            old_state = pred[key, comparator]['state']
            if old_state != new_state:
                changed.append(dict(task=key[0], query=key[1], endpoint=key[2], comparator=comparator,
                                    before=old_state, after=new_state, reference=refs[key], direct=cases[key],
                                    old_events=pred[key, comparator]['source_event_ids'],
                                    new_events=pred[key, ARM]['source_event_ids']))
    primary_controls = [gates[a] for a in ('coverage', 'grounded_direct')]
    passed = all(g['positive_macro_miss_reduction'] and g['extra_false_penalty_point_within_two_pp']
                 and g['no_extra_direct_evidence_misses'] for g in primary_controls)
    costs_source = load(NEW / 'costs.json')
    usage = {a: Counter() for a in ARMS}
    attempts = {a: Counter() for a in ARMS}
    for line in costs_source['per_task_arm_phase']:
        usage[line['arm']].update(line['usage'])
        attempts[line['arm']].update(line['attempts'])
    output = dict(
        task_count=len(families), query_count=len({k[:2] for k in refs}), endpoints=len(refs),
        reference_source='Two separate readings with the same model; direct_evidence uses only whole-endpoint predicates.',
        by_subset=by_subset, family=by_family(all_cases['contrasts'], families), exploratory_selection_groups=selection_groups,
        development_gates=gates, passes_numeric_development_gates=passed,
        changed_cells=changed, amortized_model_usage=usage, amortized_attempts=attempts,
        hashes={str(f.relative_to(EXP.parent)): sha(f) for f in [
            HERE / 'protocol.json', Path(__file__), NEW / 'predictions.lock.json', NEW / 'costs.json',
            BEFORE / 'study/predictions.lock.json', BEFORE / 'analysis.json', cases_file,
            BEFORE / 'split.lock.json', BEFORE / 'study/selection.json', BEFORE / 'end_to_end_costs.json']},
    )
    save(HERE / 'tool_comparison.json', output)
    print('Compared', len(events), 'cells on', len(families), 'development tasks')


if __name__ == '__main__':
    analyze()
