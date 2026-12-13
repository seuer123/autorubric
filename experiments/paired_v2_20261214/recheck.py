"""Recompute metrics using only the committed derived CSV files, with no model calls."""
from collections import Counter
from analyze import ROOT, ARMS, N, table, summarize, ratio
from selection_check import clustered
from math import isclose


def load(path):
    rows = table(path)
    for r in rows:
        for k in ['target','strict',*ARMS]:
            r[k] = int(r[k])
            assert r[k] in (0,1)
        for arm in ARMS:
            r[arm+'_margin'] = float(r[arm+'_margin'])
            r[arm+'_tokens'] = int(r[arm+'_tokens'])
            if arm != 'direct':
                r[arm+'_generation'] = int(r[arm+'_generation'])
    return rows


def verify_table(actual, expected):
    assert len(actual)==len(expected)
    for a, b in zip(actual, expected):
        for k in b:
            if str(a[k])!=b[k]:
                assert isclose(float(a[k]), float(b[k]), abs_tol=1e-10), (a, k, b[k])


def verify():
    plan = table(ROOT/'plan.csv')
    assert Counter(r['split'] for r in plan)==N
    by_task = {r['task']:r for r in plan}
    evidence = table(ROOT/'django_final.csv')
    assert len(evidence)==N['coding']
    missing = {r['task'] for r in evidence if r['status']=='unknown'}
    primary = {}
    for prefix in ('','counter_','calibrated_'):
        rows = load(ROOT/(prefix+'cases.csv'))
        if not prefix:
            primary = {r['task']:r for r in rows}
            assert len(primary)==len(rows) and set(primary)==set(by_task)-missing
            for r in evidence:
                if r['status']!='unknown':
                    assert primary[r['task']]['target']==int(r['status']=='pass')
        assert len(rows)==len(primary)-(N['bridge'] if prefix=='calibrated_' else 0)
        assert len({r['task'] for r in rows})==len(rows)
        for r in rows:
            assert r['token']==by_task[r['task']]['token']
            assert r['target']==primary[r['task']]['target']
            if prefix!='calibrated_':
                for a in ARMS:
                    assert int(r[a+'_margin']>0)==r[a]
        scores, deltas = summarize(rows)
        verify_table(scores, table(ROOT/(prefix+'scores.csv')))
        if prefix!='calibrated_':
            verify_table(deltas, table(ROOT/(prefix+'differences.csv')))
        print(prefix or 'primary',len(rows),'cases verified')
    pools = table(ROOT/'selection_by_task.csv')
    family = {r['task']:r['family'] for r in rows}
    assert {r['task'] for r in pools}==set(family)
    for row in table(ROOT/'sensitivity.csv'):
        s, sub, a, b = (row[k] for k in ['split','subset','a','b'])
        if sub=='accuracy':
            group = [r for r in primary.values() if r['split']==s]
        else:
            group = [dict(r, target='1') for r in pools if r['split']==s and
                     (sub in ('all','nonempty_support') or sub=='strict' and primary[r['task']]['strict']
                      or sub=='all_known' and r['all_known']=='1')]
            if sub=='nonempty_support':
                for r in group:
                    for k in ('A','B','random_hits'):
                        r[k] = r[k+'_nonempty']
            assert ratio(sum(int(r['random_hits']) for r in group),126*len(group))==float(row['random_pct'])
            assert sum(r['A']=='1' for r in group)==int(row['multi'])
            assert sum(r['B']=='1' for r in group)==int(row['single'])
        assert len(group)==int(row['n'])
        result = clustered(group,a,b,family)
        assert all(str(v)==row[k] for k,v in result.items())
    print('paired support coverage and family intervals verified')


if __name__=='__main__':
    verify()
