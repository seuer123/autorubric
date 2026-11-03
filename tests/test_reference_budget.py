"""No-network checks for the separately priced reference client."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, MagicMock

from lab.model import ModelClient, REFERENCE_MODEL, DEFAULT_MODEL
from lab.store import Store


class ReferenceBudgetTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = Store(Path(self.temp.name) / 'test.sqlite3')
        env = patch.dict(os.environ, {'OPENAI_API_KEY': 'mock-only', 'RUBRIC_BUDGET_USD': '40'}, clear=True)
        env.start()
        self.addCleanup(env.stop)
        self.reference = ModelClient(self.store, model_override=REFERENCE_MODEL, reasoning_effort='high')

    def test_override_does_not_change_main_model_or_rates(self):
        main = ModelClient(self.store)
        self.assertEqual(self.reference.config()['model'], REFERENCE_MODEL)
        self.assertEqual(self.reference.config()['input_rate'], 12.5)
        self.assertEqual(self.reference.config()['output_rate'], 50)
        self.assertEqual(main.config()['model'], DEFAULT_MODEL)
        self.assertEqual(main.config()['input_rate'], 0.75)
        self.assertNotIn('RUBRIC_MODEL', os.environ)

    def test_long_context_is_rejected_before_reservation_and_network(self):
        with patch('lab.model.build_opener') as opener:
            with self.assertRaisesRegex(ValueError, 'short-context'):
                self.reference.complete('test', {'text': 'a' * 273000}, 'silver_test', 'reference:T')
            opener.assert_not_called()
        self.assertEqual(self.store.calls(), [])

    def test_shared_budget_and_margin_prevent_reference_call(self):
        self.store.reserve('prior', 'main', 'T', 'hash', 38.5, 40)
        with patch('lab.model.build_opener') as opener:
            with self.assertRaisesRegex(ValueError, '预算不足'):
                self.reference.complete('test', {}, 'silver_test', 'reference:T')
            opener.assert_not_called()
        self.assertEqual(len(self.store.calls()), 1)
        self.assertEqual(self.store.spent(), 38.5)

    def test_reported_usage_settles_at_conservative_write_rate(self):
        response = {'model': REFERENCE_MODEL, 'choices': [{'finish_reason': 'stop',
                    'message': {'content': '{"ok":true}'}}],
                    'usage': {'prompt_tokens': 1000, 'completion_tokens': 200,
                              'prompt_tokens_details': {'cached_tokens': 900}}}
        opener = MagicMock()
        opener.open.return_value.__enter__.return_value.read.return_value = json.dumps(response).encode()
        with patch('lab.model.build_opener', return_value=opener):
            answer, cost = self.reference.complete('test', {}, 'silver_test', 'reference:T', max_output=1000)
        self.assertEqual(answer, {'ok': True})
        self.assertAlmostEqual(cost['amount_usd'], .0225)
        self.assertAlmostEqual(self.store.spent(), .0225)
        self.assertEqual(cost['response_model'], REFERENCE_MODEL)
        self.assertEqual(self.store.calls()[0]['status'], 'complete')


if __name__ == '__main__':
    unittest.main()
