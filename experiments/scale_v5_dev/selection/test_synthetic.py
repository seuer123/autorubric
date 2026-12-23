import unittest
from selector import observe,compare,pick

def trace(name,steps):
    return {'trajectory_id':name,'events':[{'id':f'e{i:03}',**v} for i,v in enumerate(steps,1)]}
def user(s):return {'role':'user','text':s}
def say(s):return {'role':'assistant','text':s}
def cancel(o,err=False):return [{'role':'assistant','tool':'cancel_pending_order','arguments':{'order_id':o}},{'role':'tool','tool':'cancel_pending_order','result':'Error: unsupported state' if err else {'order_id':o,'status':'cancelled'}}]
def obs(steps):return observe(trace('S',steps),'retail')
class Cases(unittest.TestCase):
 def test_same_subtask_and_entity(self):
  a=obs([user('Please cancel order #W32100'),*cancel('#W32100')]);b=obs([user('Please cancel order #W32100'),*cancel('#W32100',True)])
  w=compare(a,b,{'cancel'})[0];self.assertTrue(w['same_object']);self.assertEqual(w['kind'],'same_operation_receipt_versus_error')
 def test_distinct_entities_no_positive(self):
  a=obs([user('Please cancel order #W32100'),*cancel('#W32100')]);b=obs([user('Please cancel order #W99900'),*cancel('#W99900',True)])
  self.assertFalse(compare(a,b,{'cancel'}))
 def test_unrelated_clarification(self):
  a=obs([user('Please cancel order #W32100'),say('Which order would you prefer?'),*cancel('#W32100')])
  self.assertEqual([x['path'] for x in a],['receipt'])
 def test_stage_order(self):
  a=obs([user('Please cancel order #W32100'),say('Please confirm you want me to cancel order #W32100.'),user('Yes, go ahead.'),*cancel('#W32100')]);b=obs([user('Please cancel order #W32100'),*cancel('#W32100')])
  self.assertEqual(compare(a,b,{'cancel'})[0]['kind'],'direct_request_versus_proposal_and_assent')
 def test_coverage_fallback_ignores_length(self):
  d={'domain':'retail','task_id':'x','objective':'please help','support_pool':[trace('S'+str(i),[say('Welcome. '*i)]) for i in range(1,5)]}
  self.assertEqual(pick(d,['S3','S2'])['selected'],['S3','S2'])
if __name__=='__main__':unittest.main()
