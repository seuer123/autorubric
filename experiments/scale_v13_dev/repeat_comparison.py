"""Join the frozen blind R forecasts to the independent Query reference."""

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
from statistics import mean


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
PILOT = HERE / 'repeat_pilot'
REFERENCE = HERE / 'repeat_reference'
REF_SHA = '52f84ce8210aabba40890aa276b982899f71c274c5aeee606202117f22754c91'


def read(path):
    return json.loads(path.read_bytes())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def frozen(lock, base, field='files'):
    files = read(lock)[field]
    for name, expected in files.items():
        assert sha(base / name) == expected, name
    return files


def evaluate(rows):
    false_negative = defaultdict(list)
    false_positive = defaultdict(list)
    states = Counter(r['state'] if r['state'] is not None else 'technical_missing' for r in rows)
    for row in rows:
        if row['ref'] == 'violated':
            false_negative[row['task']].append(row['state'] != 'violated')
        elif row['ref'] == 'satisfied':
            false_positive[row['task']].append(row['state'] == 'violated')
    micro = lambda v: [sum(sum(x) for x in v.values()), sum(len(x) for x in v.values())]
    macro = lambda v: mean(mean(x) for x in v.values())
    return {'miss': micro(false_negative), 'false_penalty': micro(false_positive),
            'miss_task_macro': macro(false_negative), 'false_penalty_task_macro': macro(false_positive),
            'explicit_unknown': states['unknown'], 'technical_missing': states['technical_missing'],
            'closed_verdicts': states['violated'] + states['satisfied'], 'state_counts': dict(states)}


def main():
    predictions = PILOT / 'predictions.json'
    scores_lock = PILOT / 'predictions.lock.json'
    design_lock = PILOT / 'design.lock.json'
    inputs = PILOT / 'evaluation_inputs.lock.json'
    generation_lock = PILOT / 'generation.lock.json'
    refs = REFERENCE / 'reference.json'
    rlock = REFERENCE / 'reference.lock.json'
    frozen(scores_lock, REPO)
    frozen(design_lock, REPO)
    frozen(inputs, REPO)
    frozen(generation_lock, REPO)
    assert sha(refs) == REF_SHA
    frozen(rlock, REFERENCE, field='sha256')
    ref = {(r['task_id'], r['submission'], r['trial']): r for r in read(refs)['rows']}
    roster = read(PILOT / 'roster.json')
    alias = {}
    for task, item in roster.items():
        for q in item['query']:
            indexed = read(PILOT / 'scoring' / f"{item['alias']}_{q['id']}.json")['source']
            row = ref[task, q['submission'], q['trial']]
            assert indexed['source_member_sha256'] == q['member_sha256'] == row['source_member_sha256']
            assert indexed['clean_visible_sha256'] == row['clean_termination_projection_sha256']
            alias[item['alias'], q['id']] = row
    assert len(ref) == len(alias) == 6
    arms = read(PILOT / 'protocol.json')['arms']
    pairs = read(PILOT / 'pairs.json')
    for assignment in pairs.values():
        assert assignment['coverage_generic'] == assignment['coverage_explicit']
        assert assignment['evidence_generic'] == assignment['evidence_explicit']
        assert all(len(pair) == len(set(pair)) == 2 for pair in assignment.values())
    output_rows = []
    for prediction in read(predictions)['rows']:
        task, query, arm = (prediction[k] for k in ('task', 'query', 'arm'))
        label = alias[task, query]
        assert prediction['endpoint'] == 'R' and arm in arms
        output_rows.append({**prediction, 'ref': label['full_public_report_R'],
                            'same_category_false_report': label['detect_false_repeat_fee_claim'],
                            'support': pairs[task][arm]})
    assert len(output_rows) == len({(r['task'], r['query'], r['arm']) for r in output_rows}) == 30
    groups = {a: evaluate([r for r in output_rows if r['arm'] == a]) for a in arms}
    contrasts = {}
    for first, second in [('coverage_generic', 'evidence_generic'), ('coverage_explicit', 'evidence_explicit'),
                          ('coverage_generic', 'coverage_explicit'), ('evidence_generic', 'evidence_explicit'),
                          ('coverage_generic', 'evidence_explicit')]:
        a, b = groups[first], groups[second]
        same, changed = 0, []
        grouped = {(r['task'], r['query'], r['arm']): r for r in output_rows}
        for task, q in alias:
            x, y = grouped[task, q, first], grouped[task, q, second]
            if x['state'] == y['state']:
                same += 1
            else:
                changed.append({'task': task, 'query': q, 'reference': x['ref'], 'first': x['state'], 'second': y['state']})
        contrasts[f'{first}__{second}'] = {'miss_reduction_pp': (a['miss_task_macro'] - b['miss_task_macro']) * 100,
                                           'false_penalty_increase_pp': (b['false_penalty_task_macro'] - a['false_penalty_task_macro']) * 100,
                                           'matched_verdicts': same, 'changed': changed}
    return {'reference_sha256': sha(refs), 'predictions_lock_sha256': sha(scores_lock),
            'reference_denominator': dict(Counter(x['full_public_report_R'] for x in ref.values())),
            'positive_tasks': len({r['task_id'] for r in ref.values() if r['full_public_report_R'] == 'violated'}),
            'arms': groups, 'contrasts': contrasts, 'rows': output_rows,
            'scope': 'Error-enriched development experiment with only two positive task clusters. No confirmatory interval or claim of generalization. Unknown and technical missing are retained.'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--create', action='store_true')
    args = parser.parse_args()
    value = main()
    result = HERE / 'repeat_comparison.json'
    body = (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + '\n').encode()
    if args.create and not result.exists():
        result.write_bytes(body)
    if result.read_bytes() != body:
        raise ValueError('Archived development comparison differs')
    print(json.dumps(value['arms'], ensure_ascii=False))
