import hashlib
import unittest
from rule import compare,observe,wire

def track(calls,turn='shared'):
    ev=[{'kind':'user','id':'u','source_value_sha256':turn}]
    for i,(op,a,r) in enumerate(calls):
        ev.extend([{'kind':'call','id':f'c{i}','operation':op,'args':a},
                   {'kind':'tool','id':f'r{i}','call_id':f'c{i}','operation':op,'result':r,'native_error':None,'source_value_sha256':hashlib.sha256(wire(r).encode()).hexdigest()}])
    return observe(ev)
def evaluate(left,right,third=None,turn='shared'):
    m={'S1':track(left),'S2':track(right,turn)}
    if third is not None:m['S3']=track(third)
    return compare(['S1','S2'],m)
def booking(state,id='A'):
    return ('book_flight',{'travel_from':'AAA','travel_to':'BBB'}, {'booking_status':True,'booking_id':id,'transaction_id':id} if state else {'booking_status':False,'error':'Ordinary service unavailable'})
def budget(a,out):
    return ('set_budget_limit',{'access_token':'[private-identity]','budget_limit':a},{'budget_limit':out})
class Selection(unittest.TestCase):
    def test_positive_uses_explicit_status_and_common_scene(self):
        self.assertEqual(evaluate([booking(True)],[booking(False)])[0],(1,1,1,0))
        self.assertEqual(evaluate([booking(True)],[booking(False)],turn='other')[0][0],0)
    def test_generated_number_and_format(self):
        self.assertEqual(evaluate([booking(True,'A')],[booking(True,'B')])[0][0],0)
        self.assertEqual(evaluate([budget(100,100)],[budget(100.0,100.0)])[0][0],0)
    def test_new_state_only_after_second_occurrence(self):
        self.assertEqual(evaluate([booking(True)],[booking(True),booking(False)])[0][0],0)
    def test_best_singleton_is_whole_pool(self):
        score,_,r=evaluate([booking(True)],[booking(False)],[booking(True),booking(False)])
        self.assertEqual(score[0],0);self.assertEqual(r['both_witnesses_in_one_available_role'],1)
    def test_amount_and_its_unit(self):
        score,rows,_=evaluate([budget(150,150)],[budget(220,220)])
        self.assertEqual(score,(1,0,0,1))
        observed=rows['1/set_budget_limit'][0]
        self.assertEqual(observed['controlled_operand_values'],[150,220])
        self.assertEqual(observed['facts'][0]['value'],('USD','150'))
    def test_different_objects_and_missing_effect(self):
        o='get_credit_card_balance'
        self.assertEqual(evaluate([(o,{'card_id':'A'},{'card_balance':1})],[(o,{'card_id':'B'},{'card_balance':6})])[0][0],0)
        self.assertEqual(evaluate([('create_ticket',{}, {'text':'submitted'})],[('create_ticket',{}, {'error':'failed'})])[0][0],0)
    def test_multiple_comparable_values_one_vote_per_scope(self):
        a=[budget(1,1),budget(3,3)];b=[budget(2,2),budget(6,6)]
        score,rows,_=evaluate(a,b)
        self.assertEqual(score,(1,0,0,1));self.assertEqual(len(rows['1/set_budget_limit']),2)
if __name__=='__main__':unittest.main()
