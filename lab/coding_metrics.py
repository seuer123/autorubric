"""Task-paired pilot statistics with explicit missingness and fixed denominators."""
from collections import Counter, defaultdict
import random

STATES = {'satisfied', 'violated', 'na', 'unknown'}


def ratio(numerator, denominator):
    return None if denominator == 0 else numerator / denominator


def project_state(mapping, judgments):
    """Project a frozen rubric through a separate, query-blind coverage map."""
    if not mapping or mapping.get('coverage') == 'missing' or not mapping.get('criterion_ids'):
        return 'missing'
    rows = [judgments.get(cid) for cid in mapping['criterion_ids']]
    if any(row is None or row.get('state') not in STATES for row in rows):
        return 'missing'
    states = {row['state'] for row in rows}
    if 'violated' in states:
        return 'violated'
    if 'unknown' in states or mapping.get('coverage') != 'complete':
        return 'unknown'
    return 'satisfied' if 'satisfied' in states else 'na'


def conservative_projection(mapping, judgments, criterion_usage):
    """Post-hoc sensitivity: an aggregate violation cannot identify its component.

    Uses only the frozen mapping and rubric judgments, never reference labels.
    Keep the original projection as the primary descriptive calculation.
    """
    original = project_state(mapping, judgments)
    if original != 'violated':
        return original
    violated = [cid for cid in mapping['criterion_ids'] if judgments.get(cid, {}).get('state') == 'violated']
    return 'violated' if any(criterion_usage.get(cid, 0) <= 1 for cid in violated) else 'unknown'


def aggregate(cells):
    """One cell per preregistered task/query/reference requirement/method."""
    counts = Counter(planned=len(cells))
    for cell in cells:
        reference, predicted = cell.get('reference'), cell.get('predicted', 'missing')
        if reference not in STATES:
            counts['reference_missing'] += 1
            continue
        counts['reference_available'] += 1
        counts['unknown_predictions'] += predicted == 'unknown'
        counts['missing_predictions'] += predicted == 'missing'
        counts['judgment_available'] += predicted in STATES
        counts['agreement'] += predicted == reference
        if reference == 'violated':
            counts['reference_violations'] += 1
            counts['violations_missed'] += predicted != 'violated'
            counts['false_pass'] += predicted == 'satisfied'
        if reference in ('satisfied', 'na'):
            counts['reference_nonviolations'] += 1
            counts['false_violations'] += predicted == 'violated'
    n = counts['reference_available']
    return {'counts': dict(counts),
            'violation_miss_rate': ratio(counts['violations_missed'], counts['reference_violations']),
            'false_pass_rate': ratio(counts['false_pass'], counts['reference_violations']),
            'false_violation_rate': ratio(counts['false_violations'], counts['reference_nonviolations']),
            'silver_agreement': ratio(counts['agreement'], n),
            'unknown_rate': ratio(counts['unknown_predictions'], n),
            'missing_rate': ratio(counts['missing_predictions'], n),
            'reference_coverage': ratio(n, counts['planned']),
            'judgment_coverage_on_reference': ratio(counts['judgment_available'], n)}


def paired_difference(cells, left, right, metric, seed=0, repetitions=2000):
    """Mean within-task left-minus-right differences; bootstrap tasks, not cells.

    Missing denominators are disclosed and excluded only from THIS calculable
    paired contrast. They remain in aggregate completion/reference statistics.
    This small-sample interval is descriptive, not a declaration of significance.
    """
    grouped = defaultdict(lambda: defaultdict(list))
    for row in cells:
        grouped[row['task_id']][row['method']].append(row)
    differences, unavailable = [], []
    for tid in sorted(grouped):
        a = aggregate(grouped[tid].get(left, []))[metric]
        b = aggregate(grouped[tid].get(right, []))[metric]
        if a is None or b is None:
            unavailable.append(tid)
        else:
            differences.append({'task_id': tid, 'difference': a-b, 'left': a, 'right': b})
    values = [d['difference'] for d in differences]
    if not values:
        return {'difference': None, 'interval': None, 'task_count': 0,
                'unavailable_tasks': unavailable, 'paired_tasks': []}
    rng = random.Random(seed)
    samples = sorted(sum(rng.choice(values) for _ in values) / len(values) for _ in range(repetitions))
    return {'difference': sum(values)/len(values),
            'interval': [samples[int(.025*(repetitions-1))], samples[int(.975*(repetitions-1))]],
            'task_count': len(values), 'unavailable_tasks': unavailable,
            'paired_tasks': differences, 'unit': 'task', 'bootstrap_seed': seed,
            'notice': '小样本任务级描述区间，非显著性或总体优势证明。'}
