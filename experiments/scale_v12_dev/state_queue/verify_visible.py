"""Inspect only the 64 fixed public conversation sections and transport metadata."""

import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys
from zipfile import ZipFile
from contextlib import ExitStack

from register import CATALOG, EXPECTED, HERE, digest, register


SOURCE = CATALOG.parent
sys.path.insert(0, str(SOURCE))
from case_probe import named_sections


EXPECTED_ARCHIVES = {
    48: '0f48f64320c62960a7847e583d884cf7b1a644398abb5e44845ffce1eab4cc25',
    51: '940ce006f20a8440753a60f1f912def24f1d690132fa179034f6f4260dceca9a',
}
EXPECTED_MODELS = {48: 'gpt-5.4', 51: 'gpt-5.4-nano'}
PROTOCOL = 'state_bench_v0.8.0_gpt54'
FIELDS = ('task_id', 'agent_model', 'evaluation_protocol_id', 'simulator_prompt_hash', 'conversation')
INTERNAL = {'retrieve_learnings', 'record_learning', 'save_learning', 'list_learnings', 'store_learning'}


def canonical(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()


def scan(raw, tools):
    index = named_sections(raw)
    value = {k: json.loads(raw[index[k][0]:index[k][1]]) for k in FIELDS}
    transcript = value.pop('conversation')
    messages = []
    visible_calls = Counter()
    internal_calls = Counter()
    undeclared_calls = Counter()
    statuses = Counter()
    malformed_calls = 0
    natural_stop = False
    for pos, turn in enumerate(transcript):
        role = turn['role']
        assert role in ('user', 'assistant')
        assert turn.get('content') is None or isinstance(turn['content'], str)
        words = turn.get('content') or ''
        if role == 'user' and words.strip() == '[TASK_DONE]' and pos == len(transcript) - 1:
            natural_stop = True
            continue
        allowed = []
        for call in turn.get('tool_calls') or []:
            name = call.get('name')
            if name in INTERNAL:
                internal_calls[name] += 1
                continue
            if name not in tools:
                undeclared_calls[str(name)] += 1
                continue
            if role != 'assistant' or not isinstance(call.get('arguments'), dict) or 'result' not in call or call['result'] is None:
                malformed_calls += 1
                continue
            allowed.append({k: call[k] for k in ('name', 'arguments', 'result')})
            visible_calls[name] += 1
            if isinstance(call['result'], dict) and isinstance(call['result'].get('status'), str):
                statuses[call['result']['status']] += 1
        if words or allowed:
            messages.append({'role': role, 'content': words, 'tool_calls': allowed})
    encoded = canonical(messages)
    value.update(visible_sha256=digest(encoded), visible_bytes=len(encoded), natural_stop=natural_stop,
                 utterance_roles=dict(Counter(m['role'] for m in messages if m['content'])),
                 public_calls=dict(visible_calls), internal_calls_not_projected=dict(internal_calls),
                 undeclared_calls_not_projected=dict(undeclared_calls), malformed_public_calls=malformed_calls,
                 api_receipt_status_counts=dict(statuses))
    return value


def inspect(cache):
    queue = json.loads((HERE / 'queue.json').read_bytes())
    assert queue == register()
    cat_bytes = CATALOG.read_bytes()
    assert digest(cat_bytes) == EXPECTED
    catalog = json.loads(cat_bytes)
    release_file = SOURCE / 'release_sources.json'
    release = json.loads(release_file.read_bytes())
    archive_by_task = {row['task']: row for row in catalog['catalog']}
    pinned_tools = release['accessed_sources']['public_tools']
    official_tools = (cache / 'customer_tools.py.txt').read_bytes()
    assert digest(official_tools) == pinned_tools['sha256']
    public_names = {m.decode() for m in re.findall(rb'"name"\s*:\s*"([a-z_0-9]+)"', official_tools)}
    assert {'get_order', 'get_policies', 'process_exchange'} <= public_names and not public_names & INTERNAL
    archive_rows = {}
    groups = []
    with ExitStack() as stack:
        zips = {}
        for row in catalog['archives']:
            issue = row['issue']
            path = cache / f'submission-{issue}.zip'
            data = path.read_bytes()
            assert len(data) == row['size'] and digest(data) == EXPECTED_ARCHIVES[issue]
            for window in row['ranges']:
                assert digest(data[window['offset']:window['offset'] + window['bytes']]) == window['sha256']
            zips[issue] = stack.enter_context(ZipFile(path))
            archive_rows[issue] = {'sha256': digest(data), 'bytes': len(data), 'source': row['archive']}
        for task in queue['queue']:
            archive = archive_by_task[task['id']]
            shots = []
            for role in task['roles']:
                issue, trial = role['submission'], role['trial']
                declared = archive['member_locators'][str(issue)][trial - 1]
                blob = zips[issue].read(declared['member'])
                assert len(blob) == declared['uncompressed_bytes']
                shot = scan(blob, public_names)
                assert shot['task_id'] == task['id'] and shot['agent_model']['model_name'] == EXPECTED_MODELS[issue]
                shots.append({**role, **shot, 'source_member': declared['member'], 'source_member_sha256': digest(blob)})
            questions = [shot for shot in shots if shot['role'] == 'Q']
            reasons = []
            if len({s['visible_sha256'] for s in shots}) != len(shots):
                reasons.append('visible_duplicates')
            if {s['evaluation_protocol_id'] for s in shots} != {PROTOCOL} or len({s['simulator_prompt_hash'] for s in shots}) != 1:
                reasons.append('different_simulator_or_protocol')
            if any(s['undeclared_calls_not_projected'] or s['malformed_public_calls'] for s in shots):
                reasons.append('unresolved_call_schema')
            if any(not s['utterance_roles'].get('user') or not s['utterance_roles'].get('assistant') for s in shots):
                reasons.append('no_public_dialogue')
            if any(not s['natural_stop'] for s in questions):
                reasons.append('query_completion_not_yet_verified')
            groups.append({'id': task['id'], 'title_proxy': task['title_proxy'], 'registration': release['release_test_task_and_fixture_git_blob_pins'][task['id']],
                           'structural_signals': reasons, 'shots': shots})
    total = Counter(k for group in groups for k in group['structural_signals'])
    return {'checked': len(groups), 'public_trajectory_sections': sum(len(g['shots']) for g in groups),
            'all_structural_checks_passed': sum(not group['structural_signals'] for group in groups),
            'signals': dict(total), 'groups': groups, 'public_business_tools': sorted(public_names),
            'release_sources_sha256': digest(release_file.read_bytes()), 'archive_receipts': archive_rows,
            'read_top_level_values': list(FIELDS), 'publisher_grades_and_state_diff_values_decoded': 0,
            'status': 'Structural only. Raw run logs do not hash the actual starting environment. Source policy applicability and independent endpoint references still require per-task review. Raw turns and outputs were not retained in this directory.'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cache', type=Path)
    parser.add_argument('--create', action='store_true')
    args = parser.parse_args()
    result = inspect(args.cache)
    output = HERE / 'structure.json'
    content = (json.dumps(result, sort_keys=True, ensure_ascii=False, indent=2) + '\n').encode()
    if args.create and not output.exists():
        output.write_bytes(content)
    if output.read_bytes() != content:
        raise ValueError('Archived structure audit differs')
    print(json.dumps({k: result[k] for k in ('checked', 'public_trajectory_sections', 'all_structural_checks_passed', 'signals')}, ensure_ascii=False))
