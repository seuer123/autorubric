import unittest
from copy import deepcopy
from lab.revalidation import conservative_select
from scripts.summarize_revalidation import exact_sign_flip, rates


class ConservativeGateTest(unittest.TestCase):
    def setUp(self):
        self.packet = {'task_id': 't', 'sources': {'TASK': 'Required behavior'},
                       'norm_inventory': [{'id': 'R1', 'text': 'Required behavior'}]}
        criterion = dict(requirement_id='R1', text='Required behavior',
                         source_spans=[{'source_id': 'TASK', 'quote': 'Required behavior'}],
                         applicability='condition', satisfied_when='pass', violated_when='fail',
                         unknown_when='no evidence', evidence_needed='evidence')
        self.old = {'criteria': [criterion]}
        self.new = deepcopy(self.old)
        self.new['criteria'][0]['text']='Revised condition'

    def run_gate(self, before, after, labels):
        reference = [{'trajectory_id': str(i), 'requirement_id': 'R1', 'state': s}
                     for i, s in enumerate(labels)]
        predictions = [{'candidate': arm, 'trajectory_id': str(i), 'requirement_id': 'R1', 'state': s}
                       for arm, seq in [('F', before), ('R', after)] for i, s in enumerate(seq)]
        return conservative_select(self.old, self.new, predictions, reference, self.packet)['selection_audit'][0]

    def test_corrected_error_accepts(self):
        self.assertEqual(self.run_gate(['violated'], ['satisfied'], ['satisfied'])['selected'], 'R')

    def test_regression_blocks_net_improvement(self):
        row = self.run_gate(['violated', 'violated', 'satisfied'], ['satisfied', 'satisfied', 'violated'], ['satisfied'] * 3)
        self.assertEqual(row['selected'], 'F')

    def test_unknown_is_not_free_win(self):
        self.assertEqual(self.run_gate(['violated'], ['unknown'], ['satisfied'])['selected'], 'F')

    def test_unknown_reference_is_not_training_target(self):
        self.assertEqual(self.run_gate(['violated'], ['unknown'], ['unknown'])['selected'], 'F')

    def test_bad_citation_rejects_repair(self):
        self.new['criteria'][0]['source_spans'][0] = {'source_id': 'TASK', 'quote': 'invented'}
        self.assertEqual(self.run_gate(['violated'], ['satisfied'], ['satisfied'])['selected'], 'F')

    def test_missing_prediction_fails_closed(self):
        self.assertEqual(self.run_gate(['violated'], [], ['satisfied'])['selected'], 'F')


class MeasurementTest(unittest.TestCase):
    def test_four_task_clusters_cannot_give_five_percent_p(self):
        self.assertEqual(exact_sign_flip([.1,.1,.1,.1]),.125)

    def test_ties_do_not_become_improvement(self):
        self.assertEqual(exact_sign_flip([0,0,0,0]),1)

    def test_abstentions_and_missing_do_not_hide_misses(self):
        cells=[{'reference':'violated','prediction':'unknown'},
               {'reference':'violated','prediction':None},
               {'reference':'satisfied','prediction':'violated'},
               {'reference':'na','prediction':'na'}]
        result=rates(cells)
        self.assertEqual(result['miss_rate'],1)
        self.assertEqual(result['false_violation_rate'],.5)
        self.assertEqual(result['agreement'],.25)
        self.assertEqual(result['missing_predictions'],1)


if __name__ == '__main__':
    unittest.main()
