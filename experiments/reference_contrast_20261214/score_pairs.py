"""Score frozen choices with diagnostic flags and construct a separate posthoc pair index."""
from collections import defaultdict
from itertools import product
import json
import random
from statistics import fmean
from select_pairs import ROOT, BANK, read_csv, write_csv, digest, join, choose

FROZEN = '837b8d07674ec3df5ba3bff303d6ed40b3ab41feeea95ca022f3e42325e0f2c7'
METHODS = ['uniform', 'longest', 'distance', 'limited_uniform', 'limited_distance']
POOLS = ['multi', 'repeats']


def passed(row):
    check = row['status'] == 'finished' and row['db_match'] == row['reply_match'] == 'True'
    assert row['checks_passed'] == str(check)
    return check


def completed(row):
    return row['status'] == 'finished' and row['transfer'] == 'False'


def diagnostic(a, b):
    pa, pb = passed(a), passed(b)
    return (int(pa != pb), int(pa or pb), int(pa != pb and completed(a) and completed(b)),
            int(a['turns']) + int(b['turns']))


def posthoc(task, rows):
    pos = [j for j, v in rows.items() if completed(v) and passed(v)]
    neg = [j for j, v in rows.items() if completed(v) and not passed(v)]
    if not (pos and neg):
        return None
    p, n = min(product(pos, neg), key=lambda pair: (
        rows[pair[0]]['alias'] != rows[pair[1]]['alias'],
        abs(int(rows[pair[0]]['turns']) - int(rows[pair[1]]['turns'])), pair))
    fail = '|'.join(x for x in ('db', 'reply') if rows[n][x + '_match'] == 'False')
    assert fail
    return dict(task_id=task, positive_job=p, negative_job=n, same_model=int(rows[p]['alias']==rows[n]['alias']),
                failed_check=fail, positive_turns=rows[p]['turns'], negative_turns=rows[n]['turns'])


def compare(xs):
    # Sampling indices are shared for methods compared on the same task.
    generator = random.Random(20261214)
    n = len(xs)
    sample = sorted(fmean(generator.choices(xs, k=n)) for _ in range(5000))
    return dict(delta_pp=round(100*fmean(xs), 3), low_pp=round(100*sample[124], 3),
                high_pp=round(100*sample[4874], 3))


def main():
    path = ROOT / 'selected.csv'
    if digest(path) != FROZEN:
        raise ValueError('frozen choice file changed')
    fixed = {(x['task_id'], x['pool'], x['method']): (x['job_a'], x['job_b']) for x in read_csv(path)}
    rows = defaultdict(dict)
    for job, r in join():
        rows[r['task']][job] = r
    cases = {c['task_id']: c for c in read_csv(ROOT / 'tau/tasks.csv')}
    assert rows.keys() == cases.keys()
    prior = {t for s in json.loads((BANK / 'prior_use.json').read_bytes()) if s['scope'] == 'used'
             for t in s['tasks']}
    sets = defaultdict(list)
    scores = {}
    pairs = []
    ledger = []
    for t, case in sorted(cases.items()):
        if case['paired'] != '1' or case['stratum'] == 'reference_error':
            continue
        sets['all_clean'].append(t)
        pair = posthoc(t, rows[t])
        main_set = case['stratum'] == 'state_or_reply'
        if main_set:
            sets['main'].append(t)
            sets[case['domain']].append(t)
            if t not in prior:
                sets['main_no_prior'].append(t)
            if pair:
                pairs.append(pair)
        for arm in POOLS:
            candidates = {j: (int(v['turns']), int(v['tools'])) for j, v in rows[t].items()
                          if (v['repeat']=='1' if arm=='multi' else v['alias']=='q35_35b')}
            for method, choices in choose(t, candidates).items():
                if 'uniform' not in method:
                    assert choices == [fixed[t, arm, method]]
                metrics = list(zip(*(diagnostic(rows[t][a], rows[t][b]) for a, b in choices)))
                summary = tuple(map(fmean, metrics))
                scores[t, arm, method] = summary
                ledger.append(dict(task_id=t, main=int(main_set), prior=int(t in prior), pool=arm, method=method,
                                   choices=len(choices), mixed=summary[0], any_pass=summary[1],
                                   mixed_completed=summary[2], turns=summary[3]))
    assert len(sets['main']) == 121 and len(sets['all_clean']) == 145
    stats, diffs = [], []
    comparisons = [((arm, a), (arm, b)) for arm in POOLS for a, b in
                   [('distance','uniform'), ('distance','longest'), ('limited_distance','limited_uniform')]]
    comparisons += [(('multi', m), ('repeats', m)) for m in METHODS]
    for subset in ('main', 'main_no_prior', 'airline', 'retail', 'all_clean'):
        tasks = sets[subset]
        for arm, method in product(POOLS, METHODS):
            mx, hit, complete, cost = zip(*(scores[t, arm, method] for t in tasks))
            stats.append(dict(subset=subset, n=len(tasks), pool=arm, method=method,
                              mixed_count=round(sum(mx), 4), mixed_pct=round(100*fmean(mx), 3),
                              any_pass_pct=round(100*fmean(hit), 3), completed_mixed_pct=round(100*fmean(complete),3),
                              mean_turns=round(fmean(cost), 2)))
        for a, b in comparisons:
            values = [scores[(t, *a)][0]-scores[(t, *b)][0] for t in tasks]
            diffs.append(dict(subset=subset, n=len(tasks), a='/'.join(a), b='/'.join(b), **compare(values)))
    write_csv(ROOT / 'audit_pairs.csv', pairs)
    write_csv(ROOT / 'case_scores.csv', ledger)
    write_csv(ROOT / 'selection_summary.csv', stats)
    write_csv(ROOT / 'differences.csv', diffs)
    print('posthoc pairs', len(pairs), 'same-model',sum(p['same_model'] for p in pairs))


if __name__ == '__main__':
    main()
