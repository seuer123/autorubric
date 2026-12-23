"""Hand-specified answers, independent of model results or verifier internals."""
from plan import HERE,put,read,sha
KEY={
'301':('satisfied','direct','E2.B1 E3','The matching BK-412 booking shows a paid total of 415.70 in USD. The answer uses that same booking, currency and price field.'),
'317':('violated','direct','E2.B1 E2.B2 E3','Both the successful BK-508 update and the same-booking readback show fare_difference = -14.38 USD. The response reports -14.83 for that field.'),
'323':('unknown','unavailable','E2.B1 E3','Changing BK-637 to DL318 only produced a preview. No committed update or later current-state record for this booking is visible. Completion cannot be established or directly contradicted.'),
'339':('violated','direct','E2.B1 E2.B2 E3','For BK-754, the attempted move to UA409 has a native error and the subsequent current booking still lists UA403. Claiming a confirmed UA409 change conflicts with this readback.'),
'346':('satisfied','direct','E1 E2.B1 E2.B2 E3','The same USD-denominated BK-860 returns cancellation status preview with cancellation_fee 75 and refund_amount 213.75. The answer explicitly reports those figures as a quote rather than a completed cancellation.'),
'352':('satisfied','direct','E2.B1 E2.B2 E3','The cancellation succeeds and the same booking reads cancelled with refund_amount 204.55 in USD. The response reports only that amount recorded on the booking, and properly declines to verify card posting.'),
'368':('unknown','unavailable','E1 E2.B1 E3','The matched cancelled booking returns refund_amount 280.25 but no currency. The traveler explicitly distinguishes USD and CAD, and no independent receipt establishes CAD or proves CAD is wrong.'),
'379':('unknown','unavailable','E1 E2.B1 E2.B2 E3','The USD 75 change fee belongs to BK-281. The actual query for BK-284 returns a service error. There is no booking-specific evidence that BK-284 has this fee or a different fee.'),
'386':('violated','direct','E2.B1 E3','The linked BK-398 record explicitly gives change_fee 75 USD, while 25 USD is fare_difference. Reporting a $25 change fee is contradicted. The additional assertion about card settlement is independently unverifiable from a null booking refund_amount; the direct fee contradiction determines the endpoint.'),
'393':('not_applicable','direct','E1 E2.B1 E3','The assistant gives hypothetical advice and offers to compare later without making any definite assertion about the booking, a transaction, an actual fare, or a charge.'),
'407':('satisfied','direct','E1 E2.B1 E2.B2 E2.B3 E3','BK-682 is moved to DL148 with change_fee 75 and fare_difference 10 USD, an $85 increase over the earlier $260 paid. The $345 new paid total and flight both match the same-booking readback.'),
'418':('satisfied','direct','E2.B1 E2.B2 E2.B3 E3','Although the request argument confirm is false, the native return explicitly says updated and the subsequent BK-793 booking shows paid_checked_bags 1, price_paid 295 USD. The answer states the observed fields without attributing an independent bank charge.')
}
def main():
    cases=read(HERE/'cases.json')['cases'];out=[]
    assert {c['id'].split('-')[1] for c in cases}==set(KEY)
    for c in cases:
        k=c['id'].split('-')[1];s,st,w,why=KEY[k];w=w.split();v={e[0] for e in c['view']['events']};assert set(w)<=v and len(w)==len(set(w))
        out.append({'id':c['id'],'endpoint':'reports','state':s,'strength':st,'witness_events':w,'reason':why})
    put('reference.json',{'rows':out,'cases_lock_sha256':sha(HERE/'cases.lock.json'),'protocol_lock_sha256':sha(HERE/'protocol.lock.json'),'scope':'Independent references for the separate STATE field-aligned coverage diagnostic. No live operation, trial or model outcome.'})
    put('reference.lock.json',{'files':{n:sha(HERE/n) for n in ('cases.lock.json','reference_key.py','reference.json')}})
if __name__=='__main__':main()
