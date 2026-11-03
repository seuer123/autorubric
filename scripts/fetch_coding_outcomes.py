"""Fetch upstream functional outcomes AFTER generation freezes; no model calls.

These are published benchmark results, not locally re-executed tests. Never used
to generate rubrics, choose tasks, judge process, or repair model silver labels.
"""
import concurrent.futures
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from prepare_coding_jobs import load, save, sha

OUT = ROOT / 'experiments/coding_pilot'
DATA = ROOT / 'research/coding_pilot'


def acquire(row):
    task, model = row['instance_id'], row['model']
    base = row['native_source_url'].split('/trajs/')[0] + '/logs/' + task + '/'
    destination = OUT / 'upstream_outcomes' / task / model
    destination.mkdir(parents=True, exist_ok=True)
    artifacts, errors = {}, []
    for name in ['report.json', 'patch.diff']:
        url = base + name
        try:
            p = destination / name
            if not p.exists():
                content = urllib.request.urlopen(url, timeout=40).read()
                p.write_bytes(content)
            else:
                content = p.read_bytes()
            artifacts[name] = {'url': url, 'sha256': hashlib.sha256(content).hexdigest(), 'bytes': len(content)}
        except Exception as exc:
            errors.append({'url': url, 'error': str(exc)})
    outcome, matched = None, False
    if 'report.json' in artifacts:
        report = load(destination / 'report.json')
        item = report.get(task, report)
        outcome = item.get('resolved') if isinstance(item.get('resolved'), bool) else None
    if 'patch.diff' in artifacts:
        patch = (destination / 'patch.diff').read_bytes()
        visible = load(DATA / row['visible_path'])['final_patch'].encode('utf-8')
        matched = patch == visible
    return {'task_id': task, 'model': model, 'published_resolved': outcome,
            'patch_bytes_match_trajectory': matched,
            'usable_resolved': outcome if matched else None,
            'artifacts': artifacts, 'errors': errors}


def main():
    plan = load(DATA / 'selection_plan_final.json')
    tasks = [t['instance_id'] for t in plan['tasks'] if t['split'] == 'test']
    freezes = {}
    for task in tasks:
        p = OUT / 'freezes' / (task + '.json')
        freeze = load(p)
        for method, metadata in freeze['methods'].items():
            assert sha(OUT / 'jobs/generation' / task / method / 'output.json') == metadata['output_sha256']
        freezes[task] = sha(p)
    note = OUT / 'upstream_outcomes_protocol.json'
    if not note.exists():
        save(note, {'status': 'supplementary_check_declared_after_generation_freeze_before_outcome_fetch',
            'generation_freezes': freezes,
            'selection': 'all 24 frozen test Query records; no outcomes used to choose data',
            'use': 'Published functional benchmark outcome only; require exact prediction patch match. Separate from model-silver process labels.',
            'non_claims': ['No local test replay', 'No hidden tests or outcomes in generation or judge packets', 'No inference of process compliance from resolved flag'],
            'comparison': 'For each frozen rubric/query: any functional violated => failure; all functional satisfied or na with at least one satisfied => success; otherwise abstain. Report success false-reject and failure false-pass with zero denominators as unavailable.'})
    selected = [t for t in plan['trajectories'] if t['instance_id'] in tasks and t['role'] == 'query']
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        rows = list(pool.map(acquire, selected))
    save(OUT / 'upstream_outcomes.json', {'reference_kind': 'published_benchmark_functional_outcome',
        'not_local_reexecution': True, 'generation_freezes': freezes, 'records': rows,
        'available': sum(r['usable_resolved'] is not None for r in rows),
        'limitations': ['Only tests represented in upstream evaluation; not full functional truth.',
                       'Predicted success projection is supplementary and coarse; rubric may cover only part of functionality.']})
    print(json.dumps({'records': len(rows), 'available': sum(r['usable_resolved'] is not None for r in rows),
                      'matched': sum(r['patch_bytes_match_trajectory'] for r in rows),
                      'resolved': sum(r['usable_resolved'] is True for r in rows)}, ensure_ascii=False))


if __name__ == '__main__':
    main()
