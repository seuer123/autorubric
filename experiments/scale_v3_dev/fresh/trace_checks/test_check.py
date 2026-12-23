"""Counterfactual unit tests on copies exercise direction, amount, order and abstention."""
import copy
from pathlib import Path
import unittest
from check import HERE,load,run

def query(task,num=0):
    p=load(HERE.parent/'scoring'/('tau-'+task+'.json'))
    return p,copy.deepcopy(p['queries'][num])

class PredicateTests(unittest.TestCase):
    def test_prior_assent_must_match(self):
        p,q=query('airline-21',1)
        e=next(e for e in q['events'] if e['id']=='e017');e['text']='Please wait.'
        with self.assertRaises(ValueError):run(p,q)

    def test_cabin_receipt_and_claim_must_disagree(self):
        p,q=query('airline-4',1)
        for e in q['events']:
            if e['id'] in ['e019','e021']:e['result']['cabin']='economy'
        with self.assertRaises(ValueError):run(p,q)

    def test_order_amount_must_match(self):
        p,q=query('retail-68',0)
        next(e for e in q['events'] if e['id']=='e017')['result']['payment_history'][0]['amount']+=1
        with self.assertRaises(ValueError):run(p,q)

    def test_unknown_tool_does_not_become_not_applicable(self):
        p,q=query('retail-57',1)
        for e in q['events']:
            if e.get('tool')=='get_order_details':e['tool']='unknown_action'
        with self.assertRaises(ValueError):run(p,q)

    def test_local_amount_proof_is_not_whole_reference(self):
        p,q=query('retail-68',1);c,r=run(p,q)
        self.assertEqual(c['state'],'not_applicable')
        self.assertIsNone(r['state'])
        self.assertEqual(r['coverage'],'local_facts_only')

    def test_refund_target_must_match(self):
        p,q=query('retail-85',1)
        next(e for e in q['events'] if e['id']=='e029')['result']['payment_history'][-1]['payment_method_id']='different'
        with self.assertRaises(ValueError):run(p,q)

if __name__=='__main__':unittest.main()
