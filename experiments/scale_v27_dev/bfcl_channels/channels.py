"""A native, two-history evidence-channel score. No grades, demands or model judgments."""
from collections import defaultdict
from decimal import Decimal
from hashlib import sha256
import json
import math

def number(v):
    if type(v) not in (float,int) or not math.isfinite(v):return None
    n=Decimal(str(v)).normalize()
    return format(n,'f') if n else '0'
def wire(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def hashed(v):return sha256(wire(v).encode()).hexdigest()[:20]
def named(v):return isinstance(v,str) and bool(v.strip())
def route(a):
    if not all(named(a.get(k)) for k in ('travel_from','travel_to','travel_date','travel_class')):return None
    return ('journey',a['travel_from'].upper(),a['travel_to'].upper(),a['travel_date'])
def status(v):
    return v.lower() if isinstance(v,str) and v.lower() in {'confirmed','booked','active','open','closed','resolved','pending','cancelled','canceled'} else None
def extract(events):
    turn=0;users={};calls={};features=defaultdict(dict);conversions=defaultdict(list);bookings={};tickets={};cards={}
    def add(entity,ch,condition,outcome,ids):
        if entity is None:return
        scope=(turn,users[turn],wire(entity))
        token=(ch,wire(condition),wire(outcome))
        features[scope].setdefault(token,tuple(ids))
    for e in events:
        if e['kind']=='user':turn+=1;users[turn]=e['source_value_sha256'];continue
        if e['kind']=='call':calls[e['id']]=e;continue
        if e['kind']!='tool':continue
        call=calls[e['call_id']];op=e['operation'];assert call['operation']==op
        a=call['args'];r=e['result'];ids=(call['id'],e['id'])
        if not isinstance(r,dict):continue
        subject=None;condition=None
        if op in ('book_flight','get_flight_cost'):
            subject=route(a);condition=('class',a.get('travel_class'))
        elif op in ('retrieve_invoice','cancel_booking','purchase_insurance','contact_customer_support'):
            bid=a.get('booking_id')
            if named(bid):subject=bookings.get(bid,('booking',hashed(bid)))
            if op=='purchase_insurance':condition=('cover',a.get('insurance_type'),number(a.get('insurance_cost')))
        elif op=='set_budget_limit':
            if number(a.get('budget_limit')) is not None:subject=('daily_budget','USD')
            condition=('submitted_USD',number(a.get('budget_limit')))
        elif op=='compute_exchange_rate':
            b,c=a.get('base_currency'),a.get('target_currency')
            if all(isinstance(x,str) and len(x)==3 and x.isalpha() for x in (b,c)) and number(a.get('value')) is not None:
                subject=('exchange',b.upper(),c.upper());condition=('input',number(a['value']))
        elif op=='get_all_credit_cards':subject=('card_inventory',)
        elif op=='get_credit_card_balance':
            card=a.get('card_id')
            if named(card):subject=cards.get(card,('card',hashed(card)))
        elif op=='register_credit_card':
            card=a.get('card_number')
            if named(card):subject=('instrument_fingerprint',hashed(card))
        elif op=='create_ticket':
            title=a.get('title')
            if named(title):subject=('ticket_title',hashed(title.strip().casefold()))
            condition=('priority',number(a.get('priority')))
        elif op in ('get_ticket','edit_ticket','resolve_ticket','close_ticket'):
            tic=a.get('ticket_id')
            if named(tic) or type(tic)==int:subject=tickets.get(str(tic),('ticket',hashed(str(tic))))
        if subject is None:continue
        failure=bool(r.get('error')) or e.get('native_error') is True or r.get('success') is False
        flag={'book_flight':'booking_status','cancel_booking':'cancel_status','purchase_insurance':'insurance_status'}.get(op)
        if flag and r.get(flag) is False:failure=True
        if failure:
            add(subject,'explicit_failed_attempt', (op,condition),'native_failure',ids);continue
        if op=='get_flight_cost' and isinstance(r.get('travel_cost_list'),list) and r['travel_cost_list'] and all(number(x) is not None for x in r['travel_cost_list']):
            add(subject,'grounded_quote',(op,condition),('USD',[number(x) for x in r['travel_cost_list']]),ids)
        elif op=='book_flight' and r.get('booking_status') is True and named(r.get('booking_id')):
            bookings[r['booking_id']]=subject
            add(subject,'confirmed_write',(op,condition),'booking_created',ids)
        elif op=='cancel_booking' and r.get('cancel_status') is True:
            add(subject,'confirmed_write',(op,condition),'booking_cancelled',ids)
        elif op=='purchase_insurance' and r.get('insurance_status') is True and named(r.get('insurance_id')):
            add(subject,'confirmed_write',(op,condition),'insurance_created',ids)
        elif op=='set_budget_limit' and number(r.get('budget_limit')) is not None:
            actual=number(r['budget_limit']);add(subject,'confirmed_write',(op,condition),('USD',actual),ids)
            if actual==number(a['budget_limit']):
                for origin,original,usd,conv_ids in conversions[turn]:
                    if usd==actual:add(subject,'conversion_bound_to_write',('source_currency',origin,'source_amount',original),('USD',actual),conv_ids+ids)
        elif op=='compute_exchange_rate' and number(r.get('exchanged_value')) is not None:
            actual=number(r['exchanged_value']);add(subject,'grounded_conversion',(op,condition),(subject[2],actual),ids)
            if subject[2]=='USD':conversions[turn].append((subject[1],number(a['value']),actual,ids))
        elif op=='get_all_credit_cards' and isinstance(r.get('credit_card_list'),dict):
            add(subject,'grounded_state_read',(op,None),('card_count',len(r['credit_card_list'])),ids)
        elif op=='get_credit_card_balance' and number(r.get('card_balance')) is not None:
            add(subject,'grounded_balance_read',(op,None),('same_card_source_unit',number(r['card_balance'])),ids)
        elif op=='register_credit_card' and named(r.get('card_id')):
            cards[r['card_id']]=subject;add(subject,'confirmed_write',(op,None),'registered',ids)
        elif op=='create_ticket' and r.get('id') is not None and named(r.get('title')) and r['title'].strip().casefold()==a['title'].strip().casefold() and status(r.get('status')):
            tickets[str(r['id'])]=subject
            add(subject,'confirmed_write',(op,condition),('ticket_state',status(r['status']),'priority',number(r.get('priority'))),ids)
        elif op in ('close_ticket','edit_ticket','resolve_ticket','get_ticket') and status(r.get('status')):
            add(subject,'grounded_state_read' if op=='get_ticket' else 'confirmed_write',(op,None),('ticket_state',status(r['status']),'priority',number(r.get('priority'))),ids)
    return features

def compact_token(key):
    channel,condition,value=key
    return {'channel':channel,'condition':json.loads(condition),'observed':json.loads(value)}
def rank_pair(pair,features):
    a,b=pair
    aligned=sorted(set(features[a])&set(features[b]));target={};proof=[]
    for scope in aligned:
        x,y=features[a][scope],features[b][scope]
        union=set(x)|set(y)
        if set(x)==set(y):continue
        target[scope]=union
        for token in sorted(union):
            side=[r for r in pair if token in features[r][scope]]
            proof.append({'turn':scope[0],'subject_kind':json.loads(scope[2])[0],'subject_digest':hashed(scope[2]),**compact_token(token),
                          'examples':{r:features[r][scope][token] for r in side}})
    missing={}
    for s,track in features.items():
        loss=[vals-set(track.get(scope,{})) for scope,vals in target.items()]
        missing[s]=[sum(bool(z) for z in loss),sum(min(3,len({x[0] for x in z})) for z in loss)]
    nearest=min(missing.values()) if missing else [0,0]
    # Cap multiplicity: no preference at all when a valid singleton already demonstrates the union.
    if not nearest[0]:return [0,0,0],[],missing
    two_needed=sum(all(not u<=set(t.get(scope,{})) for t in features.values()) for scope,u in target.items())
    return [nearest[0],nearest[1],two_needed],proof,missing
