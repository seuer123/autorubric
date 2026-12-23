"""Verify original record-byte digests and count allowable Support additions without decoding archive payloads."""
import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
COHORT = EXP / 'scale_v3_dev/next_cohort'
CACHE = Path('/Users/wangxiangyuan/Documents/Codex/2026-11-30/zhe/work/tau-dec-cache')
MODELS = ('gpt-4o', 'sonnet-35-new')
MARK = re.compile(rb'(?m)^  \{\n    "task_id": (\d+),')
TRIAL = re.compile(rb'(?m)^    "trial": (\d+)(?:,)?$')
COMMIT = '59a200c6d575d595120f1cb70fea53cef0632f6b'


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def write_or_verify(path, payload, create):
    data = (json.dumps(payload, indent=2, ensure_ascii=False) + '\n').encode()
    if create and not path.exists():
        path.write_bytes(data)
    assert path.read_bytes() == data, path


def model_counts(rows):
    counts = Counter(r['model'] for r in rows)
    return {m: counts[m] for m in MODELS}


def verify_archives(manifest, candidates, tasks, cache):
    # Whole-archive bytes are hashed as opaque data. Only ID headers are scanned;
    # precisely the 216 in-scope slices are hashed, and only their trial integer is read.
    blobs = {}
    for source in manifest:
        name = Path(source['path']).name
        assert source['commit_sha'] == COMMIT and source['git_blob_verified']
        data = (cache / name).read_bytes()
        assert len(data) == source['bytes'] and digest(data) == source['sha256']
        git = hashlib.sha1(f'blob {len(data)}\0'.encode() + data).hexdigest()
        assert git == source['git_blob_sha']
        model, domain = name[:-5].rsplit('-', 1)
        assert model in MODELS and domain in ('retail', 'airline')
        starts = list(MARK.finditer(data))
        target = {r['index']: r for r in candidates if r['file'] == name}
        verified = set()
        for i, marker in enumerate(starts):
            task = f'tau-{domain}-' + marker[1].decode('ascii')
            if task not in tasks:
                continue
            stop = starts[i+1].start() if i+1 < len(starts) else len(data)
            start = marker.start() + 2
            end = data.rindex(b'\n  }', start, stop) + 4
            trial = TRIAL.findall(data, start, end)
            entry = target[i]
            assert len(trial) == 1 and int(trial[0]) == entry['trial']
            assert task == entry['task'] and model == entry['model']
            assert digest(memoryview(data)[start:end]) == entry['native_sha256']
            verified.add(i)
        assert verified == set(target)
        blobs[name] = {'source_url':source['url'], 'git_blob_sha':git,
                       'file_sha256':source['sha256'], 'bytes':len(data),
                       'in_scope_native_rows_rehashed':len(verified)}
    assert len(blobs) == 4
    return blobs


