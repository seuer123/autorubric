"""Verify the frozen source identities, query references and intake artifacts."""

import argparse
from collections import Counter
import json

from register import HERE, digest


def load(path):
    return json.loads(path.read_bytes())


def finalize():
    structure = HERE / 'structure.json'
    selected = HERE / 'support_branches.json'
    assert load(selected)['structure_sha256'] == digest(structure.read_bytes())
    groups = load(structure)['groups']
    roles = {(g['id'], x['submission'], x['trial']): x['visible_sha256'] for g in groups if not g['structural_signals']
             for x in g['shots'] if x['role'] == 'Q'}
    states = {}
    sources = []
    refs = [('state_query_reference', 'freeze.json', 'review.json', 'task', 'R'),
            ('state_query_reference_b', 'reference.lock.json', 'labels.json', 'task_id', 'state')]
    for directory, name, result, task_field, state_field in refs:
        root = HERE.parent / directory
        lock = root / name
        payload = root / result
        for path, expected in load(lock)['files'].items():
            assert digest((root / path).read_bytes()) == expected, path
        for row in load(payload)['rows']:
            key = row[task_field], row['submission'], row['trial']
            assert key not in states and row['visible_sha256'] == roles[key]
            assert row.get('endpoint', 'R') == 'R'
            states[key] = {'R': row[state_field], 'source': f'{directory}/{result}'}
        sources.extend([lock, payload])
    assert len(states) == len(roles) == 10
    assert set(states) == set(roles)
    rows = [{'task': task, 'submission': submission, 'trial': trial,
             'visible_sha256': roles[task, submission, trial], **value}
            for (task, submission, trial), value in sorted(states.items())]
    result = {'query_reference_counts': dict(Counter(r['R'] for r in states.values())),
              'rows': rows,
              'C_labels': 0, 'model_calls': 0, 'interpretation': 'One preliminary source reviewer per held-out development Query. No natural report-violation denominator in this batch.'}
    paths = sources + [HERE / n for n in ('README.md', 'register.py', 'queue.json', 'verify_visible.py', 'structure.json',
                                        'support_branches.py', 'support_branches.json', 'finalize.py')]
    result['locks'] = {str(p.relative_to(HERE.parent)): digest(p.read_bytes()) for p in paths}
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--create', action='store_true')
    args = parser.parse_args()
    path = HERE / 'delivery.lock.json'
    result = finalize()
    data = (json.dumps(result, sort_keys=True, indent=2) + '\n').encode()
    if args.create and not path.exists():
        path.write_bytes(data)
    if path.read_bytes() != data:
        raise ValueError('STATE-Bench intake delivery mismatch')
    print(json.dumps(result['query_reference_counts'], ensure_ascii=False))
