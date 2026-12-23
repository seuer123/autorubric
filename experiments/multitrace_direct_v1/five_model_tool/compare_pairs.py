"""Apply the existing same-target receipt selector to the five-model development pool."""

from collections import Counter
from itertools import chain
from pathlib import Path
import sys

from prepare import HERE, V68, prior, validate_sources


sys.path.insert(0, str(V68.parents[1] / 'scale_v60_dev/multiverse_admission'))
import support_lane as selector


def checked_rows(directory):
    lock = prior.read(directory / 'material.lock.json')['files']
    for name, expected in lock.items():
        path = (directory / name).resolve()
        if not path.is_relative_to(directory) or prior.digest(path) != expected:
            raise ValueError('Support material differs from its seal')
    return prior.read(directory / 'manifest.json')['rows']


def compare():
    validate_sources()
    roots = (V68 / 'support', HERE / 'support')
    registry = prior.read(HERE / 'registry.json')
    paths = {(root, r['task'], r['slot']): r['packet'] for root in roots for r in checked_rows(root) if r['status'] == 'ready'}
    rows = []
    for record in registry['rows']:
        task = record['task']
        tracks = {slot: prior.read(root / name) for (root, candidate, slot), name in paths.items() if candidate == task}
        row = {'task': task, 'ready_tracks': sorted(tracks)}
        if len(tracks) == 5 and len({record['roles'][slot]['model'] for slot in tracks}) == 5:
            selector.SLOTS = tuple(slot for slot in sorted(tracks) if slot != 'S5')
            old = selector.choose(task, {slot: tracks[slot] for slot in selector.SLOTS})
            selector.SLOTS = tuple(sorted(tracks))
            new = selector.choose(task, tracks)
            row.update(old_pairs={key: old[key] for key in ('coverage', 'candidate')}, **new)
        rows.append(row)
    ready = [r for r in rows if 'coverage' in r]
    stats = {'registered_tasks': len(rows), 'complete_five_model_pools': len(ready),
             'audited_pairs': sum(len(r['all_pairs']) for r in ready),
             'coverage_changed_from_four': sum(r['coverage'] != r['old_pairs']['coverage'] for r in ready),
             'fifth_model_in_coverage': sum('S5' in r['coverage'] for r in ready),
             'fifth_model_in_candidate': sum('S5' in r['candidate'] for r in ready),
             'candidate_changed_from_coverage': sum(r['candidate'] != r['coverage'] for r in ready),
             'random_changed_from_coverage': sum(r['random'] != r['coverage'] for r in ready),
             'added_contrast_types': dict(Counter(chain.from_iterable(r['added_classes'] for r in ready)))}
    prior.seal(HERE / 'selection.json', {'scope': 'Support only, reuse historical same-target contrast and identical tool/outcome coverage constraints. A witness is an observed distinction, not an outcome or policy label.',
               'selector_source_sha256': prior.digest(Path(selector.__file__)),
               'materials_sha256': [prior.digest(root / 'material.lock.json') for root in roots], 'summary': stats, 'rows': rows})
    print(stats, flush=True)


if __name__ == '__main__':
    compare()
