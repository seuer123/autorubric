import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from lab.pilot_view import overview, task_view
from lab.model import ModelClient
from lab.store import Store


class PilotViewTests(unittest.TestCase):
    def test_missing_results_are_not_zero_scores(self):
        with tempfile.TemporaryDirectory() as d:
            result = overview(d)
        self.assertIsNone(result['results'])
        self.assertEqual(result['tasks'], [])

    def test_only_published_tasks_are_readable(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d) / 'experiments/coding_pilot'
            (base / 'demo_tasks').mkdir(parents=True)
            (base / 'demo_index.json').write_text(json.dumps({'tasks': [{'id': 'repo__1'}]}))
            (base / 'demo_tasks/repo__1.json').write_text('{"id":"repo__1"}')
            self.assertEqual(task_view(d, 'repo__1')['id'], 'repo__1')
            for value in ('../secret', 'unpublished', 'repo__1/../../secret'):
                with self.assertRaises(ValueError):
                    task_view(d, value)

    def test_disabled_api_never_reads_key_or_reserves_budget(self):
        with tempfile.TemporaryDirectory() as d:
            client = ModelClient(Store(Path(d) / 'test.sqlite3'))
            client.disabled_reason = '本轮禁止模型 API'
            with patch('lab.model.build_opener', side_effect=AssertionError('transport forbidden')):
                with self.assertRaisesRegex(ValueError, '禁止'):
                    client.complete('x', {}, 'test', 'task')
                self.assertFalse(client.status()['live_configured'])
                self.assertTrue(client.status()['api_disabled'])
                self.assertEqual(client.store.spent(), 0)


if __name__ == '__main__':
    unittest.main()
