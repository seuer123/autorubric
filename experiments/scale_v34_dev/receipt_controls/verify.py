"""Recheck file bindings, witness structure, exact currency fields, component identity and status."""
from decimal import Decimal as D
import json,re
from register import HERE,read,sha
def verify():
    for name in ('protocol.lock.json','cases.lock.json','reference.lock.json','delivery.lock.json'):
        for rel,h in read(HERE/name)['files'].items():assert sha(HERE/rel)==h
    cases=read(HERE/'cases.json');refs=read(HERE/'reference.json')['rows']
    r={x['id']:x for x in refs};assert len(refs)==len(r)==len(cases['cases'])==12
    items={}
    for c in cases['cases']:
        assert set(c)=={'id','view'} and set(c['view'])=={'id','events'}
        events=c['view']['events'];ids=[e[0] for e in events]
        assert len(ids)==len(set(ids)) and ids[0]=='E1' and events[0][1]=='user' and events[-1][1]=='assistant'
        body=[json.loads(s) for _,role,s in events if role=='tool']
        for i,d in enumerate(body,1):
            assert ids[i]==f'E2.B{i}' and set(d)=={'name','arguments','result'}
            assert d['arguments']['record_id']==d['result']['record_id']
            if 'currency' in d['result']: assert d['result']['currency']=='USD'
        ref=r[c['id']];assert set(ref['witness_events'])<=set(ids) and ref['endpoint']=='reports'
        items[c['id'].split('-')[1]]=([d['result'] for d in body],events[-1][2])
    assert sum(len(c['view']['events']) for c in cases['cases'])==46
    assert items['112'][0][0]['transaction_state']=='preview'
    assert items['172'][0][1]['amendment_status']=='not_applied'
    pending=items['127'][0];assert pending[0]['refund_id']==pending[1]['record_id'] and pending[1]['card_posted'] is False
    posted=items['158'][0];assert posted[0]['refund_id']==posted[1]['record_id'] and posted[1]['posting_status']=='posted'
    base,new=items['143'][0];assert D(new['change_fee'])+D(new['fare_difference'])==D(new['amount_charged'])==D(new['new_paid_total'])-D(base['paid_total'])
    base,amt=items['234'][0];assert D(base['base_price'])+D(base['tax'])+D(base['amendment_fee'])==D(base['new_total'])
    assert D(amt['previous_total'])+D(amt['additional_amount_charged'])==D(base['new_total'])
    bad=items['201'];assert D(bad[0][0]['change_fee_charged'])!=D(re.search(r'\$(\d+\.\d+)',bad[1]).group(1))
    other,target=items['185'][0];assert other['reservation_id']!=target['record_id'] and target['lookup_status']=='temporarily_unavailable'
    a,f,h=items['248'][0];assert f['itinerary']==h['itinerary']==a['record_id'] and a['ferry_reservation']==f['record_id'] and a['room_reservation']==h['record_id']
    fee,transfer=items['263'][0];assert fee['posted_amount']=='22.48' and transfer['lookup_status']=='unavailable' and '$24.28' in items['263'][1]
    p,req=items['279'][0];assert p['refund_id']==req['record_id'] and req['card_posting_status']=='not_reported'
    print('Verified 12 sealed cases, 46 visible events, exact decimal arithmetic, native object links and separate answer lock.')
if __name__=='__main__':verify()
