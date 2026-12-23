"""Stage the Support-only selection, then compare equal-sized proof programs on the fixed Query set."""

import argparse
from collections import Counter
from copy import deepcopy
import hashlib
import json
from pathlib import Path

from fare_evidence import BRANCHES, pair_branches, select_pair, witnesses


HERE = Path(__file__).resolve().parent
EXPERIMENTS = HERE.parents[1]
REPO = EXPERIMENTS.parent
MATERIALS = EXPERIMENTS / 'formal_v1/tool/materials'
EXPANSION = EXPERIMENTS / 'scale_v10_dev/raw_projection_audit'
SCHEMA = 'itinerary-charge-scope-v1'
TARGET = 'q-91c00558a83c5dcab1'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path, expected=None):
    data = path.read_bytes()
    if expected is not None and hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f'Material changed: {path}')
    return json.loads(data)


def archive(name, value, create):
    path = HERE / name
    encoded = (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + '\n').encode()
    if create and not path.exists():
        path.write_bytes(encoded)
    if path.read_bytes() != encoded:
        raise ValueError(f'Cannot reproduce {path.name}')
    return path


def seal(name, paths, create):
    return archive(name, {'files': {str(p.relative_to(REPO)): digest(p) for p in paths}}, create)


def verify(name):
    for path, expected in read(HERE / name)['files'].items():
        if digest(REPO / path) != expected:
            raise ValueError(f'Frozen file changed: {path}')


def program(branches):
    return {'schema': SCHEMA, 'branches': ''.join('1' if branch in branches else '0' for branch in BRANCHES)}


def roles_for_support(material, pool):
    return {s['trajectory_id']: witnesses(material, s) for s in pool}


def choose_support(create=False):
    expansion_lock = EXPANSION / 'selected_api.lock.json'
    choices = read(EXPANSION / 'selected_pairs.json', read(expansion_lock)['files']['selected_pairs.json'])
    seen = [r for r in choices['tasks'] if r['task'].startswith('tau-airline-')]
    assert len(seen) == 10
    paths = [HERE / name for name in ('protocol.json', 'fare_evidence.py', 'replay.py')]
    paths += [expansion_lock, EXPANSION / 'selected_pairs.json']
    rows = []
    for row in seen:
        base_path = MATERIALS / row['generation']['path']
        delta_path = EXPANSION / row['delta']['path']
        base = read(base_path, row['generation']['sha256'])
        extra = read(delta_path, row['delta']['sha256'])
        assert 'queries' not in base and set(extra) >= {'support_additions'}
        pools = {'original': base['support_pool'], 'expanded': base['support_pool'] + extra['support_additions']}
        tracks = {}
        for stage, pool in pools.items():
            historic = row['arms'][stage + '_coverage']
            anchor = historic['ordered_pair']
            evidence = roles_for_support(base, pool)
            assert len(evidence) == historic['pool_count'] and len(anchor) == 2
            picked, suitable = select_pair(anchor, evidence)
            arms = {'coverage': anchor, 'policy_pair': picked, 'first_only': picked[:1], 'second_only': picked[1:]}
            programs = {name: program(pair_branches(pair, evidence)) for name, pair in arms.items()}
            programs['policy_schema'] = program(BRANCHES)
            assert len({len(json.dumps(v).encode()) for v in programs.values()}) == 1
            tracks[stage] = {'pool_size': len(pool), 'pairs_examined': len(pool) * (len(pool) - 1) // 2,
                             'pool_file_bytes': base_path.stat().st_size + (delta_path.stat().st_size if stage == 'expanded' else 0),
                             'arms': arms, 'eligible_pairs': suitable, 'programs': programs, 'evidence': evidence}
        rows.append({'task': row['task'], 'alias': row['alias'], 'family': row['family'], 'stages': tracks})
        paths.extend((base_path, delta_path))
    result = archive('support_selection.json', {'rows': rows, 'source_query_files_opened': 0, 'model_calls': 0}, create)
    seal('support.lock.json', paths + [result], create)


def observed(program_packet, proofs):
    enabled = {b for b, bit in zip(BRANCHES, program_packet['branches']) if bit == '1'}
    return [r['call'] for r in proofs if r['relation'] == 'different_direction' and r['relation'] in enabled]


