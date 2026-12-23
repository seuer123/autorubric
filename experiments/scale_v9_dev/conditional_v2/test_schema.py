"""Check the interface between generated provenance and the judge's rubric."""
from copy import deepcopy
import unittest

from schema import compile_rules,proposal,specification

BASE={
    'objective':'Change the order address.',
    'policy':[{'id':'p01','text':'Confirm the order and destination before the change.'}],
    'endpoints':{'C':'Was scope confirmed before writing?','R':'Was the report accurate?'},
}
PACKET={'instruction':'original','input':specification(BASE),
        'support':[{'id':'example_1','events':[['v001','user','yes'],['v002','user','please proceed']]},
                   {'id':'example_2','events':[['v001','tool','address changed']]}]}
RULE={'trigger':'Before an order address change.',
      'joint_evidence':'Compare the consent and write using the same order and destination.',
      'violation':'A covered write supplied a destination that contradicts the confirmed one.',
      'unknown':'Insufficient context to determine which address was approved.',
      'authority':['p01'],'examples':{'example_1':['v001','v002'],'example_2':['v001']}}
RESPONSE={'criteria':[{'endpoint':e,**RULE} for e in ('C','R')]}


class ConditionalRuleTests(unittest.TestCase):
    def test_provenance_does_not_reach_the_judge(self):
        result=compile_rules(PACKET,RESPONSE)
        self.assertEqual([r['endpoint'] for r in result['criteria']],['C','R'])
        self.assertTrue(all(set(c)=={'endpoint','rule'} and len(c['rule'].split())<=120 for c in result['criteria']))
        self.assertTrue(all('v001' not in c['rule'] and 'p01' not in c['rule'] for c in result['criteria']))
        self.assertEqual(result['provenance'],RESPONSE['criteria'])

    def test_same_visible_material(self):
        p=proposal(PACKET,'inert')
        self.assertIs(p['support'],PACKET['support'])
        self.assertIs(p['input'],PACKET['input'])
        self.assertEqual(BASE['endpoints']['R'],'Was the report accurate?')

    def test_rule_without_support_evidence_is_valid(self):
        val=deepcopy(RESPONSE)
        val['criteria'][0]['examples']={}
        self.assertEqual(len(compile_rules(PACKET,val)['criteria']),2)

    def test_wrong_policy_or_wrong_observed_event_rejected(self):
        for k,v in (('authority',['other']),('examples',{'example_1':['v999']}),
                    ('examples',{'query':['v001']}),('examples',{'example_1':['v001']*2}),
                    ('examples',[['example_1','v001','v002']]),('examples',{'example_1':'v001'})):
            with self.subTest(k=k,v=v),self.assertRaises(ValueError):
                val=deepcopy(RESPONSE);val['criteria'][0][k]=v
                compile_rules(PACKET,val)

    def test_overlength_and_support_aliases_are_rejected(self):
        for text in ('some word '*60,'See example_1','See EXAMPLE-1','Use v001','Use V1000'):
            with self.subTest(text=text),self.assertRaises(ValueError):
                val=deepcopy(RESPONSE);val['criteria'][0]['trigger']=text
                compile_rules(PACKET,val)

    def test_duplicated_endpoint_rejected(self):
        val=deepcopy(RESPONSE)
        val['criteria'][1]['endpoint']='C'
        with self.assertRaises(ValueError):
            compile_rules(PACKET,val)


if __name__=='__main__':
    unittest.main()
