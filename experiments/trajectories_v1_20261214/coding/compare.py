"""Offline post-hoc inspection of released diffs. Never open paths named in patches."""
from collections import Counter
import argparse
import csv
from hashlib import sha256
import io
import json
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
RUNS = HERE.parent / 'private/runs'
REF = HERE.parents[1] / 'reference_contrast_20261214'
CASES = HERE.parents[1] / 'local_14770_20261213/source/results/comparison/cases.csv'
MASK = re.compile(r'MASK_([a-z_]+)_[a-f0-9]{12}')
HEADER = re.compile(r'^diff --git (.*)$', re.M)
INDEX = re.compile(r'^index [a-f0-9]+\.\.[a-f0-9]+(?: [0-7]+)?\n', re.M)


def check(ok, label):
    if not ok:
        raise ValueError(label)


def pinned(path, digest):
    raw = path.read_bytes()
    check(sha256(raw).hexdigest() == digest, path.name)
    return raw.decode('utf8')


def csv_rows(path, digest):
    return list(csv.DictReader(io.StringIO(pinned(path, digest))))


def paths(patch):
    files = set()
    headers = HEADER.findall(patch)
    check(not patch or (headers and patch.startswith('diff --git ')), 'missing header')
    for h in headers:
        check(h.startswith('a/') and h.count(' b/') == 1 and 'MASK_' not in h, 'unexpected path')
        files.update(h[2:].split(' b/'))
    return files


def source():
    jobs = csv_rows(RUNS/'index.csv', 'd3153fdccf0dfcccf3a9d88485a5bf95de058f755d5c33c87432028ac01ef585')
    cases = csv_rows(CASES, '43845523ec24d49ffd165c5ab5d1c7897e328b267d8e783b913404885d9839c1')
    refs = csv_rows(REF/'coding/reference_index.csv', 'e8a96cbf8d55f8e4a0aacec07c5bf927b98e390adaee50acb92fec2a66b12467')
    evidence = pinned(REF/'private/coding/official_reference.jsonl', '8278c170c3283c2331fced9d49dac5a8d3b82dbe60c401c68069e7f05a3145b6')
    paired = {c['task_id']: int(c['paired_export']) for c in cases if c['domain']=='coding'}
    gold = {}
    for row, line in zip(refs, evidence.split('\n')[:-1]):
        item = json.loads(line)
        k, patch = item['instance_id'], item['patch']
        check(k == row['task_id'] and sha256(line.encode()).hexdigest()==row['reference_sha256'], 'reference')
        check(sha256(patch.encode()).hexdigest()==row['patch_sha256'], 'reference patch')
        files = paths(patch)
        check(len(files)==int(row['patch_files']) and files and not MASK.search(patch), 'reference files')
        gold[k] = (patch, files)
    check(len(gold)==500 and gold.keys()==paired.keys() and sum(paired.values())==164, 'task mismatch')
    return [j for j in jobs if j['domain']=='coding'], paired, gold


def measure():
    jobs, paired, gold = source()
    rows, markers = [], Counter()
    for j in jobs:
        key, k = j['id'], j['task_id']
        raw = (RUNS/(key+'.json')).read_text(encoding='utf8')
        v = json.loads(raw)
        digest = v.pop('sha256')
        canonical = json.dumps(v, sort_keys=True, ensure_ascii=False, separators=(',',':'), allow_nan=False)
        check(digest == j['sha256'] == sha256(canonical.encode()).hexdigest(), key)
        check(all(str(v['job'][a])==j[a] for a in ('id','role','task_id','repeat','alias')), key)
        masks = MASK.findall(raw)
        markers.update(masks)
        check(int(j['masked'])==bool(masks)==(digest!=j['source_sha256']), key)
        p = v['artifacts']['model_patch']
        ref, target = gold[k]
        files = paths(p)
        pm = MASK.findall(p)
        rows.append(dict(id=key, paired=paired[k], role=j['role'], finished=int(v['status']=='finished'),
                         masked=int(bool(masks)), patch_masked=int(bool(pm)), patch_markers=len(pm),
                         nonempty=int(bool(p)), model_files=len(files), reference_files=len(target),
                         shared_files=len(files & target), overlap=int(bool(files & target)),
                         covers_reference=int(files>=target), same_files=int(files==target),
                         same_without_index=int(INDEX.sub('',p)==INDEX.sub('',ref)), exact=int(p==ref)))
    check(markers==json.loads((RUNS/'summary.json').read_bytes())['mask_counts']['coding'], 'mask counts')
    check(len({r['id'] for r in rows})==len(rows)==5000, 'run count')
    check(Counter((j['task_id'],j['role']) for j in jobs)==
          {(k,role):n for k in gold for role,n in [('support',9),('query',1)]}, 'role counts')
    return rows


def groups(rows):
    for scope in ['all','paired']:
        for role in ['both','support','query']:
            group = [r for r in rows if (scope=='all' or r['paired']) and (role=='both' or r['role']==role)]
            for exposure in ['all','no_patch_marker','patch_marker']:
                g = [r for r in group if exposure=='all' or r['patch_masked']==(exposure=='patch_marker')]
                out = dict(scope=scope, role=role, subset=exposure, runs=len(g))
                for k in ('masked','patch_masked','patch_markers','nonempty','overlap','covers_reference',
                          'same_files','same_without_index','exact'):
                    out[k] = sum(r[k] for r in g)
                for k in ('nonempty','overlap','same_files','exact'):
                    out['tasks_with_'+k] = len({r['id'].split('-')[1] for r in g if r[k]})
                yield out


def output(name, rows, write):
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=list(rows[0]), lineterminator='\n')
    w.writeheader()
    w.writerows(rows)
    raw = buf.getvalue().encode()
    if write:
        (HERE/name).write_bytes(raw)
    else:
        check((HERE/name).read_bytes()==raw, name)


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--write', action='store_true')
    rows = measure()
    write = parser.parse_args().write
    output('runs.csv', rows, write)
    output('summary.csv', list(groups(rows)), write)
    print('OK', len(rows))
