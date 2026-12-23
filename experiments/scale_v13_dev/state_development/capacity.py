"""Measure the old Support-only branch selector on all 24 new development tasks."""

import argparse
from itertools import combinations
import json
from pathlib import Path
from zipfile import ZipFile

from cohort import HERE, digest, read, seal
from support_branches import analyze_support, choose, rank


def calculate(cache):
    structure = HERE / 'structure.json'
    termination = HERE / 'termination_v13.json'
    amendments = read(termination)
    assert amendments['source']['sha256'] == digest(structure.read_bytes())
    admitted = {g['id'] for g in amendments['groups'] if not g['signals']}
    material = read(structure)
    rows = []
    with ZipFile(cache / 'submission-48.zip') as first, ZipFile(cache / 'submission-51.zip') as second:
        archives = {48: first, 51: second}
        for group in material['groups']:
            if group['id'] not in admitted:
                continue
            by_support = {}
            pool = []
            for shot in group['shots']:
                if shot['role'] != 'S':
                    continue
                raw = archives[shot['submission']].read(shot['source_member'])
                assert digest(raw) == shot['source_member_sha256']
                alias = f'S{len(pool) + 1}'
                event_list, by_support[alias] = analyze_support(raw, material['public_business_tools'])
                pool.append({'trajectory_id': alias, 'events': event_list})
            assert len(pool) == 6
            control = choose(group['id'], pool)
            pairs = [(list(pair), rank(pair, by_support)) for pair in combinations(by_support, 2)]
            highest = max(pairs, key=lambda item: len(item[1]))
            coverage = control['coverage']
            base_score = rank(coverage, by_support)
            candidate = highest[0] if len(highest[1]) > len(base_score) else coverage
            selection = rank(candidate, by_support)
            left, right = candidate
            single_left = set(rank([left, left], by_support))
            single_right = set(rank([right, right], by_support))
            multi_only = set(selection) - single_left - single_right
            rows.append({'id': group['id'], 'title_proxy': group['title_proxy'], 'random_pair': control['random'],
                         'coverage_pair': coverage, 'structured_pair': candidate, 'distinct_pair_count': len(pairs),
                         'qualifying_pair_count': sum(bool(x[1]) for x in pairs), 'semantic_target_count': len(selection),
                         'coverage_target_count': len(base_score), 'pair_only_target_count': len(multi_only),
                         'audit_evidence': by_support})
    assert len(rows) == len(admitted)
    counts = {'tasks': len(rows), 'support_trajectories': len(rows) * 6, 'query_trajectories_opened': 0,
              'total_pairs': sum(r['distinct_pair_count'] for r in rows),
              'qualifying_pairs': sum(r['qualifying_pair_count'] for r in rows),
              'tasks_with_any_pair': sum(bool(r['qualifying_pair_count']) for r in rows),
              'tasks_coverage_hits': sum(bool(r['coverage_target_count']) for r in rows),
              'tasks_pair_changed': sum(r['coverage_pair'] != r['structured_pair'] for r in rows),
              'tasks_pair_only_target': sum(bool(r['pair_only_target_count']) for r in rows)}
    return {'input_sha256': digest(structure.read_bytes()), 'termination_sha256': digest(termination.read_bytes()),
            'scope': 'Use the v12 preview-vs-commit rule without any new reference or prediction inputs. Per-task evidence capacity and single-trace ablation, no end-to-end lift estimate.',
            'counts': counts, 'rows': rows}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cache', type=Path)
    parser.add_argument('--create', action='store_true')
    a = parser.parse_args()
    result = calculate(a.cache)
    print(seal(HERE / 'support_capacity.json', result, a.create), json.dumps(result['counts']))
