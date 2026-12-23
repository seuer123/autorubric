"""Pin AgentChangeBench's public airline and retail source objects without running code."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
from time import sleep
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


HERE = Path(__file__).resolve().parent
REPOSITORY = 'Maniktherana/AgentChangeBench'
REVISION = '22f2cec4ac0ec6c4d68b2fab856da78054c8980b'
SIM = 'data/simulations/'
TASKS = 'data/tau2/domains/'
DOMAINS = ('airline', 'retail')
RUNS = ('4o_new_cnew', 'gemini_flash_25_new_cnew', 'sonnet_37_new_cnew', 'qwen25_14b_cnew')


def sha(data):
    return hashlib.sha256(data).hexdigest()


def get(url, limit):
    headers = {'User-Agent': 'thesis-public-trace-inventory', 'Accept-Encoding': 'identity'}
    for attempt in range(3):
        try:
            with urlopen(Request(url, headers=headers), timeout=50) as response:
                raw = response.read(limit + 1)
            break
        except (URLError, TimeoutError) as error:
            if attempt == 2 or isinstance(error, HTTPError) and error.code < 500 and error.code != 429:
                raise
            sleep(1 + attempt)
    if len(raw) > limit:
        raise ValueError(f'Unexpected length for {url}')
    return raw


def pinned_file(meta, cache, online):
    name = meta['path']
    url = f'https://raw.githubusercontent.com/{REPOSITORY}/{REVISION}/{name}'
    p = cache / name
    if not p.exists() and online:
        body = get(url, meta['size'])
        verify_blob(body, meta)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(body)
    raw = p.read_bytes()
    verify_blob(raw, meta)
    return {'path': name, 'bytes': len(raw), 'sha256': sha(raw), 'git_blob': meta['sha'], 'url': url}


def verify_blob(data, meta):
    assert len(data) == meta['size']
    git_oid = hashlib.sha1(f'blob {len(data)}\0'.encode() + data).hexdigest()
    assert git_oid == meta['sha']


def save(path, obj):
    data = (json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2) + '\n').encode()
    if not path.exists():
        path.write_bytes(data)
    if path.read_bytes() != data:
        raise ValueError(f'Immutable result differs: {path}')


def manifest(cache, online):
    tree_url = f'https://api.github.com/repos/{REPOSITORY}/git/trees/{REVISION}?recursive=1'
    tree_file = cache / 'source_tree.json'
    if not tree_file.exists() and online:
        cache.mkdir(parents=True, exist_ok=True)
        tree_file.write_bytes(get(tree_url, 800_000))
    tree_data = tree_file.read_bytes()
    obj = json.loads(tree_data)
    assert obj['sha'] == REVISION and not obj['truncated']
    blobs = {x['path']: x for x in obj['tree'] if x['type'] == 'blob'}
    purposes = {f'{SIM}{domain}_{run}.json': 'run' for domain in DOMAINS for run in RUNS}
    purposes.update({f'{TASKS}{domain}/tasks_{tag}.json': 'task_definition'
                     for domain in DOMAINS for tag in ('new', 'old')})
    purposes.update({p: 'policy' for p in blobs if any(p == f'{TASKS}{d}/policy.md' for d in DOMAINS)})
    total = sum(blobs[p]['size'] for p in purposes)
    assert total <= 70_000_000
    with ThreadPoolExecutor(max_workers=4) as workers:
        receipts = list(workers.map(lambda p: pinned_file(blobs[p], cache, online), sorted(purposes)))
    result = {'source': REPOSITORY, 'revision': REVISION, 'tree_url': tree_url, 'tree_sha256': sha(tree_data),
              'network_file_bytes': total,
              'files': [{**row, 'purpose': purposes[row['path']]} for row in receipts],
              'scope': 'Only four preselected configuration names per airline and retail. Candidate new cases must match the published new lists and the exact embedded scene. No outcomes are used to select archives. No benchmark code executed.'}
    save(HERE / 'source_manifest.json', result)
    print(f'Pinned {len(receipts)} objects / {total} bytes', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cache', type=Path)
    parser.add_argument('--fetch', action='store_true')
    a = parser.parse_args()
    manifest(a.cache, a.fetch)
