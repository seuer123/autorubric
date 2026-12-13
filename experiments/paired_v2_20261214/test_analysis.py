import unittest
from collections import defaultdict
from unittest.mock import patch

from analyze import auc, diff, summarize
from diagnose import diagnose, threshold
from selection_check import coverage, clustered
from support_tests import classify


def case(task, target, pred, margin):
    row = dict(task=task, split='web', target=target, strict=0)
    for arm in ('direct', 'A', 'B'):
        row.update({arm:pred, arm+'_margin':margin, arm+'_tokens':1})
    return row


class MeasurementTests(unittest.TestCase):
    def test_auc_and_confusion(self):
        rows = [case('a', 1, 1, 1), case('b', 0, 1, 1), case('c', 0, 0, -1)]
        score = summarize(rows)[0][0]
        self.assertEqual(score['balanced'], 75)
        self.assertEqual(score['auc'], 75)
        self.assertEqual(score['miss_pct'], 50)
        self.assertEqual(score['penalty_pct'], 0)
        self.assertEqual(auc(rows[:1], 'A'), '')

    def test_paired(self):
        rows = [dict(task='x', target=1, A=1, B=0)]*6
        out = diff(rows, 'A', 'B')
        self.assertEqual(out['p'], 2/64)
        self.assertEqual(out['delta_pp'], 100)
        self.assertEqual(diff(rows, 'B', 'A')['delta_pp'], -100)
        self.assertEqual(diff(rows, 'B', 'B')['p'], 1)
        self.assertEqual(clustered(rows, 'B', 'A', {'x':1})['family_hi'], '')

    def test_holm(self):
        data = []
        for split in ['tau', 'web', 'coding']:
            for i in range(6):
                r = case(str(i), 1, 0, -1)
                r.update(A=1, split=split, reference='tested')
                data.append(r)
        primary = [r for r in summarize(data)[1] if r['holm'] != '']
        self.assertEqual(len(primary), 6)
        self.assertEqual({r['holm'] for r in primary if r['a']=='A'}, {6*2/64})
        self.assertEqual({r['holm'] for r in primary if r['a']=='B'}, {1})

    def test_sealed_threshold(self):
        self.assertEqual(threshold([(2,0), (4,1)]), 3)
        rows = [case('a',0,1,1),case('b',1,1,3),case('c',0,1,4),case('d',1,1,8)]
        with patch('diagnose.family_index', return_value=dict(a='1', b='1', c='2', d='2')):
            fits, audit = diagnose(rows)
            self.assertEqual([r['direct'] for r in audit], [6,2])
            rows[0]['target'], rows[1]['target'] = 1,0
            self.assertEqual(diagnose(rows)[1][0], audit[0])

    def test_incomplete_support(self):
        split = dict(task='x',split='tau',query='q',A='1|2|3|4|5',B='1|6|7|8|9')
        r = coverage(split, dict(zip('123456789', ['pass','fail']+['unknown']*7)))
        self.assertEqual((r['A'],r['B'],r['all_known']), (1,0,0))

    def test_regression_and_missing_controls(self):
        for observed, status in [('addFailure','fail'),('addError','fail'),('addSkip','unknown'),
                                  ('addSuccess','pass'),(None,'unknown')]:
            model = defaultdict(set, {'bug':{'addSuccess'}})
            if observed:
                model['ctrl'].add(observed)
            self.assertEqual(classify(model, ['bug'], ['ctrl'])['status'], status)
            self.assertEqual(classify(model, ['missing'], ['ctrl'])['status'], 'unknown')


if __name__ == '__main__':
    unittest.main()
