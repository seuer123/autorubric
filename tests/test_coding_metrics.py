import unittest
from lab.coding_metrics import aggregate, paired_difference, project_state, conservative_projection


class CodingMetricsTests(unittest.TestCase):
    def test_abstention_omission_and_failure_do_not_improve_detection(self):
        rows = [{'reference': 'violated', 'predicted': state}
                for state in ('violated', 'satisfied', 'na', 'unknown', 'missing')]
        result = aggregate(rows)
        self.assertEqual(result['violation_miss_rate'], .8)
        self.assertEqual(result['false_pass_rate'], .2)
        self.assertEqual(result['counts']['reference_violations'], 5)

    def test_no_violation_is_not_zero_miss(self):
        result = aggregate([{'reference': 'satisfied', 'predicted': 'satisfied'}])
        self.assertIsNone(result['violation_miss_rate'])

    def test_missing_reference_is_not_unknown_label(self):
        result = aggregate([{'reference': None, 'predicted': 'unknown'},
                            {'reference': 'unknown', 'predicted': 'unknown'}])
        self.assertEqual(result['reference_coverage'], .5)
        self.assertEqual(result['silver_agreement'], 1)
        self.assertEqual(result['counts']['reference_missing'], 1)

    def test_coverage_projection_does_not_give_credit_to_omissions(self):
        judgments = {'C1': {'state': 'satisfied'}, 'C2': {'state': 'na'}}
        self.assertEqual(project_state(None, judgments), 'missing')
        self.assertEqual(project_state({'coverage': 'partial', 'criterion_ids': ['C1']}, judgments), 'unknown')
        self.assertEqual(project_state({'coverage': 'complete', 'criterion_ids': ['absent']}, judgments), 'missing')
        self.assertEqual(project_state({'coverage': 'complete', 'criterion_ids': ['C1','C2']}, judgments), 'satisfied')

    def test_task_pairing_does_not_weight_large_tasks_more(self):
        rows = []
        for tid, count, a, b in [('small', 1, 'violated', 'unknown'), ('large', 30, 'unknown', 'violated')]:
            for method, state in [('A', a), ('B', b)]:
                rows.extend([dict(task_id=tid, method=method, reference='violated', predicted=state)]*count)
        result = paired_difference(rows, 'A', 'B', 'violation_miss_rate')
        self.assertEqual(result['difference'], 0)
        self.assertEqual(result['task_count'], 2)

    def test_aggregate_violation_does_not_identify_which_component_failed(self):
        mapping = {'coverage': 'complete', 'criterion_ids': ['combined']}
        judgments = {'combined': {'state': 'violated'}}
        self.assertEqual(project_state(mapping, judgments), 'violated')
        self.assertEqual(conservative_projection(mapping, judgments, {'combined': 3}), 'unknown')

    def test_component_specific_violation_survives_sensitivity(self):
        mapping = {'coverage': 'complete', 'criterion_ids': ['combined', 'atomic']}
        judgments = {'combined': {'state': 'violated'}, 'atomic': {'state': 'violated'}}
        self.assertEqual(conservative_projection(mapping, judgments, {'combined': 3, 'atomic': 1}), 'violated')


if __name__ == '__main__':
    unittest.main()
