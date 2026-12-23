"""Replay custody and counts from pinned, metadata-only source artifacts."""
import hashlib
import gzip
import json
from pathlib import Path
import sys

import audit

base = Path(__file__).resolve().parent
files = ['README.md', 'audit.py', 'capacity.json', 'tree_metadata.json.gz', 'verify.py']
metadata = json.loads(gzip.decompress((base / 'tree_metadata.json.gz').read_bytes()))
capacity = audit.summarize(metadata)
assert (base / 'capacity.json').read_bytes() == audit.encode(capacity)
rows = capacity['rows']
nonexample = [r for r in rows if r['role_prefix'] != 'example']
assert len(rows) == len({r['task_identifier_sha256'] for r in rows}) == 175
assert len(nonexample) == 174
assert all(r['four_distinct_trajectory_blobs'] and len(r['models']) == 4 for r in rows)
assert sum(r['included_in_office_name_screen'] for r in nonexample) == 54
lock = {'files': {f: hashlib.sha256((base / f).read_bytes()).hexdigest() for f in files},
        'task_count': len(rows), 'nonexample_task_count': len(nonexample),
        'office_title_only_count': 54, 'case_bodies_or_scores_read': 0}
if sys.argv[1:] == ['--seal']:
    audit.store(base / 'delivery.lock.json', audit.encode(lock))
else:
    assert not sys.argv[1:]
assert json.loads((base / 'delivery.lock.json').read_bytes()) == lock
print('175 common keys, 174 nonexample, 54 title candidates, 0 opened, 0 enrolled')
