"""Join the independently frozen source review to the original evaluation without changing labels."""

import argparse
from collections import Counter
from fractions import Fraction
import hashlib
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
EXPERIMENTS = HERE.parent
REPO = EXPERIMENTS.parent
ALIGNED = EXPERIMENTS / 'scale_v11_dev/aligned_replay'
REFERENCES = EXPERIMENTS / 'formal_v1/tool/reference/study'
HISTORIC_OPPORTUNITIES = EXPERIMENTS / 'scale_v10_dev/raw_projection_audit'


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def locked(path, lock):
    expected = read(lock)['files'][str(path.relative_to(REPO))]
    if digest(path) != expected:
        raise ValueError(f'Unexpected bytes in {path}')
    return read(path)


def identity(row):
    return row['task'], row['query'], row['endpoint']


def census():
    misses = locked(ALIGNED / 'headroom.json', ALIGNED / 'headroom.lock.json')['views']['full']
    labels = locked(REFERENCES / 'labels.json', REFERENCES / 'reference.lock.json')['rows']
    source = HERE / 'source_reviewer/review.json'
    source_lock = HERE / 'source_reviewer/freeze.json'
    assert digest(source) == read(source_lock)['sha256']
    review = {identity(row): row for row in read(source)['rows']}
    assert set(review) == {identity(row) for row in misses['missed']}
    denominators = Counter(row['task'] for row in labels if row['state'] == 'violated')
    assert sum(denominators.values()) == misses['positive_endpoint_count'] and len(denominators) == misses['positive_tasks']
    opportunities = HISTORIC_OPPORTUNITIES / 'paired_opportunities.json'
    opp_lock = HISTORIC_OPPORTUNITIES / 'selected_api.lock.json'
    assert digest(opportunities) == read(opp_lock)['files'][opportunities.name]
    by_task = {row['alias']: row for row in read(opportunities)['tasks']}
    rows = []
    counts = {'all': Counter(), 'score_returned': Counter(), 'generation_missing': Counter()}
    weights = Counter()
    for miss in misses['missed']:
        key = identity(miss)
        x = review[key]
        path = REPO / x['source_path']
        assert digest(path) == x['source_sha256'], path
        document = read(path)
        assert set(x['policy_ids']) <= {p['id'] for p in document['policy']}
        assert set(x['event_ids']) <= {e['id'] for e in document['query']['events']}
        assert x['truly_missing_input'] == miss['truly_missing_input'] and key[2] in document['endpoints']
        available = by_task[key[0]]
        previously_detected_contrasts = {stage: available[stage]['positive_pairs'] for stage in ('base', 'expanded')}
        bucket = 'generation_missing' if x['truly_missing_input'] else 'score_returned'
        counts['all'][x['source_state']] += 1
        counts[bucket][x['source_state']] += 1
        if x['source_state'] == 'violated':
            weight = Fraction(1, denominators[key[0]] * len(denominators))
            weights[bucket] += weight
            if x['evidence_strength'] == 'direct':
                weights[bucket + '_direct_only'] += weight
        rows.append({'task': key[0], 'query': key[1], 'endpoint': key[2], 'source_state': x['source_state'],
                     'strength': x['evidence_strength'], 'bucket': bucket, 'prior_policy_pairs_in_task': previously_detected_contrasts,
                     'coverage_state': miss['prediction'], 'original_candidate_state': miss['candidate']})
    assert len(rows) == 8
    return {'source_review_counts': {k: dict(v) for k, v in counts.items()},
            'possible_reduction_under_fixed_original_denominator_pp': {k: round(float(v * 100), 8) for k, v in weights.items()},
            'tasks_in_original_positive_denominator': len(denominators), 'original_positive_endpoints': sum(denominators.values()),
            'rows': rows, 'qualification': 'Selected old misses only. Hypothetical ceilings fix audited cases while assuming no new misses. They are not estimates, no historical labels changed, and technical failures require a separate generation repair.'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--create', action='store_true')
    args = parser.parse_args()
    outcome = census()
    result = HERE / 'headroom_reconciled.json'
    content = (json.dumps(outcome, ensure_ascii=False, sort_keys=True, indent=2) + '\n').encode()
    if args.create and not result.exists():
        result.write_bytes(content)
    if result.read_bytes() != content:
        raise ValueError('The archived reconciliation could not be reproduced')
    print(json.dumps(outcome['source_review_counts'], ensure_ascii=False))
    print(json.dumps(outcome['possible_reduction_under_fixed_original_denominator_pp'], ensure_ascii=False))
