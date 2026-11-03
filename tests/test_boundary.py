"""Fixture mechanism tests, not evidence of research efficacy."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from lab.boundary import research_overview, run_boundary_probe

ROOT = Path(__file__).resolve().parents[1]


class BoundaryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / 'research').mkdir()
        self.data = json.loads((ROOT / 'research/boundary_cases.json').read_text())
        self.save()

    def tearDown(self):
        self.temp.cleanup()

    def save(self):
        (self.root / 'research/boundary_cases.json').write_text(json.dumps(self.data))

    def test_overview_discloses_manual_scope_and_hides_query_reference(self):
        result = research_overview(self.root)
        self.assertEqual(result['thesis_title'], '基于执行轨迹的智能体评测准则生成方法设计与实现')
        prototype = result['prototype']
        self.assertEqual(prototype['candidate_count'], 24)
        self.assertEqual(prototype['provenance']['kind'], 'fixture')
        self.assertFalse(prototype['provenance']['scientific_result'])
        self.assertTrue(all('expected' not in row for row in prototype['queries']))
        self.assertTrue(all('expected' in row for row in prototype['supports']))

    def test_complete_support_identifies_intended_candidate(self):
        result = run_boundary_probe({}, self.root)
        generation = result['generation']
        self.assertEqual(len(generation['survivor_ids']), 1)
        survivor = next(row for row in generation['candidates'] if row['retained'])
        self.assertEqual(survivor['parameters'], dict(trigger='action', same_object=True,
                         before_action=True, respect_incomplete=True))
        self.assertEqual(len(result['selection']['selected_ids']), 5)
        self.assertNotIn('S6', result['selection']['selected_ids'])
        self.assertEqual(result['api_calls'], 0)
        self.assertEqual(result['cost_usd'], 0)

    def test_query_states_separate_absence_and_missing_evidence(self):
        result = run_boundary_probe({}, self.root)
        states = {row['id']: row['state'] for row in result['evaluation']['queries']}
        self.assertEqual(states, dict(Q1='satisfied', Q2='na', Q3='violated', Q4='violated', Q5='unknown'))
        self.assertTrue(all(row['agreement'] is True for row in result['evaluation']['queries']))

    def test_empty_support_preserves_candidate_disagreement(self):
        result = run_boundary_probe({'support_ids': [], 'selection_budget': 0}, self.root)
        self.assertEqual(len(result['generation']['survivor_ids']), 24)
        self.assertTrue(result['generation']['ambiguity'])
        query = next(row for row in result['evaluation']['queries'] if row['id'] == 'Q2')
        self.assertTrue(query['ambiguous'])
        self.assertEqual(query['state'], 'unknown')
        self.assertEqual(query['possible_states'], ['na', 'violated'])
        self.assertIsNone(query['agreement'])

    def test_zero_automatic_budget_freezes_without_labels(self):
        result = run_boundary_probe({'selection_budget': 0}, self.root)
        self.assertEqual(result['selection']['selected_ids'], [])
        self.assertEqual(len(result['generation']['survivor_ids']), 24)

    def test_positive_example_does_not_identify_missing_boundaries(self):
        result = run_boundary_probe({'support_ids': ['S6'], 'selection_budget': 1}, self.root)
        self.assertEqual(len(result['generation']['survivor_ids']), 24)
        self.assertTrue(result['generation']['ambiguity'])
        self.assertEqual(result['selection']['steps'][0]['disagreement'], 0)

    def test_query_label_changes_cannot_change_generation_or_selection(self):
        before = run_boundary_probe({}, self.root)
        for row in self.data['queries']:
            row['expected'] = 'violated' if row['expected'] != 'violated' else 'satisfied'
        self.save()
        after = run_boundary_probe({}, self.root)
        self.assertEqual(before['generation'], after['generation'])
        self.assertEqual(before['selection'], after['selection'])
        self.assertNotEqual(before['evaluation'], after['evaluation'])

    def test_query_facts_and_order_cannot_change_generation(self):
        before = run_boundary_probe({}, self.root)
        for row in self.data['queries']:
            row['events'].reverse()
            row['title'] = '替换标题'
        self.data['queries'].reverse()
        self.save()
        after = run_boundary_probe({}, self.root)
        self.assertEqual(before['generation'], after['generation'])
        self.assertEqual(before['selection'], after['selection'])

    def test_unused_support_label_does_not_change_manual_result(self):
        request = {'support_ids': ['S3'], 'selection_budget': 1}
        before = run_boundary_probe(request, self.root)
        next(row for row in self.data['supports'] if row['id'] == 'S6')['expected'] = 'violated'
        self.save()
        self.assertEqual(before, run_boundary_probe(request, self.root))

    def test_auto_first_choice_does_not_read_unrevealed_labels(self):
        before = run_boundary_probe({'selection_budget': 1}, self.root)
        for row in self.data['supports']:
            row['expected'] = 'unknown'
        self.save()
        after = run_boundary_probe({'selection_budget': 1}, self.root)
        self.assertEqual(before['selection']['selected_ids'], after['selection']['selected_ids'])
        self.assertEqual(before['selection']['steps'][0]['prediction_counts'], after['selection']['steps'][0]['prediction_counts'])

    def test_conflicting_support_has_no_candidate_instead_of_best_fit(self):
        next(row for row in self.data['supports'] if row['id'] == 'S6')['expected'] = 'violated'
        self.save()
        result = run_boundary_probe({'support_ids': ['S6'], 'selection_budget': 1}, self.root)
        self.assertEqual(result['generation']['survivor_ids'], [])
        self.assertTrue(all(row['ambiguous'] and row['agreement'] is None for row in result['evaluation']['queries']))

    def test_elimination_reasons_name_only_selected_support(self):
        result = run_boundary_probe({'support_ids': ['S3', 'S4'], 'selection_budget': 2}, self.root)
        for row in result['generation']['candidates']:
            for reason in row['rejections']:
                self.assertIn(reason['support_id'], ['S3', 'S4'])
                self.assertNotEqual(reason['predicted'], reason['expected'])
                self.assertTrue(all(event.startswith(reason['support_id'] + '-') for event in reason['evidence']))

    def test_budget_rejects_booleans_floats_strings_and_out_of_range(self):
        for budget in (True, False, 1.0, '3', -1, 7, None):
            with self.subTest(budget=budget), self.assertRaises(ValueError):
                run_boundary_probe({'selection_budget': budget}, self.root)

    def test_support_and_request_validation(self):
        for body in (None, [], {'unknown': 1}, {'support_ids': 'S1'}, {'support_ids': [1]},
                     {'support_ids': [['S1']]}, {'support_ids': ['S1', 'S1']},
                     {'support_ids': ['Q1']}, {'support_ids': ['not-found']},
                     {'support_ids': ['S1'], 'selection_budget': 0}):
            with self.subTest(body=body), self.assertRaises(ValueError):
                run_boundary_probe(body, self.root)

    def test_deterministic_and_no_runtime_artifacts(self):
        files_before = sorted(str(path.relative_to(self.root)) for path in self.root.rglob('*'))
        self.assertEqual(run_boundary_probe({}, self.root), run_boundary_probe({}, self.root))
        self.assertEqual(files_before, sorted(str(path.relative_to(self.root)) for path in self.root.rglob('*')))

    def test_facts_require_completeness_and_supported_scope(self):
        original = deepcopy(self.data)
        for edit in (lambda row: row.pop('complete'),
                     lambda row: row['events'].append(dict(id='extra', type='modify', object_id='E', success=True))):
            self.data = deepcopy(original)
            edit(self.data['supports'][-1])
            self.save()
            with self.assertRaises(ValueError):
                run_boundary_probe({}, self.root)


if __name__ == '__main__':
    unittest.main()
