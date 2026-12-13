"""Exploratory, outcome-blind to the generator. Compare both pools on scored queries."""
from collections import defaultdict
from itertools import combinations
from random import Random
from analyze import diff, ratio
from diagnose import family_index
from prepare import ROOT, OLD, R, table, write


def support_index():
    outcomes = {}
    web = defaultdict(list)
    for r in table(R/'index.csv'):
        if r['role'] == 'support' and r['domain'] == 'web':
            web[r['task_id']].append(r)
    for r in table(OLD/'web/samples.csv'):
        if r['role'] == 'support':
            job = web[r['task_id']][int(r['sample'][1:])-1]
            assert (job['repeat'] == '1') == (r['multi'] == '1')
            assert (job['alias'] == 'q35_35b') == (r['repeats'] == '1')
            outcomes[job['id']] = r['result']
    for r in table(OLD/'tau_outcomes.csv'):
        if r['role'] == 'support' and r['main'] == '1':
            keep = r['normal_end'] == '1' and r['transfer'] == '0'
            outcomes[r['job_id']] = r['outcome'] if keep else 'excluded'
    for r in table(ROOT/'support_tests.csv'):
        outcomes[r['job']] = r['status']
    return outcomes


def coverage(j, outcomes):
    row = dict(task=j['task'], split=j['split'])
    union = set()
    for a in ('A','B'):
        ids = j[a].split('|')
        union.update(ids)
        labels = [outcomes[k] for k in ids]
        row[a+'_pass'] = labels.count('pass')
        row[a+'_fail'] = labels.count('fail')
        row[a] = int({'pass','fail'} <= set(labels))
    assert j['query'] not in union and len(union) == 9
    row['all_known'] = int(all(outcomes[k] in ('pass','fail') for k in union))
    row['random_hits'] = sum({'pass','fail'} <= {outcomes[k] for k in pick}
                             for pick in combinations(sorted(union),5))
    return row


def clustered(group, a, b, families):
    blocks = defaultdict(list)
    for r in group:
        blocks[families[r['task']]].append(int(r[a] == r['target']) - int(r[b] == r['target']))
    sums = [(sum(v), len(v)) for v in blocks.values()]
    if len(sums) < 2:
        return dict(families=len(sums), family_lo='', family_hi='')
    rng = Random(20261214)
    draws = []
    for _ in range(5000):
        totals, sizes = zip(*rng.choices(sums, k=len(sums)))
        draws.append(ratio(sum(totals), sum(sizes)))
    draws.sort()
    return dict(families=len(sums), family_lo=draws[124], family_hi=draws[4874])


def main():
    families = family_index()
    outcomes = support_index()
    nonempty = dict(outcomes)
    for r in table(ROOT/'support_tests.csv'):
        if r['nonempty']=='0':
            nonempty[r['job']] = 'excluded'
    cases = {r['task']:r for r in table(ROOT/'cases.csv')}
    assert sum(r['split']=='tau' for r in cases.values()) == 105
    pools, summary = [], []
    for j in table(ROOT/'plan.csv'):
        if j['split'] == 'bridge' or j['task'] not in cases:
            continue
        row = coverage(j, outcomes)
        alt = coverage(j, nonempty) if j['split']=='coding' else {}
        for key in ('A','B','random_hits'):
            row[key+'_nonempty'] = alt.get(key,'')
        pools.append(row)
    for s in ('tau','web','coding'):
        rows = [r for r in pools if r['split']==s]
        for sub in ('all','all_known','strict','nonempty_support'):
            if sub=='nonempty_support' and s!='coding':
                continue
            group = [dict(r, target=1) for r in rows if sub == 'all' or
                     sub == 'nonempty_support' or
                     sub == 'all_known' and r['all_known'] or
                     sub == 'strict' and cases[r['task']]['strict'] == '1']
            if sub=='nonempty_support':
                for r in group:
                    for key in ('A','B','random_hits'):
                        r[key] = r[key+'_nonempty']
            if not group:
                continue
            summary.append(dict(split=s,subset=sub,multi=sum(r['A'] for r in group),
                                single=sum(r['B'] for r in group),
                                random_pct=ratio(sum(r['random_hits'] for r in group),126*len(group)),
                                **diff(group,'A','B'),
                                **clustered(group,'A','B',families)))
        group = [r for r in cases.values() if r['split']==s]
        for a,b in [('A','direct'),('B','direct'),('A','B')]:
            summary.append(dict(split=s,subset='accuracy',multi='',single='',random_pct='',**diff(group,a,b),
                                **clustered(group,a,b,families)))
    write(ROOT/'selection_by_task.csv', pools)
    write(ROOT/'sensitivity.csv', summary)


if __name__ == '__main__':
    main()
