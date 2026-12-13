"""Freeze metadata for official code references. Never apply or execute patches."""
import argparse
from collections import defaultdict
import csv
import hashlib
import io
import json
import os
from pathlib import Path
from statistics import median
import subprocess
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent
SNAPSHOT = ROOT.parents[1] / 'local_14770_20261213/source/results/comparison'
PRIVATE = ROOT.parent / 'private/coding'
REVISION = 'c104f840cc67f8b6eec6f759ebc8b2693d585d4a'
PARQUET_SHA = 'a45b1fe4e2f0c8390b2b2938ac83e92ed5979000856808f3679c07812e9e6dcd'
PUBLIC_SHA = 'a26fafa3f94d5c0b64318998cb6ec80240ba242ace3904c31938bd3346d4ee5c'
INDEX_SHA = 'e8a96cbf8d55f8e4a0aacec07c5bf927b98e390adaee50acb92fec2a66b12467'
EVIDENCE_SHA = '8278c170c3283c2331fced9d49dac5a8d3b82dbe60c401c68069e7f05a3145b6'
PUBLIC_FIELDS = ('instance_id', 'repo', 'base_commit', 'problem_statement')


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def as_csv(items):
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(items[0]), lineterminator='\n')
    writer.writeheader()
    writer.writerows(items)
    return buf.getvalue().encode()


def numstat(patch, work):
    env = {'PATH': os.environ['PATH'], 'GIT_CONFIG_NOSYSTEM': '1', 'GIT_CONFIG_GLOBAL': os.devnull,
           'GIT_CEILING_DIRECTORIES': str(PRIVATE.resolve())}
    raw = subprocess.run(['git', 'apply', '--numstat', '-z', '-'], input=patch.encode(),
                         cwd=work, env=env, capture_output=True, check=True, timeout=10).stdout
    files = [r.split(b'\t', 2) for r in raw.split(b'\0') if r]
    check(files and all(len(r) == 3 and r[0].isdigit() and r[1].isdigit() for r in files), 'unexpected diff')
    return len(files), sum(int(a) + int(d) for a, d, _ in files)


def extract(source, cases):
    import pyarrow.parquet as pq
    check(sha(source.read_bytes()) == PARQUET_SHA, 'wrong SWE-bench snapshot')
    raw = pq.read_table(source).to_pylist()
    raw.sort(key=lambda r: r['instance_id'])
    public = ''.join(json.dumps({k: r[k] for k in PUBLIC_FIELDS}, ensure_ascii=False) + '\n' for r in raw)
    check(sha(public.encode()) == PUBLIC_SHA, 'public fields differ from collector')
    check([r['instance_id'] for r in raw] == [r['task_id'] for r in cases], 'task IDs or order')
    rows, evidence = [], []
    PRIVATE.mkdir(mode=0o700, parents=True, exist_ok=True)
    with TemporaryDirectory(dir=PRIVATE) as work:
        for row in raw:
            item = {k: row[k] for k in ('instance_id', 'base_commit', 'patch', 'test_patch')}
            out = dict(task_id=row['instance_id'], repo=row['repo'], base_commit=row['base_commit'])
            for field in ('patch', 'test_patch'):
                files, changed = numstat(row[field], work)
                out[field + '_files'] = files
                out[field + '_lines'] = changed
                out[field + '_sha256'] = sha(row[field].encode())
            for field in ('FAIL_TO_PASS', 'PASS_TO_PASS'):
                tests = json.loads(row[field])
                check(isinstance(tests, list) and all(isinstance(t, str) for t in tests), 'invalid test IDs')
                item[field] = tests
                out[field.lower()] = len(tests)
            encoded = json.dumps(item, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()
            out['reference_sha256'] = sha(encoded)
            rows.append(out)
            evidence.append(encoded)
    return as_csv(rows), b'\n'.join(evidence) + b'\n'


def stratified(items):
    result = []
    for subset, group in items:
        if not group:
            continue
        paired = sum(int(a['paired_export']) for a, b in group)
        result.append(dict(subset=subset, n=len(group), paired=paired,
                           paired_pct=round(100 * paired / len(group), 3),
                           multi=sum(a['multi'] == 'exported' for a, b in group),
                           repeats=sum(a['repeats'] == 'exported' for a, b in group),
                           median_patch_lines=median(int(b['patch_lines']) for a, b in group),
                           median_fail_to_pass=median(int(b['fail_to_pass']) for a, b in group)))
    return result


def analyze(cases, refs):
    check(len({r['task_id'] for r in refs}) == len(refs) == len(cases) == 500, 'case count')
    check([r['task_id'] for r in cases] == [r['task_id'] for r in refs], 'index mismatch')
    groups = defaultdict(list)
    for a, b in zip(cases, refs):
        size = int(b['patch_lines'])
        check(size > 0, 'nonpositive patch size')
        bucket = '1-10' if size <= 10 else '11-30' if size <= 30 else '31-100' if size <= 100 else '101+'
        files = '1' if int(b['patch_files']) == 1 else '2+'
        tests = '1' if int(b['fail_to_pass']) == 1 else '2+'
        for key in ['all', 'paired' if a['paired_export'] == '1' else 'unpaired',
                    'lines:' + bucket, 'files:' + files, 'fail_to_pass:' + tests, 'repo:' + b['repo']]:
            groups[key].append((a, b))
    keys = ['all', 'paired', 'unpaired', 'lines:1-10', 'lines:11-30', 'lines:31-100', 'lines:101+']
    keys.extend(['files:1', 'files:2+', 'fail_to_pass:1', 'fail_to_pass:2+'])
    keys += sorted(k for k in groups if k.startswith('repo:'))
    return stratified((key, groups[key]) for key in keys)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--parquet', type=Path, help='extract the fixed upstream gold patch and test artifacts')
    parser.add_argument('--write', action='store_true', help='write the index and summary')
    args = parser.parse_args()
    os.umask(0o077)
    with (SNAPSHOT / 'cases.csv').open(encoding='utf8', newline='') as f:
        cases = sorted((r for r in csv.DictReader(f) if r['domain'] == 'coding'), key=lambda r: int(r['index']))
    index = ROOT / 'reference_index.csv'
    summary = ROOT / 'selection.csv'
    if args.parquet:
        data, gold = extract(args.parquet, cases)
        check(sha(data) == INDEX_SHA and sha(gold) == EVIDENCE_SHA, 'reference extraction changed')
        if args.write:
            index.write_bytes(data)
        check(index.read_bytes() == data, 'reference index mismatch')
        path = PRIVATE / 'official_reference.jsonl'
        if path.exists():
            check(path.read_bytes() == gold, 'existing private reference differs')
        else:
            path.write_bytes(gold)
    check(sha(index.read_bytes()) == INDEX_SHA, 'index digest')
    path = PRIVATE / 'official_reference.jsonl'
    if path.exists():
        check(sha(path.read_bytes()) == EVIDENCE_SHA, 'private reference digest')
    with index.open(encoding='utf8', newline='') as f:
        refs = list(csv.DictReader(f))
    report = analyze(cases, refs)
    if args.write:
        summary.write_bytes(as_csv(report))
    check(summary.read_bytes() == as_csv(report), 'selection summary mismatch')
    print(as_csv(report).decode(), end='')
    print('Acceptance list counts', {k: (sum(int(r[k]) for r in refs), sum(int(r[k]) > 0 for r in refs))
                                      for k in ('fail_to_pass', 'pass_to_pass')})


if __name__ == '__main__':
    main()
