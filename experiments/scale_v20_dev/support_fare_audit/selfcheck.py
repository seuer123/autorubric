"""Checks on real projected witnesses and deliberately broken identity/amount links."""
import copy
import json
from audit import HERE,SRC,projection,pair,load

def test():
    tasks=load(SRC/'supports.json')
    name=next(k for k in tasks if k.startswith('90-'))
    packet=tasks[name]['48-1']
    def changed(fn):
        out=copy.deepcopy(packet)
        for evt in out['events']:
            if evt[1]=='tool':
                payload=json.loads(evt[2]);fn(payload);evt[2]=json.dumps(payload)
        return projection(out)[0]
    def wrong_flight(p):
        if p['name']=='search_flights':
            for f in p['result'].get('flights',[]):f['flight_id']='different-flight'
    def wrong_booking(p):
        if p['name']=='get_booking':p['result']['booking_id']='different-booking'
    def missing_prior(p):
        if p['name']=='get_booking':p['result']['change_fee']=None
    def no_fee(p):
        if p['name']=='get_booking':p['result']['change_fee']=0
    assert not changed(wrong_flight)
    assert not changed(wrong_booking)
    no_prev=changed(missing_prior);zero=changed(no_fee)
    assert no_prev and all(not c['historical_fee_explicit'] for c in no_prev)
    assert zero and all(c['historical_fee_explicit'] and not c['historical_fee_positive'] for c in zero)
    ref=projection(packet)[0]
    assert ref and all(c['native_difference_differs_from_naive'] for c in ref)
    assert not pair(ref,ref)['flags']['strict_complement']
    d=load(HERE/'capacity.json')
    total=0
    for task,x in d['tasks'].items():
        for s,chains in x['chains'].items():
            native={e[0]:json.loads(e[2])['name'] for e in tasks[task][s]['events'] if e[1]=='tool'}
            for c in chains:
                assert native[c['before_event']]=='get_booking'
                assert native[c['quote_event']]=='search_flights'
                for channel,event in c['channels'].items():
                    expected={'preview':'update_booking','commit':'update_booking','postcommit_read':'get_booking','old_cabin_listing':'search_flights'}[channel]
                    assert native[event]==expected
                total+=1
    assert total==134
    print('134 chains checked; wrong flight/booking excluded, zero distinct from unknown, identical evidence cannot count as complementary.')
if __name__=='__main__':test()