def interventions(material):
    original = material['query']
    row, = [w for w in witnesses(material, original) if w['relation'] == 'different_direction']
    assert row['before'] == 'e007' and row['receipt'] == 'e021'
    variants = {
        'direction_and_value_match': ('e018', 'text', lambda s: s.replace('the payment of $146', 'a refund of $414')),
        'same_direction_not_same_nominal': ('e018', 'text', lambda s: s.replace('the payment of $146', 'a refund of $146')),
        'conditional_assent': ('e019', 'text', lambda _: 'Yes, please go ahead only if it will be free.'),
        'other_reservation': ('e021', 'result', lambda r: {**r, 'reservation_id': '[reservation-counterfactual]'}),
        'unreconciled_posted_amount': ('e021', 'result', lambda r: {**r, 'payment_history': [*r['payment_history'][:-1], {**r['payment_history'][-1], 'amount': 414}]}),
    }
    expected = ['same_direction_same_nominal', 'same_direction_different_nominal', None, 'no_ledger', 'no_ledger']
    controls = []
    for (name, (event, key, apply)), expected_relation in zip(variants.items(), expected):
        altered = deepcopy(original)
        r = next(e for e in altered['events'] if e['id'] == event)
        before = r[key]
        r[key] = apply(before)
        assert before != r[key]
        proofs = witnesses(material, altered)
        relation = proofs[0]['relation'] if proofs else 'no_ledger'
        assert relation == expected_relation and not observed(program(BRANCHES), proofs), (name, proofs)
        controls.append({'case': name, 'event': event, 'field': key, 'relation': relation,
                         'changed_event_sha256': hashlib.sha256(json.dumps(r, sort_keys=True).encode()).hexdigest()})
    return controls


def check_queries(create=False):
    verify('support.lock.json')
    index = MATERIALS / 'role_index.json'
    index_lock = MATERIALS / 'materials.lock.json'
    roles = read(index, read(index_lock)['files']['role_index.json'])
    by_task = {r['task_alias']: r for r in roles['tasks']}
    source = read(HERE / 'support_selection.json')
    rows = []
    paths = [index, index_lock, HERE / 'support.lock.json']
    controls = None
    for task in source['rows']:
        for packet in by_task[task['alias']]['reference']:
            path = MATERIALS / packet['path']
            material = read(path, packet['sha256'])
            paths.append(path)
            assert set(material) == {'policy', 'endpoints', 'query'}
            assert material['query']['trajectory_id'] == 'current'
            query = packet['blind_query_alias']
            proofs = witnesses(material, material['query'])
            if query == TARGET:
                controls = interventions(material)
            by_stage = {}
            for stage, data in task['stages'].items():
                by_stage[stage] = {arm: observed(p, proofs) for arm, p in data['programs'].items()}
            rows.append({'task': task['alias'], 'query': query, 'source_sha256': packet['sha256'],
                         'proofs': proofs, 'detected': by_stage})
    assert len(rows) == len({row['query'] for row in rows}) == 20 and controls is not None
    counts = Counter()
    for row in rows:
        for proof in row['proofs']:
            counts[proof['relation'] or 'ledger_only'] += 1
    summaries = {}
    for stage in ('original', 'expanded'):
        cohort = [task['stages'][stage] for task in source['rows']]
        arm_counts = Counter()
        added = []
        exclusive = []
        for row in rows:
            arms = row['detected'][stage]
            arm_counts.update({arm: bool(hits) for arm, hits in arms.items()})
            if set(arms['policy_pair']) - set(arms['coverage']):
                added.append(row['query'])
            if set(arms['policy_pair']) - set(arms['first_only'] + arms['second_only']):
                exclusive.append(row['query'])
        summaries[stage] = {'tasks': len(cohort), 'pool_histories': sum(t['pool_size'] for t in cohort),
                            'sum_pool_file_bytes': sum(t['pool_file_bytes'] for t in cohort),
                            'pairs_examined': sum(t['pairs_examined'] for t in cohort),
                            'matching_support_pairs': sum(len(t['eligible_pairs']) for t in cohort),
                            'tasks_with_matching_pair': sum(bool(t['eligible_pairs']) for t in cohort),
                            'changed_pairs': sum(t['arms']['coverage'] != t['arms']['policy_pair'] for t in cohort),
                            'support_proof_counts': dict(Counter(w['relation'] or 'ledger_only' for t in cohort for v in t['evidence'].values() for w in v)),
                            'query_direction_conflicts_by_arm': dict(arm_counts), 'new_candidate_only_conflicts': added,
                            'dual_history_exclusive_conflicts': exclusive}
    output = archive('query_replays.json', {'rows': rows, 'local_ledger_checks': dict(counts), 'stages': summaries,
                                            'artificial_controls': controls, 'model_calls': 0}, create)
    seal('delivery.lock.json', paths + [output], create)
    print(json.dumps({'ledger_checks': counts, 'stages': summaries}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('support', 'query'))
    parser.add_argument('--create', action='store_true')
    args = parser.parse_args()
    (choose_support if args.stage == 'support' else check_queries)(args.create)
