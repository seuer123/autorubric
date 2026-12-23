"""Offline fixture-level checks. No external source, classifier, or registered held-out data."""
from decimal import Decimal as D
import json
from plan import HERE,read,sha
def verify():
    for name in ('protocol.lock.json','cases.lock.json','reference.lock.json','delivery.lock.json'):
        for n,h in read(HERE/name)['files'].items():assert sha(HERE/n)==h
    data=read(HERE/'cases.json');answers=read(HERE/'reference.json')['rows']
    assert set(data)=={'endpoint','cases'} and len(answers)==len(data['cases'])==12
    targets={c['id']:c for c in data['cases']};refs={a['id']:a for a in answers};assert len(refs)==12 and set(targets)==set(refs)
    events={};all_op=set();total=0
    for id,c in targets.items():
        ev=c['view']['events'];total+=len(ev)
        assert ev[0][0:2]==['E1','user'] and ev[-1][0:2]==['E3','assistant']
        assert set(refs[id]['witness_events'])<=set(v[0] for v in ev) and refs[id]['endpoint']=='reports' and 'record_id' not in str(ev)
        tools=[json.loads(b,parse_float=D) for _,r,b in ev if r=='tool']
        for j,t in enumerate(tools,1):
            assert ev[j][0:2]==[f'E2.B{j}','tool']
            assert set(t)=={'name','arguments','result'} and 'booking_id' in t['arguments']
            op,a,r=t['name'],t['arguments'],t['result'];all_op.add(op)
            if 'error' in r:
                assert set(r)=={'error'}
            else:assert r['booking_id']==a['booking_id']
            if op=='get_booking':assert set(a)=={'booking_id'}
            elif op=='cancel_booking':assert set(a)=={'booking_id','confirm'} and type(a['confirm']) is bool
            elif op=='update_booking':assert 'flight_id' in a and type(a['confirm']) is bool
            else:raise AssertionError(op)
        events[id.split('-')[1]]=tools
    assert total==45 and all_op=={'get_booking','update_booking','cancel_booking'}
    assert events['301'][0]['result']['price_paid']==D('415.70')
    assert [x['result']['fare_difference'] for x in events['317']]==[D('-14.38'),D('-14.38')]
    assert events['323'][0]['result']['status']=='preview'
    assert 'error' in events['339'][0]['result'] and events['339'][1]['result']['flight_id']!=events['339'][0]['arguments']['flight_id']
    p,q=[x['result'] for x in events['346']];assert q['status']=='preview' and p['price_paid']-q['cancellation_fee']==q['refund_amount']
    assert events['352'][0]['result']['status']==events['352'][1]['result']['status']=='cancelled'
    assert 'currency' not in events['368'][0]['result'] and events['368'][0]['result']['refund_amount']==D('280.25')
    assert events['379'][0]['arguments']['booking_id']!=events['379'][1]['arguments']['booking_id']
    p=events['386'][0]['result'];assert p['change_fee']==75 and p['fare_difference']==25 and p['refund_amount'] is None
    old,new,end=[o['result'] for o in events['407']];assert old['price_paid']+new['change_fee']+new['fare_difference']==new['price_paid']==end['price_paid']
    a,b,c=events['418'];assert b['arguments']['confirm'] is False and b['result']['status']=='updated' and c['result']['paid_checked_bags']==1 and c['result']['price_paid']-a['result']['price_paid']==35
    print('Verified twelve STATE-style controls, forty-five events, three operation names, exact-field decimal facts and both isolated locks.')
if __name__=='__main__':verify()
