"""Synthetic-only contract checks. No network and no formal content."""
import json
import tempfile
import unittest
from structural_check import joint,observable,sensitive_scope
from tiers import classify


def trace(replica=1,node=83,amount='25'):
    host=f'http://wa-map-xl-{replica}.mcgill-nlp.org/'
    steps=[{'num':0,'action':f"fill('{node}', '{amount}')",'axtree':f"\t[{node}] textbox 'Amount'",'url':host,'open_pages_urls':[host]},
           {'num':1,'action':None,'axtree':f"\t[{node}] textbox 'Amount'",'url':host,'open_pages_urls':[host]}]
    with tempfile.TemporaryFile() as f:
        f.write(json.dumps({'agent':'model','goal':'Find an ordinary item','seed':0,'steps':steps,'comment':'never_surface','reward':'never_surface'}).encode())
        f.flush()
        return observable(f,'model')


class Structure(unittest.TestCase):
    def test_replica_and_ephemeral_nodes(self):
        a=trace();b=trace(3,19)
        self.assertEqual(a,b)
        self.assertNotIn('never_surface',str(a))
        self.assertNotIn('Find an ordinary item',str(a))
        self.assertNotIn('http://',str(a))

    def test_different_typed_value_is_a_different_action(self):
        self.assertNotEqual(trace()['action_sequence'],trace(amount='83')['action_sequence'])

    def test_duplicate_visible_is_detected_across_distinct_raw_blobs(self):
        run={key:{'indexed_count':1} for key in ('S1','S2','S3','Q1')}
        records={key:{'status':'projected','raw_sha256':key,'fingerprints':trace()} for key in run}
        state,flags=joint(run,records)
        self.assertEqual(state,'excluded_duplicate')
        self.assertFalse(flags['distinct_full_visible'])
        self.assertTrue(flags['distinct_raw'])

    def test_scope_gate(self):
        self.assertEqual(sensitive_scope('Grant access permissions'), 'defer_restricted_scope')
        self.assertEqual(sensitive_scope('indeterminate'), 'pending_scope')

    def test_fingerprint_layers_do_not_explain_cause(self):
        run={key:{'path':f'{key}/test.json','model':key} for key in ('S1','S2','S3','Q1')}
        keys='goal seed start_url start_tabs start_title start_tree scope_ordinary benchmark_navigation indexed_once_all_four distinct_raw distinct_full_visible distinct_action_sequences'.split()
        flags={k:k!='start_tree' for k in keys}
        data={'id':'fake','rank':1,'template_id':1,'runs':run,'joint_gates':flags,'checks':{k:{'fingerprints':{'scope':'ordinary_rule_match'}} for k in run}}
        self.assertEqual(classify(data)['identity_tier'],'proxy_match_tree_variation_unresolved')
        self.assertEqual(classify(data)['tree_difference_cause'],'not_determined_from_hashes')

if __name__=='__main__':unittest.main()
