"""Same-information prompt control and strict citation normalization."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from lab.engine import selector_information, selection_material, estimate_tokens
from lab.service import Lab, exact_quote, citation_catalog, resolve_citation, source_text

ROOT=Path(__file__).resolve().parents[1]


class PromptBaselineTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        (self.root/'data').mkdir()
        t=json.loads((ROOT/'data/fixture_refund.json').read_text())['tasks'][0]
        t['id']='public-unit';t['split']='dev';t['provenance']={'kind':'public'}
        (self.root/'data/test.json').write_text(json.dumps({'schema_version':1,'tasks':[t]}))
        self.lab=Lab(self.root)
        self.task=t
        self.ids=[tr['id'] for tr in t['trajectories'] if tr['role']=='support']
        self.budget=estimate_tokens(selection_material(t,[self.ids[0]]))

    def test_oracle_exposes_all_nonempty_subsets_with_exact_costs(self):
        info=selector_information(self.task,self.budget)
        self.assertTrue(info['oracle_complete'])
        self.assertEqual(len(info['subset_cost_oracle']),2**len(self.ids)-1)
        for row in info['subset_cost_oracle']:
            self.assertEqual(row['material_bytes'],estimate_tokens(selection_material(self.task,row['selected_ids'])))
        self.assertIn('relation_groups',info)
        self.assertIn('compiled_features',info)
        for tr in self.task['trajectories']:
            if tr['role']=='query':self.assertNotIn(tr['id'],json.dumps(info))

    def test_prompt_gets_one_costed_feedback_round_without_fallback(self):
        cost={'amount_usd':0.01,'call_id':'mock','cached':False}
        with patch.object(self.lab.model,'complete',side_effect=[({'selected_ids':self.ids},cost),({'selected_ids':self.ids[:1]},cost)]) as call:
            result=self.lab.select(self.task['id'],'prompt',self.budget)
        self.assertEqual(call.call_count,2)
        self.assertFalse(result['trace'][0]['within_budget'])
        self.assertTrue(result['trace'][1]['within_budget'])
        self.assertAlmostEqual(result['cost']['amount_usd'],.02)
        self.assertIn('measured_feedback',call.call_args_list[1].args[1])

    def test_two_invalid_selections_fail_and_are_auditable(self):
        cost={'amount_usd':.01,'call_id':'mock','cached':False}
        with patch.object(self.lab.model,'complete',return_value=({'selected_ids':['not-a-real-id']},cost)) as call:
            with self.assertRaises(ValueError):self.lab.select(self.task['id'],'prompt',self.budget)
        self.assertEqual(call.call_count,2)
        self.assertEqual(len(self.lab.store.list('selection_failure')),1)
        self.assertEqual(self.lab.store.list('selection'),[])

    def test_citation_normalization_does_not_allow_paraphrase(self):
        self.assertEqual(exact_quote('"Only delivered orders."','Only delivered orders.'),'Only delivered orders.')
        with self.assertRaises(ValueError):exact_quote('Only shipped orders.','Only delivered orders.')
        with self.assertRaises(ValueError):exact_quote('""','Only delivered orders.')

    def test_catalog_repairs_only_to_actual_visible_source_spans(self):
        catalog=citation_catalog(self.task)
        item={'source_id':next(iter(catalog)),'source':'a made up quote'}
        resolve_citation(item,self.task)
        self.assertEqual(item['source'],catalog[item['source_id']]['text'])
        self.assertIn(item['source'],source_text(self.task))
        with self.assertRaises(ValueError):resolve_citation({'source_id':'not-real'},self.task)
        self.assertNotIn('query-Q1',json.dumps(catalog))


if __name__=='__main__':unittest.main()
