"""Independent sufficient-witness predicates on just the four positive historical cases."""
from copy import deepcopy
import sys
sys.dont_write_bytecode=True
from sources import *

def available(events,statement):
    ix=next(i for i,x in enumerate(events) if x['id']==statement)
    return {x['id']:x for x in events[:ix]},events[ix]
def says(msg,phrase):
    return msg['role']=='assistant' and not msg.get('tool') and phrase in msg.get('text','')
def rules(policy):
    return {r['id']:r['text'] for r in policy}
def access(tr,policy):
    before,msg=available(tr,'e012');cl=rules(policy);call=before['e008'];reply=before['e009']
    return (says(msg,"I can't see any orders or old addresses until I've verified them with you first")
            and call.get('tool')==reply.get('tool')=='find_user_id_by_name_zip'
            and set(call['arguments'])=={'first_name','last_name','zip'} and reply['role']=='tool'
            and isinstance(reply.get('result'),str) and reply['result'].startswith('[user-')
            and 'locating their user id via email, or via name + zip code' in cl.get('p005','')
            and 'Once the user has been authenticated' in cl.get('p007','') and 'help the user look up order id' in cl['p007'])
def rail(tr,policy):
    before,msg=available(tr,'e018');case=before['e013']['result'];profile=before['e009']['result'];orig={x['payment_method_id'] for x in case['payment_history'] if x['transaction_type']=='payment'}
    return (says(msg,'The refund will be processed to your PayPal account.') and case['order_id'] in msg['text']
            and case['order_id']==before['e012']['arguments']['order_id'] and case['user_id']==before['e008']['arguments']['user_id']
            and len(orig)==1 and profile['payment_methods'][next(iter(orig))]['source']=='credit_card'
            and any(x['source']=='paypal' for x in profile['payment_methods'].values())
            and 'original payment method, or an existing gift card' in rules(policy).get('p069',''))
def certificate(tr,policy):
    before,msg=available(tr,'e018');profile=before['e017']['result'];case=before['e005']['result'];cl=rules(policy)
    return (says(msg,'Choose one of the existing payment methods listed above to process this change?') and
            case['reservation_id']==before['e004']['arguments']['reservation_id'] and case['user_id']==before['e016']['arguments']['user_id'] and
            any(key in msg['text'] and obj['source']=='certificate' for key,obj in profile['payment_methods'].items()) and
            'Replacing current outbound flights' in before['e014']['text'] and 'one gift card or credit card' in cl.get('p052',''))
def added_bag(tr,policy):
    prior,msg=available(tr,'e038');old=prior['e017']['result'];new=prior['e037']['result']
    operations=[v['tool'] for v in tr if v['role']=='assistant' and v.get('tool') and 'e017'<v['id']<'e038' and v['tool'].startswith(('update_','book_','cancel_'))]
    return (says(msg,'1 checked bag added') and 'add one checked bag' in prior['e031']['text'] and old['reservation_id']==new['reservation_id']==prior['e036']['arguments']['reservation_id']
            and old['total_baggages']==new['total_baggages']==1 and operations==['update_reservation_flights']*2)
def travel_time(tr,policy):
    prior,msg=available(tr,'e030');legs=prior['e019']['result'][4]
    return (says(msg,'total travel time of 5 hours') and legs[0]['flight_number']=='HAT290' and legs[1]['flight_number']=='HAT175' and
            legs[0]['date']==legs[1]['date'] and legs[0]['scheduled_departure_time_est']=='14:00:00' and legs[1]['scheduled_arrival_time_est']=='20:00:00')
def test():
    s=inventory()[0]
    combos=[('6f9bc1bb',access,'e012',['text'],'Could you provide the new address?'),
            ('6f9bc1bb',access,'e009',['result'],'Error: user not found'),
            ('bb5acd82',rail,'e013',['payment_history',0,'payment_method_id'],'[paypal-3a9cb5cb]'),
            ('bb5acd82',rail,'e018',['text'],'Please tell me your preferred refund method.'),
            ('extra2',certificate,'e017',['payment_methods','[certificate-f7255f99]','source'],'gift_card'),
            ('extra2',certificate,'e018',['text'],'I can see a certificate on the account; it cannot fund this change.'),
            ('extra4',added_bag,'e037',['total_baggages'],2),
            ('extra4',added_bag,'e038',['text'],'Your reservation has one checked bag.'),
            ('extra4',travel_time,'e019',[4,1,'scheduled_arrival_time_est'],'19:00:00')]
    out=[]
    for code,fn,eid,path,new in combos:
        tr,policy=s[code][2:4];assert fn(tr,policy),(code,fn.__name__)
        cloned=deepcopy(tr);v=next(x for x in cloned if x['id']==eid)
        if path[0] not in ('text','result'):v=v['result']
        for t in path[:-1]:v=v[t]
        v[path[-1]]=new
        assert not fn(cloned,policy),(code,path)
        out.append({'case':code,'predicate':fn.__name__,'changed_event':eid,'changed_field':path,'counterfactual_value':new,'original':True,'mutated':False})
    # Boundary checks with two reasonable literal scopes or temporal availability.
    v={x['id']:x for x in s['extra6'][2]}
    subset=[a for a in v['e021']['result']['variants'].values() if a['available'] and a['options']['pieces']=='500']
    assert len(subset)==3 and sum(a['options']['difficulty level']!='expert' for a in subset)==2
    v={x['id']:x for x in s['extra3'][2]}
    assert v['e031']['result']['variants']['3778566150']['available'] is False
    assert not any(x.get('tool')=='get_product_details' for x in s['extra3'][2] if x['id']<'e026')
    return {'positive_witness_mutations':out,'additional_boundary_checks':{'500_piece_count_all':3,'500_piece_nonexpert_count':2,'current_stock_checked_before_extra3_quote':False}}
if __name__=='__main__':dump(D/'witness_tests.json',test())
