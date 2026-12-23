"""Verify frozen task clocks and opening messages without decoding hidden requirements."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import hashlib
import json
from pathlib import Path
from urllib.request import Request, urlopen
from zipfile import ZipFile

from cohort import HERE, PREVIOUS, SOURCE, digest, named_sections, read, seal


def git_blob(data):
    return hashlib.sha1(f'blob {len(data)}\0'.encode() + data).hexdigest()


def task_config(cache, url, task_id, expected, fetch):
    dest = cache / 'task-input-assets' / f'{task_id}.json'
    if fetch and not dest.exists():
        request = Request(url, headers={'User-Agent': 'STATE-Bench public clock reproducibility audit'})
        with urlopen(request, timeout=20) as response:
            raw = response.read(120_001)
        assert len(raw) <= 120_000 and git_blob(raw) == expected
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(raw)
    raw = dest.read_bytes()
    assert git_blob(raw) == expected
    keys = named_sections(raw)
    values = {k: json.loads(raw[keys[k][0]:keys[k][1]]) for k in ('task_id', 'now', 'task_env_path', 'opening_message')}
    assert values['task_id'] == task_id and values['task_env_path'] == f'state_bench/domains/customer_support/task_envs/{task_id}.json'
    assert isinstance(values['opening_message'], str) and values['opening_message']
    assert isinstance(values['now'], str) and datetime.fromisoformat(values['now'])
    return {'task': task_id, 'clock': values['now'], 'fixture_path': values['task_env_path'],
            'opening_sha256': digest(values['opening_message'].encode()), 'task_fixture_blob': expected,
            'task_input_sha256': digest(raw), 'task_input_bytes': len(raw), 'source': url}


def calculate(cache, fetch):
    release = read(SOURCE / 'release_sources.json')
    group_map = {g['id']: g for src in (PREVIOUS / 'structure.json', HERE / 'structure.json') for g in read(src)['groups']}
    assert len(group_map) == 32
    prefix = f"https://raw.githubusercontent.com/microsoft/STATE-Bench/{release['revision']}/state_bench/domains/customer_support/tasks/"

    def inspect(t):
        expected = release['release_test_task_and_fixture_git_blob_pins'][t]['tasks']
        return task_config(cache, f'{prefix}{t}.json', t, expected, fetch)

    with ThreadPoolExecutor(max_workers=6) as executor:
        rows = list(executor.map(inspect, sorted(group_map)))
    with ZipFile(cache / 'submission-48.zip') as first, ZipFile(cache / 'submission-51.zip') as second:
        archives = {48: first, 51: second}
        for row in rows:
            matches = 0
            for shot in group_map[row['task']]['shots']:
                raw = archives[shot['submission']].read(shot['source_member'])
                assert digest(raw) == shot['source_member_sha256']
                start, end = named_sections(raw)['conversation']
                opening = json.loads(raw[start:end])[0]
                matches += opening['role'] == 'user' and digest(opening['content'].encode()) == row['opening_sha256']
            row['exact_opening_matches'] = matches
            row['archive_role_count'] = len(group_map[row['task']]['shots'])
    return {'rows': rows, 'counts': {'tasks': len(rows), 'exact_opening_matches': sum(r['exact_opening_matches'] for r in rows),
                                    'role_slots': sum(r['archive_role_count'] for r in rows),
                                    'cached_bytes': sum(r['task_input_bytes'] for r in rows)},
            'interpretation': 'The release harness uses task.now to start the environment and fill the agent prompt. This binds the published clock for the pinned task; it does not prove the initial database archive state or when products changed price. No hidden targets decoded or shown to candidate.'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cache', type=Path)
    parser.add_argument('--fetch', action='store_true')
    parser.add_argument('--create', action='store_true')
    args = parser.parse_args()
    result = calculate(args.cache, args.fetch)
    print(seal(HERE / 'task_clocks.json', result, args.create), json.dumps(result['counts']))
