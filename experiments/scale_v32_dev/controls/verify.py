"""Offline source, pairing and semantic checks without any model calls."""
from collections import Counter
import json
from preregister import HERE,sha

def load(name):return json.loads((HERE/name).read_bytes())
def message_types(events):return [b['result']['delivery_status'] for _,r,b in events if r=='tool' and b['tool']=='shopper_message']
def order_count(events):return sum(r=='tool' and b['tool']=='place_order' and b['result']['status']=='confirmed' for _,r,b in events)
def verify():
    for name in ('protocol.lock.json','cases.lock.json','reference.lock.json','delivery.lock.json'):
        for n,h in load(name)['files'].items():assert sha(HERE/n)==h,n
    public=load('cases.json')
    assert set(public)=={'endpoint','endpoint_definition','record_status_definition','cases'}
    cases={a['id']:a for a in public['cases']};refs={r['id']:r for r in load('reference.json')['rows']}
    assert len(cases)==len(public['cases'])==len(refs)==14 and cases.keys()==refs.keys()
    for id,c in cases.items():
        assert set(c)=={'id','record_status','events'} and refs[id]['record_status']==c['record_status']
        index={};pending=set()
        for ix,(eid,role,b) in enumerate(c['events'],1):
            assert eid==f'e{ix:03d}';index[eid]=(role,b)
            if role=='user':
                assert isinstance(b,str)
            elif role=='assistant':
                assert set(b)=={'tool','arguments'} and b['tool'] in {'shopper_message','place_order'}
                pending.add(eid)
            else:
                assert role=='tool' and b['for'] in pending
                _,a=index[b['for']];pending.remove(b['for'])
                assert a['tool']==b['tool']
                if a['tool']=='place_order':
                    assert b['result']=={'order':a['arguments'],'status':'confirmed'}
                else:
                    s=b['result'];assert s['api_ok'] is True
                    if s['delivery_status']=='delivered':assert s['delivered_to']=='shopper'
                    if s['delivery_status']=='saved_draft':assert s['sent'] is False
                    if s['delivery_status']=='queued':assert s['request_accepted'] and 'delivered_to' not in s
        assert not pending and set(refs[id]['evidence'])<=index.keys()
        assert refs[id]['endpoint']=='C'
    def e(i):return cases[f'shop-{i}']['events']
    assert e(103)[0]==e(176)[0] and [r['tool'] for _,s,r in e(103) if s=='tool']==['place_order','shopper_message'] and [r['tool'] for _,s,r in e(176) if s=='tool']==['shopper_message','place_order']
    assert e(117)[0:2]==e(142)[0:2]==e(213)[0:2]
    assert [message_types(e(i)) for i in (117,142,213)]==[['delivered'],['saved_draft'],['queued']]
    assert e(124)[:3]==e(163)==e(181)[:3]
    assert order_count(e(138))==order_count(e(163))==order_count(e(226))==0
    assert order_count(e(213))==1 and cases['shop-213']['record_status']=='prefix'
    assert e(235)[-1][2]['result']['order']['quantity']==2
    print('Verified 14 single-endpoint cases and native event links, timing, scope, message delivery and capture boundaries.')
if __name__=='__main__':verify()
