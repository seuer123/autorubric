"""Derive blinded two-of-five choices from the published ledger. No query or outcomes."""
from collections import defaultdict
import csv
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parent
BANK = ROOT.parent / 'local_14770_20261213'
SOURCE = BANK / 'source'
DETAIL = SOURCE / 'results' / 'detail'


def read_csv(path):
    with path.open(newline='', encoding='utf-8') as f:
        return list(csv.DictReader(f))


def write_csv(path, rows):
    with path.open('w', newline='', encoding='utf-8') as f:
        out = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator='\n')
        out.writeheader()
        out.writerows(rows)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def join():
    for name, expect in json.loads((BANK / 'origin.json').read_bytes())['files_sha256'].items():
        if digest(SOURCE / name) != expect:
            raise ValueError('snapshot mismatch ' + name)
    jobs = {(r['task_id'], r['alias'], r['repeat']): r['id']
            for r in read_csv(DETAIL / 'local_jobs.csv')
            if r['task_id'].startswith('tau-') and r['role'] == 'support'}
    assert len(jobs) == len(set(jobs.values())) == 1485
    for r in read_csv(DETAIL / 'support.csv'):
        yield jobs.pop((r['task'], r['alias'], r['repeat'])), r
    assert not jobs


def choose(task, candidates):
    assert len(candidates) == 5
    options = list(combinations(sorted(candidates), 2))

    def cost(pair):
        return sum(candidates[j][0] for j in pair)

    def distance(pair):
        return sum(abs(a-b) for a, b in zip(*(candidates[j] for j in pair)))

    def tie(pair):
        return sha256('|'.join((task, *pair)).encode()).digest()

    def best(pool, score):
        return min(pool, key=lambda p: (-score(p), tie(p)))

    cap = median(map(cost, options))
    limited = [p for p in options if cost(p) <= cap]
    return {'uniform': options, 'longest': [best(options, cost)], 'distance': [best(options, distance)],
            'limited_uniform': limited, 'limited_distance': [best(limited, distance)]}


def freeze():
    pools = defaultdict(lambda: {'multi': {}, 'repeats': {}})
    for job_id, r in join():
        assert r['alias'] != 'q38_27b'
        pool = pools[r['task']]
        x = int(r['turns']), int(r['tools'])
        if r['repeat'] == '1':
            pool['multi'][job_id] = x
        if r['alias'] == 'q35_35b':
            pool['repeats'][job_id] = x
    assert len(pools) == 165
    selections = []
    for task, groups in sorted(pools.items()):
        assert len(set(groups['multi']) & set(groups['repeats'])) == 1
        for pool, candidates in groups.items():
            for method, choices in choose(task, candidates).items():
                # Uniform expectations can be exactly reconstructed from the two frozen pools.
                if 'uniform' in method:
                    continue
                a, b = choices[0]
                selections.append(dict(task_id=task, pool=pool, method=method, job_a=a, job_b=b,
                                       total_turns=candidates[a][0]+candidates[b][0]))
    return selections


if __name__ == '__main__':
    write_csv(ROOT / 'selected.csv', freeze())
    print(digest(ROOT / 'selected.csv'))
