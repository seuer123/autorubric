"""Preselect a small development batch before any Query reference is read."""

import json

from catalog import digest
from fetch import HERE, save, sha


SEED = 'v14-airline-goalshift-reference-pilot'


def shortlist():
    source = HERE / 'catalog.json'
    candidates = json.loads(source.read_bytes())['eligible_structural_candidates']
    assert len(candidates) == 53 and all(r['domain'] == 'airline' for r in candidates)
    chosen = []
    for shift in (0, 1, 2):
        available = sorted((r for r in candidates if r['required_shifts'] == shift), key=lambda r: digest([SEED, r['task']]))
        groups = set()
        for r in available:
            proxy = r['goal_sequence_sha256']
            if proxy in groups:
                continue
            groups.add(proxy)
            chosen.append(r)
            if len(groups) == 2:
                break
        assert len(groups) == 2
    selected = {r['task'] for r in chosen}
    reserve = [r['task'] for r in candidates if r['task'] not in selected]
    assert len(chosen) == len(selected) == 6 and len(reserve) == 47
    out = {'scope': 'Development reference feasibility only; two tasks per required-shift level, distinct goal sequence proxies within level. Candidates are metadata-validated before reference review. This is no confirmatory test set.',
           'seed': SEED, 'catalog_sha256': sha(source.read_bytes()), 'tasks': chosen, 'reserve_no_reference_review': sorted(reserve)}
    save(HERE / 'shortlist.json', out)
    print([(r['task'], r['required_shifts']) for r in chosen])


if __name__ == '__main__':
    shortlist()
