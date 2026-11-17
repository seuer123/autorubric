#!/usr/bin/env python3
"""Public source availability audit; never calls a model or runs a benchmark.

Outputs separate reference annotations from generator-safe metadata. Re-running
with --offline recomputes all counts from saved sources and performs no network IO.
"""
import argparse
import collections
import csv
import datetime
import hashlib
import io
import json
from pathlib import Path
import subprocess
import urllib.parse

ARB_REV = 'b6d17e646009d6cb63d5dd7be78807b680693f61'
ARB_BASE = 'https://huggingface.co/datasets/McGill-NLP/agent-reward-bench/resolve/' + ARB_REV + '/'

def sha(b):
    return hashlib.sha256(b).hexdigest()

def save_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', type=Path, required=True)
    ap.add_argument('--offline', action='store_true')
    args = ap.parse_args()
    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    manifest_path = out / 'source_manifest.json'
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {'assessment_date': '2026-11-17', 'purpose': 'Data feasibility audit, not an effectiveness experiment', 'sources': []}

    def fetch(name, url, dest=None, revision=None):
        if args.offline:
            if dest is None:
                raise RuntimeError('Offline fetch requires an existing file')
            return (out / dest).read_bytes()
        command = ['curl', '--silent', '--show-error', '--fail', '--location', '--max-time', '35', '--max-filesize', '16000000', url]
        proc = subprocess.run(command, capture_output=True)
        record = {'name': name, 'url': url, 'retrieved_at_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(), 'revision': revision, 'saved_path': dest, 'model_api_calls': 0}
        if proc.returncode:
            record.update({'status': 'failed', 'error': proc.stderr.decode(errors='replace')[:1000]})
            manifest['sources'].append(record)
            save_json(manifest_path, manifest)
            raise RuntimeError(name + ': ' + record['error'])
        raw = proc.stdout
        record.update({'status': 'ok', 'bytes': len(raw), 'sha256': sha(raw)})
        manifest['sources'].append(record)
        if dest:
            path = out / dest
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
        save_json(manifest_path, manifest)
        return raw

    # These contain labels and must not be read by rubric generators.
    arb_ann_path = 'restricted_reference/arb_annotations.csv'
    cua_ann_path = 'restricted_reference/cua_annotations.json'
    if not args.offline:
        fetch('ARB annotation CSV', ARB_BASE + 'data/annotations.csv', arb_ann_path, ARB_REV)
        fetch('ARB official split', ARB_BASE + 'data/splits.csv', 'sources/arb_splits.csv', ARB_REV)
        fetch('ARB complete tasks', ARB_BASE + 'data/complete_task_ids.csv', 'sources/arb_complete_task_ids.csv', ARB_REV)
        fetch('ARB terms', ARB_BASE + 'README.md', 'sources/arb_dataset_card.md', ARB_REV)
        info = json.loads(fetch('ARB file index', 'https://huggingface.co/api/datasets/McGill-NLP/agent-reward-bench/revision/' + ARB_REV, revision=ARB_REV))
        cleaned = sorted(s['rfilename'] for s in info['siblings'] if s['rfilename'].startswith('cleaned/') and s['rfilename'].endswith('.json'))
        save_json(out / 'sources/arb_cleaned_paths.json', {'revision': ARB_REV, 'paths': cleaned, 'gated': info.get('gated')})

        cua_commit = json.loads(fetch('CUARewardBench commit', 'https://api.github.com/repos/Tencent/CUARewardBench/commits/main'))['sha']
        cua_base = 'https://raw.githubusercontent.com/Tencent/CUARewardBench/' + cua_commit + '/'
        for name, source, target in [
            ('CUA annotations', 'data/annotations/cuarewardbench-v0.4.json', cua_ann_path),
            ('CUA data card', 'docs/dataset_card.md', 'sources/cua_dataset_card.md'),
            ('CUA annotation protocol', 'docs/annotation_protocol.md', 'sources/cua_annotation_protocol.md'),
            ('CUA download script', 'scripts/download_data.sh', 'sources/cua_download_data.sh.txt'),
        ]:
            fetch(name, cua_base + source, target, cua_commit)
        osworld = json.loads(fetch('OSWorld trajectory root', 'https://huggingface.co/api/datasets/xlangai/ubuntu_osworld_verified_trajs/tree/main'))
        save_json(out / 'sources/osworld_archive_index.json', [{'path': x['path'], 'type': x['type'], 'size': x['size']} for x in osworld])
        for name, url, path in [
            ('DABStep dataset card', 'https://huggingface.co/datasets/adyen/DABstep/raw/main/README.md', 'sources/dabstep_dataset_card.md'),
            ('DSBench readme', 'https://raw.githubusercontent.com/LiqiangJing/DSBench/main/README.md', 'sources/dsbench_readme.md'),
            ('DSBench file tree', 'https://api.github.com/repos/LiqiangJing/DSBench/git/trees/main?recursive=1', 'sources/dsbench_file_tree.json'),
        ]:
            try:
                fetch(name, url, path)
            except RuntimeError:
                pass

    rows = list(csv.DictReader(io.StringIO((out / arb_ann_path).read_text())))
    splits = list(csv.DictReader(io.StringIO((out / 'sources/arb_splits.csv').read_text())))
    complete = list(csv.DictReader(io.StringIO((out / 'sources/arb_complete_task_ids.csv').read_text())))
    run_fields = ('benchmark', 'task_id', 'model_name', 'exp_name')
    runs = collections.defaultdict(list)
    tasks = collections.defaultdict(set)
    for r in rows:
        runs[tuple(r[k] for k in run_fields)].append(r)
        tasks[(r['benchmark'], r['task_id'])].add(r['model_name'])
    split_tasks = collections.defaultdict(set)
    for r in splits:
        split_tasks[r['task_id']].add(r['split'])
    split_counts = collections.Counter((r['benchmark'], r['split']) for r in splits)
    coverage = {}
    for bench in sorted({r['benchmark'] for r in rows}):
        coverage[bench] = dict(collections.Counter(len(v) for (b,t),v in tasks.items() if b == bench))
    clean_paths = json.loads((out / 'sources/arb_cleaned_paths.json').read_text())['paths']
    label_disagreement = {field: sum(len({r[field] for r in group}) > 1 for group in runs.values()) for field in ['trajectory_success', 'trajectory_side_effect', 'trajectory_looping']}
    cua = json.loads((out / cua_ann_path).read_text())
    cua_tasks = collections.defaultdict(set)
    for r in cua:
        cua_tasks[(r['task_type'], r['task_id'])].add(r['model_setting'])
    summary = {
        'effectiveness_experiment': False,
        'ARB': {'revision': ARB_REV, 'annotation_rows': len(rows), 'unique_runs': len(runs), 'cleaned_json_files': len(clean_paths), 'all_annotated_task_ids': len(tasks), 'complete_task_rows': len(complete), 'official_split_task_rows': len(splits), 'cross_split_task_ids': sum(len(v)>1 for v in split_tasks.values()), 'official_split_counts': [{'benchmark': b, 'split': s, 'count': n} for (b,s),n in sorted(split_counts.items())], 'model_count_distribution_by_benchmark': coverage, 'multiply_annotated_runs': sum(len(v)>1 for v in runs.values()), 'duplicate_annotation_label_disagreements': label_disagreement},
        'CUARewardBench': {'annotated_trajectories': len(cua), 'unique_task_ids': len(cua_tasks), 'model_setting_count_distribution': dict(collections.Counter(map(len, cua_tasks.values()))), 'count_caveat': 'model_setting can combine model, harness, and step budget; this is not a verified independent-model count'},
        'limitations': ['Counts establish availability, not fairness or effectiveness.', 'WorkArena task IDs can denote templates with different instantiated chart IDs across models.', 'ARB duplicate human labels can disagree; use the official aggregation or a prespecified policy.', 'ARB axtree-only judgments need an observable-text subset; screenshots are required for visual claims.', 'No downloaded screenshots, agents executed, model API calls, or benchmark-effectiveness tests.'],
    }
    save_json(out / 'availability_summary.json', summary)
    safe_runs = [dict(zip(run_fields, k)) for k in sorted(runs)]
    save_json(out / 'run_metadata_without_labels.json', safe_runs)
    dev_tasks = []
    for r in splits:
        if r['split'] != 'dev':
            continue
        task_id = r['task_id']
        run_list = [m for m in safe_runs if m['task_id'] == task_id]
        dev_tasks.append({**r, 'models': sorted({m['model_name'] for m in run_list}), 'paths': [p for p in clean_paths if p.endswith('/' + task_id + '.json')]})
    save_json(out / 'official_dev_tasks_without_labels.json', dev_tasks)

    # Two task IDs selected for schema/instance consistency, never by success.
    if not args.offline:
        example_task = 'webarena.177'
        candidate_paths = [p for p in clean_paths if p.endswith('/' + example_task + '.json')]
        samples = []
        for path in candidate_paths[:1]:
            try:
                raw = fetch('ARB text observation schema sample', ARB_BASE + urllib.parse.quote(path, safe='/'), revision=ARB_REV)
                d = json.loads(raw)
                sample = {k:d.get(k) for k in ('benchmark','agent','model','experiment','goal','seed')}
                sample['source_path'] = path
                sample['original_step_count'] = len(d['steps'])
                sample['step_keys'] = [k for k in d['steps'][0] if k not in ('reasoning','stats')]
                sample['steps_excerpt'] = [{k: (v[:1600] if k == 'axtree' else v) for k,v in step.items() if k in ('num','action','axtree','url','open_pages_urls','focused_element','last_action_error','screenshot_path')} for step in d['steps'][:1]]
                sample['omissions'] = 'Excluded reasoning, stats, summary_info/rewards. Only first-step schema excerpt, not a complete experiment input.'
                samples.append(sample)
            except RuntimeError:
                pass
        save_json(out / 'schema_samples_without_reasoning_or_rewards.json', samples)
    (out / 'restricted_reference' / 'README.md').write_text('# Reference-only source annotations\n\nThese files contain independent human/reference labels. Rubric generators, task-selection procedures, and model judges must not read this directory. The audit script reads them only to compute coverage and duplicate-label counts. This directory is a logical boundary, not an OS-enforced sandbox. No labels were used to choose tasks for an effectiveness experiment, and no such experiment was run.\n')
    print(json.dumps(summary, ensure_ascii=False, indent=2))

if __name__ == '__main__':
    main()
