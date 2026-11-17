import unittest
from lab.revalidation import conservative_select


class ConservativeGateTest(unittest.TestCase):
    def setUp(self):
        self.packet = {'task_id': 't', 'sources': {'TASK': 'Required behavior'},
                       'norm_inventory': [{'id': 'R1', 'text': 'Required behavior'}]}
        criterion = dict(requirement_id='R1', text='Required behavior',
                         source_spans=[{'source_id': 'TASK', 'quote': 'Required behavior'}],
                         applicability='condition', satisfied_when='pass', violated_when='fail',
                         unknown_when='no evidence', evidence_needed='evidence')
        self.old = {'criteria': [criterion]}
        self.new = {'criteria': [dict(criterion, text='Revised condition')]}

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


if __name__ == '__main__':
    unittest.main()
