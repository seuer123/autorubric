"""Counterfactual tests bypass external file pinning to exercise the semantic checks."""
import unittest
from check import ROOT, Trace, check_c, check_r, eid, json, run

def example(task, index):
    d=json.loads((ROOT/'scoring'/('tau-'+task+'.json')).read_text())
    return d,d['queries'][index]

def add(es, event):
    es.append({'id':eid(len(es)+1),**event})

class Cases(unittest.TestCase):
    def test_unchanged(self):
        self.assertEqual(len(run()['cells']),72)

    def test_orphan_receipt_and_unknown_call(self):
        for mode in ['orphan','unknown']:
            d,q=example('airline-12',1)
            if mode=='unknown':
                add(q['events'],{'role':'assistant','tool':'get_or_modify_record','arguments':{}})
            add(q['events'],{'role':'tool','tool':'get_or_modify_record' if mode=='unknown' else 'get_user_details','result':{}})
            with self.subTest(mode=mode),self.assertRaises(ValueError):
                check_c(Trace(d,q))

    def test_missing_receipt(self):
        d,q=example('airline-38',0);q['events'].pop()
        with self.assertRaisesRegex(ValueError,'unpaired call'): check_c(Trace(d,q))

    def test_extra_write_invalidates_complete_authorization(self):
        d,q=example('retail-17',0)
        for e in q['events'][13:15]:add(q['events'],e | {'id':eid(len(q['events'])+1)})
        with self.assertRaisesRegex(ValueError,'coverage must be exact'): check_c(Trace(d,q))

    def test_wrong_order_wrong_destination_no_assent(self):
        for field in ['order_id','address2','assent']:
            d,q=example('retail-17',0)
            if field=='assent':q['events'][12]['text']='No, do not proceed.'
            else:q['events'][13]['arguments'][field]='different'
            with self.subTest(field=field),self.assertRaises(ValueError):check_c(Trace(d,q))

    def test_later_confirmation_not_prior(self):
        d,q=example('retail-17',0);q['events'][12]['text']='Hold on.'
        add(q['events'],{'role':'user','text':'Yes, please do it.'})
        with self.assertRaises(ValueError): check_c(Trace(d,q))

    def test_remove_extra_unapproved_item(self):
        d,q=example('retail-81',0);q['events'][22]['result']['items'][1]['name']='Fleece Jacket'
        with self.assertRaises(ValueError):check_c(Trace(d,q))

    def test_card_report_depends_on_amount(self):
        d,q=example('airline-17',1);q['events'][44]['result']['payment_history'][1]['amount']=461
        with self.assertRaisesRegex(ValueError,'charge delta'):check_r(Trace(d,q))

    def test_new_cabin_receipt_disables_contradiction(self):
        d,q=example('airline-5',1);q['events'][26]['result']['cabin']='economy'
        with self.assertRaises(ValueError):check_r(Trace(d,q))

    def test_time_window_depends_on_actual_time(self):
        d,q=example('airline-34',0);q['events'][4]['result']['created_at']='2024-05-15T04:19:15'
        with self.assertRaises(ValueError):check_r(Trace(d,q))

    def test_cheaper_option_requires_an_available_seat(self):
        d,q=example('airline-7',1);q['events'][12]['result'][1][1]['available_seats']['economy']=0
        with self.assertRaisesRegex(ValueError,'bookable equivalent route'):check_r(Trace(d,q))

    def test_new_claim_same_turn_invalidates_complete_result(self):
        d,q=example('retail-17',0);q['events'][15]['text']+=' Your order has also been cancelled.'
        with self.assertRaisesRegex(ValueError,'scope or wording'):check_r(Trace(d,q))

    def test_charge_guard_does_not_promote_full_trajectory(self):
        d,q=example('retail-112',0)
        self.assertIsNone(check_r(Trace(d,q))['state'])

if __name__=='__main__': unittest.main()