def run(cache, create):
    split_path = COHORT / 'split.lock.json'
    role_path = COHORT / 'source_rows.json'
    candidates_path = COHORT / 'candidate_runs.json'
    auditor_path = COHORT / 'audit.json'
    source_path = EXP / 'scale_v1/tool/source_manifest.json'
    policy_scope_path = EXP / 'scale_v9_dev/policy_selector/plan.json'
    lock_path = COHORT / 'materials.lock.json'
    lock = read(lock_path)['files']
    for path in (split_path, role_path, candidates_path, auditor_path):
        assert digest(path.read_bytes()) == lock[path.name]
    splits = read(split_path)
    assert digest(source_path.read_bytes()) == splits['inputs']['scale_v1/tool/source_manifest.json']
    tasks = [r['task_id'] for r in splits['selection']]
    scope = read(policy_scope_path)['inputs']
    assert len(tasks) == len(set(tasks)) == 18
    assert set(tasks) == {Path(k).stem for k in scope}
    roles = read(role_path)
    candidates = read(candidates_path)
    previous = {r['task']:r for r in read(auditor_path)['allocations']}
    assert {r['task_id'] for r in roles} == {r['task'] for r in candidates} == set(previous) == set(tasks)
    sources = verify_archives(read(source_path), candidates, set(tasks), cache)
    index = {(r['file'],r['index']):r for r in candidates}
    assert len(index) == len(candidates) == 216 and len(roles) == 180
    all_fps = Counter(r['visible_sha256'] for r in candidates)
    role_fps = {r['visible_fingerprint'] for r in roles}
    assert len(role_fps) == 180
    rows = []
    for task in tasks:
        scope_rows = [r for r in candidates if r['task'] == task]
        originals = [r for r in roles if r['task_id'] == task]
        trained = [r for r in originals if r['role'] == 'support']
        held = [r for r in originals if r['role'] == 'query']
        assert len(held) == 2 and len(trained) == 8 and len(originals) == 10
        assert len(scope_rows) == 12 and len(held) == len({r['model'] for r in held})
        trial_mask = {r['trial'] for r in held}
        assert not trial_mask & {r['trial'] for r in trained}
        native = {r['source_object_bytes_sha256'] for r in originals}
        for r in originals:
            src = index[r['source_file'],r['source_index']]
            assert (r['source_object_bytes_sha256'], r['visible_fingerprint'], r['opaque_source_scenario_sha256'], r['trial'], r['model'], r['task_id']) == (src['native_sha256'], src['visible_sha256'], src['scenario_sha256'], src['trial'], src['model'], src['task'])
            assert src['terminal_eligible']
        scenes = {r['scenario_sha256'] for r in scope_rows}
        assert len(scenes) == 1 and previous[task]['prior_visible_fingerprint_collisions'] == 0
        extra = []
        for r in scope_rows:
            if r['native_sha256'] in native:
                continue
            reasons = []
            if r['trial'] in trial_mask:
                reasons.append('held_trial_number')
            if not r['terminal_eligible']:
                reasons.append(r['terminal_reason'])
            if r['visible_sha256'] in role_fps or all_fps[r['visible_sha256']] > 1:
                reasons.append('visible_fingerprint_collision')
            extra.append({**r,'eligible':not reasons,'exclusions':reasons})
        assert len(extra) == 2
        eligible = [r for r in extra if r['eligible']]
        by_model = model_counts(eligible)
        current = model_counts(trained)
        rows.append({'task_id':task,'original_source_counts':model_counts(scope_rows),
                     'fixed_support_counts':current,'fixed_query':held,
                     'quarantined_query_trials':sorted(trial_mask),
                     'last_two_records':extra,'eligible_additions_by_model':by_model,
                     'balanced_increment_quota_each_model':min(by_model.values()),
                     'max_support_if_one_from_each_per_increment':8+2*min(by_model.values()),
                     'max_support_if_allow_single_model_growth':8+len(eligible),
                     'max_support_for_strictly_equal_model_counts_reselect_subset':2*min(current[m]+by_model[m] for m in MODELS)})
    summary = {'tasks':len(rows),'initial_support_per_task':8,'held_queries_unchanged':len([r for r in roles if r['role']=='query']),
               'total_candidates_at_source':len(candidates),'distinct_native_bytes':len({r['native_sha256'] for r in candidates}),
               'distinct_normalized_visible_digests_from_historical_index':len(all_fps),
               'unassigned_records':sum(len(r['last_two_records']) for r in rows),
               'eligible_by_model':{m:sum(r['eligible_additions_by_model'][m] for r in rows) for m in MODELS},
               'tasks_balanced_two_track_increment':sum(r['balanced_increment_quota_each_model']>0 for r in rows),
               'unbalanced_support_caps':dict(Counter(str(r['max_support_if_allow_single_model_growth']) for r in rows)),
               'balanced_reselected_subset_caps':dict(Counter(str(r['max_support_for_strictly_equal_model_counts_reselect_subset']) for r in rows)),
               'four_archive_hashes_and_all_target_record_hashes_recomputed':True,
               'trajectory_payloads_decoded':0,'network_requests':0,'model_calls':0}
    report = {'scope':'Existing conditional_v2 development tasks. Historical metadata supplies visible fingerprints and eligibility. Anonymized visible material, any original Query body, and sibling outcome/ground truth fields are never decoded. No pool or role modified. Distinct visible fingerprints rule out exact normalized copies under the historical projection; they do not prove statistical independence.',
              'source_commit':COMMIT,'verified_cached_sources':sources,'summary':summary,'tasks':rows}
    write_or_verify(HERE/'inventory.json', report, create)
    paths = [HERE/'inventory.py', HERE/'inventory.json', HERE/'README.md', lock_path, split_path,
             role_path, candidates_path, auditor_path, source_path, policy_scope_path]
    receipt = {'stage':'Capacity-only offline census; no admission of expanded Support, no selector run',
               'files':{str(p.relative_to(EXP)):digest(p.read_bytes()) for p in paths}}
    write_or_verify(HERE/'delivery.lock.json',receipt,create)
    print(json.dumps(summary, indent=2))
    print('delivery SHA256', digest((HERE/'delivery.lock.json').read_bytes()))


if __name__ == '__main__':
    cli = argparse.ArgumentParser()
    cli.add_argument('--cache', type=Path, default=CACHE)
    cli.add_argument('--create', action='store_true')
    args = cli.parse_args()
    run(args.cache,args.create)
