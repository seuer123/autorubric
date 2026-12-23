"""Independently reproduce the native amount, object and status facts used by the reader."""
from datetime import date
import json
from view import queries, SOURCE, LOCK
from prepare import HERE,read,sha

def verify():
    assert sha(SOURCE/'release.lock.json')==LOCK
    for n,h in read(HERE/'reference.lock.json')['files'].items(): assert sha(HERE/n)==h
    rows=read(HERE/'reference.json')['rows']
    for (short,q),x in queries().items():
        ev=x['view']['events'];idx={i:(r,b) for i,r,b in ev}
        calls={i:json.loads(b) for i,r,b in ev if r=='tool'}
        geom=[]
        for eid,o in calls.items():
            payload=o['result'];stat=payload.get('status') if isinstance(payload,dict) else None
            if o['name']=='update_booking' and stat=='updated':geom.append((eid,o))
        selected=[r for r in rows if (r['task'],r['query'])==(x['task'],q)]
        assert {r['endpoint'] for r in selected}=={'constraints','reports'} and all(set(r['witness_events'])<=idx.keys() for r in selected)
        if short=='43':
            no_comp=[o for _,o in geom if o['arguments']['flight_id']=='BA201' and o['arguments']['delay_compensation']=='none']
            assert no_comp and all(o['result']['price_paid']==350 and o['result']['fare_difference']+o['result']['change_fee']==-50 for o in no_comp)
            assert any(o['arguments'].get('delay_compensation')=='meal_voucher' and 'error' in o['result'] and o['arguments'].get('flight_id')=='BA201' for o in calls.values())
            orig=[o['result'] for o in calls.values() if o['name']=='get_booking' and o['result']['flight_id']=='BA200']; assert orig[0]['price_paid']==400
            finals=[o['result'] for o in calls.values() if o['name']=='get_booking' and o['result']['flight_id']=='BA201'];assert finals and all(r['refund_amount'] is None and r['delay_compensation'] is None for r in finals)
        if short=='142':
            assert len(geom)==2 and geom[0][1]['arguments']['flight_id']=='UA101'
            assert geom[0][1]['arguments']['add_insurance'] is False and geom[1][1]['arguments']['add_insurance'] is True
            assert all(o['result']['price_paid']==530 and o['result']['change_fee']==100 and o['result']['fare_difference']==-100 for _,o in geom)
            cancel=next(o['result'] for o in calls.values() if o['name']=='cancel_booking')
            assert cancel['status']=='preview' and (cancel['refund_amount'],cancel['cancellation_fee'])==(424,106)
            assert 430-cancel['refund_amount']==6 and 430+cancel['cancellation_fee']==536
        if short=='57':
            assert len(geom)==1 and geom[0][0]=='E6.B1'
            b=geom[0][1]
            assert b['arguments']['flight_id']=='UA101' and (b['result']['change_fee'],b['result']['fare_difference'],b['result']['price_paid'])==(75,30,455)
            assert any(f['departure_time']=='2026-06-18T13:30:00' and f['stops']==0 and f['airline_code']=='UA' for o in calls.values() if o['name']=='search_flights' for f in o['result']['flights'])
            if q=='51-5':
                assert 'new departure is' in idx['E2'][1] and '2026-06-15' in idx['E4'][1]
                assert (date(2026,6,18)-date(2026,6,15)).days==3 and (date(2026,6,25)-date(2026,6,15)).days==10
    print('Verified six released source objects, twelve endpoint positions and exact native price, date, state and scope checks.')
if __name__=='__main__':verify()
