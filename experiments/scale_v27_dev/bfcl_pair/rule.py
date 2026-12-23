"""Score only ordinal-aligned, native, interpretable receipt differences not shown by any single Support."""
from collections import defaultdict
from decimal import Decimal
from hashlib import sha256
import json
import math

MONEY='amount'
EFFECT='effect'
STATE='state'
FAIL='observed_error'
POS='observed_positive_receipt'
BOOL_FIELDS={'book_flight':'booking_status','cancel_booking':'cancel_status','purchase_insurance':'insurance_status','ticket_login':'success','logout':'success'}
OBJECT_CREATION={'create_ticket':'id','register_credit_card':'card_id','authenticate_travel':'access_token'}
# No generic difference in names, object IDs, prose, dates or destinations is a controlled treatment.
ALLOWED_VARIATION={'set_budget_limit':{'budget_limit'},'compute_exchange_rate':{'value','base_currency','target_currency'},
                   'get_flight_cost':{'travel_class'},'purchase_insurance':{'insurance_cost','insurance_type'}}
MONEY_ARGUMENTS={'budget_limit','value','insurance_cost','base_currency','target_currency'}
def wire(v):
    return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def num(v):
    if isinstance(v,bool) or not isinstance(v,(float,int)) or not math.isfinite(v):return None
    d=Decimal(str(v)).normalize()
    return format(d,'f') if d else '0'
def typed(v):
    if isinstance(v,dict):return ('object',tuple((k,typed(w)) for k,w in sorted(v.items())))
    if isinstance(v,list):return ('array',tuple(typed(w) for w in v))
    n=num(v)
    return ('number',n) if n is not None else (type(v).__name__,v)
def op_state(v):
    if isinstance(v,str) and v.strip().lower() in {'open','closed','resolved','pending','active','cancelled','canceled','confirmed','booked'}:
        return v.strip().lower()
    return None
def failure(r,native_error):
    return native_error is True or bool(r.get('error')) or r.get('success') is False or (isinstance(r.get('status'),str) and r['status'].lower() in {'error','failed','rejected'})
def receipt_facts(op,args,receipt,native_error):
    """Typed points, excluding generated identifiers and private values as outcomes."""
    if not isinstance(receipt,dict):return {}
    if failure(receipt,native_error):return {(EFFECT,'native_effect'):FAIL}
    points={}
    def money(k,field,unit):
        if num(receipt.get(k)) is not None:points[(MONEY,field)]=(unit,num(receipt[k]))
    if op=='set_budget_limit':money('budget_limit','daily_budget','USD')
    if op=='get_credit_card_balance':money('card_balance','card_balance','same_card_source_unit')
    if op=='compute_exchange_rate' and isinstance(args.get('target_currency'),str):
        money('exchanged_value','converted_value',args['target_currency'].upper())
    if op=='get_flight_cost' and isinstance(receipt.get('travel_cost_list'),list):
        vs=receipt['travel_cost_list']
        if all(num(x) is not None for x in vs):points[(MONEY,'economy_or_other_fare_options')]=('USD',tuple(num(x) for x in vs))
    if op=='get_all_credit_cards' and isinstance(receipt.get('credit_card_list'),dict):
        cards=receipt['credit_card_list'];points[(STATE,'card_count')]=len(cards)
        for card_id,details in cards.items():
            if isinstance(details,dict) and num(details.get('balance')) is not None:
                cid=sha256(str(card_id).encode()).hexdigest()
                points[(MONEY,'same_card_balance/'+cid)]=('same_card_source_unit',num(details['balance']))
    f=BOOL_FIELDS.get(op)
    if f and isinstance(receipt.get(f),bool):
        points[(EFFECT,'native_effect')]=POS if receipt[f] else FAIL
    if op in OBJECT_CREATION and receipt.get(OBJECT_CREATION[op]) and (op!='create_ticket' or (receipt.get('status') and 'title' in receipt)):
        points[(EFFECT,'native_effect')]=POS
    if op in ('close_ticket','resolve_ticket','edit_ticket','get_ticket','create_ticket'):
        state=op_state(receipt.get('status'))
        if state:points[(STATE,'ticket_status')]=state
        if 'priority' in receipt and num(receipt['priority']) is not None:points[(STATE,'ticket_priority')]=num(receipt['priority'])
        if op in ('close_ticket','resolve_ticket','edit_ticket') and state:points[(EFFECT,'native_effect')]=POS
    # A documented numeric/collection result is positive evidence of a reply to that call.
    if any(k[0] in (MONEY,STATE) for k in points) and (EFFECT,'native_effect') not in points:
        points[(EFFECT,'native_effect')]=POS
    return points

