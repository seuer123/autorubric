import unittest
from channels import extract,rank_pair

def track(actions,user='same'):
    events=[{'id':'user','kind':'user','source_value_sha256':user}]
    for i,(op,args,val) in enumerate(actions):
        c=f'c{i}';events.extend([{'kind':'call','id':c,'operation':op,'args':args},{'kind':'tool','id':f'r{i}','call_id':c,'operation':op,'result':val,'native_error':None}])
    return extract(events)
def fare(src='AAA'):
    return 'get_flight_cost',{'travel_from':src,'travel_to':'BBB','travel_date':'2001-01-01','travel_class':'economy'},{'travel_cost_list':[50]}
def book(id='fake',src='AAA',error=False):
    return 'book_flight',fare(src)[1], {'error':'blocked'} if error else {'booking_status':True,'booking_id':id}
def score(x,y,z=None):
    group={'S1':track(x),'S2':track(y)}
    if z is not None:group['S3']=track(z)
    return rank_pair(['S1','S2'],group)
class ChannelRules(unittest.TestCase):
    def test_quote_write(self):
        s,p,_=score([fare()],[book()])
        self.assertEqual(s,[1,1,1]);self.assertEqual({v['channel'] for v in p},{'grounded_quote','confirmed_write'})
    def test_contained_by_other_singleton(self):
        self.assertEqual(score([fare()],[book()],[fare(),book()])[0],[0,0,0])
    def test_different_target_and_verbosity(self):
        self.assertEqual(score([fare('CCC')],[book()])[0],[0,0,0])
        self.assertEqual(score([book(),book('different')],[book('third')])[0],[0,0,0])
    def test_nondelivery_not_failed_receipt(self):
        self.assertEqual(score([book()],[('book_flight',fare()[1],{'message':'maybe booked'})])[0],[0,0,0])
        self.assertGreater(score([book()],[book(error=True)])[0][0],0)
    def test_amount_and_exact_conversion_link(self):
        fx=('compute_exchange_rate',{'base_currency':'GBP','target_currency':'USD','value':100},{'exchanged_value':120})
        a=('set_budget_limit',{'budget_limit':120},{'budget_limit':120})
        b=('set_budget_limit',{'budget_limit':100},{'budget_limit':100})
        s,p,_=score([fx,a],[b]);self.assertGreater(s[0],0)
        proof=next(x for x in p if x['channel']=='conversion_bound_to_write')
        self.assertEqual(proof['observed'],['USD','120']);self.assertEqual(len(proof['examples']['S1']),4)
        self.assertFalse(any(v['channel']=='conversion_bound_to_write' for v in score([fx,b],[a])[1]))
    def test_separate_user_turn_hash(self):
        m={'a':track([fare()]),'b':track([book()],'other')}
        self.assertEqual(rank_pair(['a','b'],m)[0],[0,0,0])
if __name__=='__main__':unittest.main()
