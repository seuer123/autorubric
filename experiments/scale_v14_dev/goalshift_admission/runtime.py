"""Check whether archived airline runs point to identical public environment objects."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from urllib.error import HTTPError, URLError

from fetch import HERE, REPOSITORY, get, save, sha


FILES = (
    'data/tau2/domains/airline/db_new.json',
    'data/tau2/domains/airline/db_old.json',
    'data/tau2/domains/airline/policy.md',
    'src/tau2/domains/airline/data_model.py',
    'src/tau2/domains/airline/tools.py',
    'src/tau2/domains/airline/environment.py',
)


def tree(commit, cache, online):
    source = f'https://api.github.com/repos/{REPOSITORY}/git/trees/{commit}?recursive=1'
    p = cache / f'{commit}.json'
    if online and not p.exists():
        try:
            body = get(source, 850_000)
            raw = json.loads(body)
            response = {'status': 'available', 'tree_sha256': sha(body), 'tree': raw}
        except HTTPError as error:
            response = {'status': 'http_error', 'http_status': error.code}
        except (URLError, TimeoutError) as error:
            response = {'status': 'network_error', 'error_class': type(error).__name__}
        save(p, response)
    receipt = json.loads(p.read_bytes())
    row = {'reported_commit': commit, 'public_tree_url': source, 'receipt_sha256': sha(p.read_bytes()),
           'status': receipt['status']}
    if receipt['status'] != 'available':
        return {**row, **receipt}
    parsed = receipt['tree']
    if parsed['truncated']:
        return {**row, 'status': 'truncated_tree'}
    index = {x['path']: x['sha'] for x in parsed['tree'] if x['type'] == 'blob'}
    return {**row, 'git_tree_oid': parsed['sha'], 'files': {p: index.get(p) for p in FILES}}


def audit(cache, online):
    index = json.loads((HERE / 'catalog.json').read_bytes())
    commits = sorted({r['runtime_git_commit'] for r in index['by_archive'] if r['domain'] == 'airline'})
    assert len(commits) == 4
    destination = cache / 'runtime_trees'
    if online:
        destination.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=4) as workers:
        rows = list(workers.map(lambda c: tree(c, destination, online), commits))
    fields = {name: [r.get('files', {}).get(name) for r in rows] for name in FILES}
    identical = [name for name, hashes in fields.items() if len(set(hashes)) == 1 and hashes[0]]
    result = {'recorded_runtime_commits': rows, 'four_way_identical_paths': identical,
              'all_six_paths_available_and_equal': set(identical) == set(FILES),
              'limitations': 'Public Git trees bind available version objects, not actual runtime state after restoration. Missing runtime path or repository access stays unresolved; never substitute the publication commit.'}
    save(HERE / 'runtime.json', result)
    print([(x['reported_commit'][:8], x['status'], x.get('http_status')) for x in rows], len(identical), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cache', type=Path)
    parser.add_argument('--fetch', action='store_true')
    a = parser.parse_args()
    audit(a.cache, a.fetch)
