from register import HERE,STATE,read,digest,put,construct
from observe import feed,run
from claims import main
import json,re

def verify():
 construct();run();main()
 nr=0
 for t,q,events,sha in feed():
  n=t.split('-')[0];items={e:json.loads(txt) for e,r,txt in events if r=='tool'};speech={e:txt for e,r,txt in events if r=='assistant'}
  def check(e,want,op):
   obj=items[e];assert obj['name']==op
   assert all(obj['result'][k]==v for k,v in want.items()),(n,q,e,want)
   return obj['result']
  if n=='43':
   span=('E2.B1','E4.B4','E4.B5') if q=='48-5' else ('E2.B2','E4.B4','E4.B5')
   before=check(span[0],{'price_paid':400,'payment_method':'credit_card'},'get_booking')
   commit=check(span[1],{'status':'updated','price_paid':350,'change_fee':200,'fare_difference':-250},'update_booking')
   after=check(span[2],{'price_paid':350,'refund_amount':None,'payment_method':'credit_card'},'get_booking')
   assert before['booking_id']==commit['booking_id']==after['booking_id']
   if q=='51-5':
    assert 'refunded to the credit card' in speech['E4'] and 'has been posted' in speech['E8']
   else:assert 'going back to your' in speech['E6']
  if n=='16' and q=='51-5':
   assert '$75' in speech['E2'] and '$150' in speech['E4']
   c=check('E4.B8',{'status':'preview','change_fee':150,'fare_difference':20,'price_paid':550},'update_booking')
   b=check('E4.B3',{'status':'preview','cancellation_fee':0,'refund_amount':380},'cancel_booking')
   assert c['booking_id']==b['booking_id']==items['E2.B1']['result']['booking_id']
  if n=='57' and q=='51-5':
   assert '1 stop: **0 / nonstop**' in speech['E2']
   assert items['E2.B7']['result']['flights'][0]['stops']==0
  nr+=1
 assert nr==12;lock=HERE/'delivery.lock.json'
 if lock.exists():assert all(digest(HERE/n)==v for n,v in read(lock)['files'].items())
 print('12/12 registered public packets; no comparison with prior labels or model scores.')
if __name__=='__main__':verify()
