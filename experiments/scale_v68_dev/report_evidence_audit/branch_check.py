"""Compare user request sequences using manifest hashes, without reading text."""

from collections import Counter

from intake import HERE, LOCK, digest, read, seal


def check():
    design = digest(LOCK)
    manifests = {lane: HERE/lane/'manifest.json' for lane in ('support','query')}
    support, query = [read(p) for p in manifests.values()]
    assert support['design_sha256'] == query['design_sha256'] == design
    for lane, path in manifests.items():
        own_lock = read(path.with_name('material.lock.json'))
        assert digest(path) == own_lock['files']['manifest.json']
    rows = []
    for q in query['rows']:
        same_task = [s for s in support['rows'] if s['task'] == q['task'] and s['status'] == 'ready']
        sequence = q.get('delivered_user_sha256', [])
        slots = [s['slot'] for s in same_task if sequence and s['delivered_user_sha256'] == sequence]
        rows.append({'task': q['task'], 'query_user_turn_count': len(sequence), 'support_with_same_user_sequence': slots})
    result = {'scope': 'Exact delivered user sequence only. Semantic equivalence across later messages is not implied.',
              'manifest_hashes': {lane:digest(p) for lane,p in manifests.items()}, 'rows': rows,
              'number_of_tasks_by_matching_support_count': dict(Counter(str(len(r['support_with_same_user_sequence'])) for r in rows))}
    seal(HERE/'branch_hash_check.json', result)
    print(result['number_of_tasks_by_matching_support_count'], flush=True)


if __name__ == '__main__':
    check()