def observe(events):
    turn=0;calls={};scopes=defaultdict(list);users={}
    for e in events:
        if e['kind']=='user':turn+=1;users[turn]=e['source_value_sha256']
        if e['kind']=='call':calls[e['id']]=e
        if e['kind']!='tool':continue
        c=calls[e['call_id']];op=e['operation'];assert c['operation']==op and turn>0
        args=c['args'];facts=receipt_facts(op,args,e['result'],e.get('native_error'))
        scopes[(turn,users[turn],op)].append({'args':args,'fact':facts,'call':c['id'],'receipt':e['id'],'raw':e['source_value_sha256']})
    return scopes

def condition(op,a,b):
    keys=set(a)|set(b);diff=sorted(k for k in keys if k not in a or k not in b or typed(a[k])!=typed(b[k]))
    if not diff:return 'identical_operands',None
    if len(diff)!=1:return None,None
    k=diff[0]
    if k not in ALLOWED_VARIATION.get(op,set()) or k not in a or k not in b:return None,None
    if k in ('budget_limit','value','insurance_cost') and (num(a[k]) is None or num(b[k]) is None):return None,None
    if k in ('base_currency','target_currency') and not all(isinstance(m[k],str) and len(m[k])==3 and m[k].isalpha() for m in (a,b)):return None,None
    if k in ('insurance_type','travel_class') and not all(isinstance(m[k],str) and m[k] for m in (a,b)):return None,None
    return 'one_controlled_operand',k

def scalar_view(k,fact):
    category,name=k
    name='same_card_balance' if name.startswith('same_card_balance/') else name
    return {'evidence':category,'field':name,'value':fact}

def singleton_roles(group,scope,k,first,second):
    required={(typed(first['args']),first['fact'][k]),(typed(second['args']),second['fact'][k])}
    return [slot for slot,material in group.items() if required<={(typed(x['args']),x['fact'][k]) for x in material.get(scope,[]) if k in x['fact']}]

def compare(pair,group):
    a,b=pair;by_scope={};excluded=defaultdict(int)
    for scope in sorted(set(group[a])&set(group[b])):
        turn,_,op=scope;earned=[]
        for ordinal,(left,right) in enumerate(zip(group[a][scope],group[b][scope]),1):
            mode,operand=condition(op,left['args'],right['args'])
            if mode is None:excluded['objects_or_multiple_operands_not_comparable']+=1;continue
            if left['raw']==right['raw']:continue
            for key in sorted(left['fact'].keys()&right['fact'].keys()):
                x,y=left['fact'][key],right['fact'][key]
                if x==y:continue
                if key[0]==MONEY and x[0]!=y[0]:
                    # Two different currencies are not different monetary magnitudes; retain only as a named unit condition.
                    if not(op=='compute_exchange_rate' and operand=='target_currency'):continue
                singles=singleton_roles(group,scope,key,left,right)
                if singles:excluded['both_witnesses_in_one_available_role']+=1;continue
                proof={'turn':turn,'operation':op,'ordinal':ordinal,'mode':mode,'varied_operand':operand,
                       'calls':[left['call'],right['call']],'receipts':[left['receipt'],right['receipt']],
                       'facts':[scalar_view(key,x),scalar_view(key,y)],'singleton_roles_with_both':[]}
                if operand in MONEY_ARGUMENTS:proof['controlled_operand_values']=[left['args'][operand],right['args'][operand]]
                earned.append(proof)
        if earned:by_scope[f'{turn}/{op}']=earned
    # At most one vote per turn/operation in each dimension, irrespective of retries, fields, or text length.
    signature=(len(by_scope),sum(any(p['mode']=='identical_operands' for p in s) for s in by_scope.values()),
               sum(any(p['facts'][0]['evidence']==EFFECT for p in s) for s in by_scope.values()),
               sum(any(p['facts'][0]['evidence']==MONEY for p in s) for s in by_scope.values()))
    return signature,by_scope,dict(excluded)
