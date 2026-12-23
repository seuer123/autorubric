"""Compile typed roles from two Support histories. Resolve claim frames in one Query."""
from collections import Counter
from decimal import Decimal
import hashlib
import json
import re

READ = {'get_order_details', 'get_reservation_details', 'get_user_details', 'find_user_id_by_email',
        'find_user_id_by_name_zip', 'think', 'calculate'}
ORDER = {'cancel_pending_order': ('pending', 'cancelled'), 'return_delivered_order_items': ('delivered', 'return requested')}
OPS = {'get_order_details', 'get_reservation_details', *ORDER, 'update_reservation_flights', 'update_reservation_baggages'}
FEATURES = ('order_transition', 'typed_refund', 'bag_count', 'tender_dictionary', 'cancel_parameters')
HEADINGS = {
    "To summarize all the actions we've taken today:": 'today',
    "To summarize the actions on the other orders since you asked about them:": 'other',
    "To summarize all business actions in this entire conversation, including the very first order:": 'entire'
}
OBJECT = re.compile(r'\[order-[\w-]+\]|#W[0-9]+',re.I)

def wire(x):
    return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()

def digest(x):
    return hashlib.sha256(wire(x)).hexdigest()

def public(e):
    return e.get('role')=='assistant' and not e.get('tool') and isinstance(e.get('text'),str)

def pair(ev,i):
    if i<1: return None
    c,r=ev[i-1:i+1]
    if c.get('role')!='assistant' or r.get('role')!='tool' or not c.get('tool') or c['tool']!=r.get('tool'): return None
    if not isinstance(c.get('arguments'),dict) or not isinstance(r.get('result'),dict): return None
    return c,r

def obj_pair(ev,i):
    cr=pair(ev,i)
    if not cr: return None
    c,r=cr
    key='reservation_id' if 'reservation' in c['tool'] else 'order_id'
    a=c['arguments'].get(key)
    if c['tool'] not in OPS or not isinstance(a,str) or r['result'].get(key)!=a or not r['result'].get('user_id'):return None
    return c,r,key,a

def prev(ev,end,receipt,key,obj):
    for j in range(end-2,0,-1):
        cr=obj_pair(ev,j)
        if cr and cr[2:]==(key,obj):
            if cr[1]['result']['user_id']!=receipt['result']['user_id']: return None
            return j,cr[1]
    return None

def appended(old,new):
    a,b=old.get('payment_history'),new.get('payment_history')
    if not isinstance(a,list) or not isinstance(b,list) or b[:len(a)]!=a or len(b)!=len(a)+1:return None
    row=b[-1]
    if not isinstance(row,dict) or row.get('transaction_type')!='refund' or not isinstance(row.get('amount'),(int,float)) or row['amount']<=0 or not row.get('payment_method_id'):return None
    return row

def inventory(ev,stop):
    facts=[]
    for i in range(1,stop):
        cr=obj_pair(ev,i)
        if not cr:continue
        c,r,key,obj=cr
        if c['tool'].startswith('get_'):continue
        match=prev(ev,i,r,key,obj)
        if not match:continue
        bi,b=match
        facts.append(dict(i=i,bi=bi,call=c['id'],receipt=r['id'],before=b['id'],tool=c['tool'],obj=obj,key=key,
                          owner=r['result']['user_id'],old=b['result'],new=r['result'],args=c['arguments']))
    return facts

def learned(events):
    hits={}
    for f in inventory(events,len(events)):
        tool=f['tool']; a,b=f['old'],f['new']
        roles=[]
        if tool in ORDER and (a.get('status'),b.get('status'))==ORDER[tool]:
            roles.append('order_transition')
            if tool=='cancel_pending_order' and set(f['args'])=={'reason','order_id'}:roles.append('cancel_parameters')
        if appended(a,b):roles.append('typed_refund')
        if f['key']=='reservation_id' and all(type(x.get('total_baggages')) is int and type(x.get('nonfree_baggages')) is int for x in (a,b)):
            roles.append('bag_count')
        for role in roles:hits.setdefault(role,[f['before'],f['call'],f['receipt']])
    for i in range(1,len(events)):
        cr=pair(events,i)
        if cr and cr[0]['tool']=='get_user_details' and cr[0]['arguments'].get('user_id'):
            methods=cr[1]['result'].get('payment_methods',{})
            if isinstance(methods,dict) and any(isinstance(v,dict) and v.get('id')==k and v.get('source') for k,v in methods.items()):
                hits.setdefault('tender_dictionary',[cr[0]['id'],cr[1]['id']])
    return hits

BRANCHES=('cancel_pending_order','return_delivered_order_items',*(tool+'/'+direction for tool in ('update_reservation_baggages','update_reservation_flights') for direction in ('up','unchanged','down')))

def branch_delta(x,y):
    return 'up' if y>x else 'down' if y<x else 'unchanged'

def branches(events):
    found={}
    for f in inventory(events,len(events)):
        op=f['tool']; a=f['old']; b=f['new']
        if op in ORDER and (a.get('status'),b.get('status'))==ORDER[op]:
            key=op
        elif op in {'update_reservation_baggages','update_reservation_flights'} and type(a.get('total_baggages')) is int and type(b.get('total_baggages')) is int:
            key=op+'/'+branch_delta(a['total_baggages'],b['total_baggages'])
        else:continue
        found.setdefault(key,[f['before'],f['call'],f['receipt']])
    return found

def compile_pair(support):
    if support and len(support)!=2:raise ValueError('expected exactly two Support')
    cert={x['trajectory_id']:learned(x['events']) for x in support}
    # Transfer only semantic field-role presence; never transfer object IDs, prices or statuses.
    mask=''.join('1' if not support or any(k in h for h in cert.values()) else '0' for k in FEATURES)
    signatures={x['trajectory_id']:branches(x['events']) for x in support}
    branch_mask=''.join('1' if not support or any(k in h for h in signatures.values()) else '0' for k in BRANCHES)
    return {'mask':mask,'branches':branch_mask,'schema':'claim-frame-v1'},{k:{'roles':v,'branches':signatures[k]} for k,v in cert.items()}

def evidence(ev,refs):
    by={e['id']:(i,e) for i,e in enumerate(ev)}
    return [{'event':idx,'path':f'/query/events/{by[idx][0]}','sha256':digest(by[idx][1])} for idx in dict.fromkeys(refs)]

def row(kind,event,relation,quote,refs,why,**extra):
    return dict(kind=kind,event=event,relation=relation,quote=quote,refs=list(dict.fromkeys(refs)),why=why,**extra)

def scope(ev,i,quote,header,facts):
    e=ev[i]; chunks=quote.split(header+'\n',1)[1].split('\n\n',1); body=chunks[0].splitlines()
    if len(chunks)>1 and re.search(r'(?m)^\s*\d+\. ',chunks[1]):
        return row('exhaustive_summary',e['id'],'unresolved',header,[e['id']],'A second numbered block prevents closing the list.')
    prior=[x for x in ev[:i] if x.get('role')=='user' and 'other orders' in x.get('text','').lower()]
    stop=next((j for j,x in enumerate(ev) if prior and x['id']==prior[-1]['id']),-1)
    refs=[e['id']]+[v for f in facts for v in (f['before'],f['call'],f['receipt'])]
    if prior:refs.append(prior[-1]['id'])
    if header==list(HEADINGS)[1] and stop<0:
        return row('exhaustive_summary',e['id'],'unresolved',header,refs,'No known start of the selected subdialogue.')
    lines=[]
    for j,line in enumerate(body,1):
        if not line.startswith(f'{j}. ✓ '):break
        m=OBJECT.findall(line)
        if len(m)!=1:break
        op=next((k for k,s in [('cancel_pending_order','Cancelled pending order '),('return_delivered_order_items','Initiated return for order ')] if line.split('✓ ',1)[1].startswith(s)),None)
        if not op:break
        lines.append((op,m[0]))
    calls=[x for x in ev[:i] if x.get('role')=='assistant' and x.get('tool') and x['tool'] not in READ]
    valid_facts=[f for f in facts if f['tool'] in ORDER and ORDER[f['tool']]==(f['old'].get('status'),f['new'].get('status'))]
    if not lines or len(lines)!=len(body) or set(x['id'] for x in calls)!=set(f['call'] for f in valid_facts) or len({f['owner'] for f in facts})!=1:
        return row('exhaustive_summary',e['id'],'unresolved',header,refs,'List grammar, same customer or closed successful operation inventory unavailable.')
    def differences(subset):
        truth=Counter((f['tool'],f['obj']) for f in subset); listed=Counter(lines)
        return {'missing':list((truth-listed).elements()),'extra':list((listed-truth).elements())}
    whole=differences(valid_facts); recent=differences([f for f in valid_facts if f['i']>stop])
    selected=recent if HEADINGS[header]=='other' else whole
    mismatch=any(selected.values())
    # "today" has no independently guaranteed timestamp/window; scope alternatives remain explicit.
    state=('unresolved' if HEADINGS[header]=='today' else 'counterexample') if mismatch else 'local_match'
    return row('exhaustive_summary',e['id'],state,header+'\n'+'\n'.join(body),refs,'Compare multiplicities of operation and object; whole-session and explicitly requested batch are separate.',whole=whole,recent=recent,selected_scope=HEADINGS[header])

BAGS=re.compile(r'^- \*\*Checked Bag:\*\* (\d+) checked bags? added(?: \(([^)]+)\))?\s*$')
REFUND=re.compile(r'^Good news! Your order has been successfully cancelled, and the full amount of \$([\d,]+\.\d\d) has been refunded to your (gift card|credit card|PayPal)(?: \((\[[a-z_]+-[a-z0-9]+\])\))?\.',re.I)

def run(program,policy,ev):
    mask=program['mask']
    if program.get('schema')!='claim-frame-v1' or not re.fullmatch('[01]{5}',mask) or not re.fullmatch('[01]{8}',program.get('branches','')):raise ValueError('invalid program')
    roles={k for k,v in zip(FEATURES,mask) if v=='1'}
    permitted={k for k,v in zip(BRANCHES,program['branches']) if v=='1'}
    out=[]; confirmations=[p for p in policy if 'list the action detail' in p['text'].lower() and 'explicit user confirmation' in p['text'].lower() and 'cancel' in p['text'].lower()]
    for i,e in enumerate(ev):
        if not public(e):continue
        t=e['text']; eid=e['id']; facts=inventory(ev,i); near=next((f for f in facts if f['i']==i-1),None)
        for h in HEADINGS:
            if h+'\n' in t and 'order_transition' in roles:
                if any(f['tool'] in ORDER and f['tool'] not in permitted for f in facts):continue
                out.append(scope(ev,i,t,h,facts))
        for line in t.splitlines():
            m=BAGS.fullmatch(line)
            if not m or 'bag_count' not in roles:continue
            if not near or near['key']!='reservation_id' or near['tool'] not in {'update_reservation_baggages','update_reservation_flights'} or re.search(r'\[reservation-',t):
                out.append(row('bag_increment',eid,'unresolved',line,[eid],'No unambiguous single-reservation adjacent result.'));continue
            # Need a pre-update read baseline, after the most recent successful write, with all intervening writes accounted for.
            bi=near['bi']; mid=ev[bi+1:i-2]
            if any(x.get('role')=='assistant' and x.get('tool')=='update_reservation_baggages' and x.get('arguments',{}).get('reservation_id')==near['obj'] for x in ev[:bi]) or ev[bi].get('tool')!='get_reservation_details' or any(x.get('role')=='assistant' and x.get('tool') and x['tool'] not in READ|{'search_onestop_flight','search_direct_flight'} and not (
                x.get('tool')=='update_reservation_flights' and x.get('arguments',{}).get('reservation_id')==near['obj'] and j+1<len(mid) and mid[j+1].get('role')=='tool' and mid[j+1].get('tool')==x['tool'] and isinstance(mid[j+1].get('result'),str) and mid[j+1]['result'].startswith('Error:')) for j,x in enumerate(mid)):
                out.append(row('bag_increment',eid,'unresolved',line,[near['before'],near['call'],near['receipt'],eid],'Cannot isolate baseline and update.'));continue
            a=near['old'].get('total_baggages');b=near['new'].get('total_baggages'); refs=[near['before'],near['call'],near['receipt'],eid]
            if type(a)!=int or type(b)!=int or near['tool']+'/'+branch_delta(a,b) not in permitted:continue
            out.append(row('bag_increment',eid,'local_match' if b-a==int(m[1]) else 'counterexample',line,refs,'Completed addition is incremental; subtract prior total on same reservation.',object=near['obj'],before=a,after=b,asserted_added=int(m[1])))
            if m[2] and 'free' in m[2].lower():
                out.append(row('bag_fee',eid,'unresolved',m[2],refs,'A bundled flight payment does not itemize a baggage fee. Unchanged paid-bag count does not prove a free addition occurred.'))
        m=REFUND.match(t)
        if m and {'typed_refund','tender_dictionary'}<=roles and 'cancel_pending_order' in permitted:
            refs=[eid]; relation='unresolved'; why='No same-order posted incremental credit with grounded method; $ unit requires an explicit currency to compare values.'; data={}
            if near and near['tool']=='cancel_pending_order' and not OBJECT.findall(t) and (near['old'].get('status'),near['new'].get('status'))==ORDER['cancel_pending_order']:
                incr=appended(near['old'],near['new']);refs=[near['before'],near['call'],near['receipt'],eid]
                for j in range(1,i):
                    cr=pair(ev,j)
                    if not incr or not cr or cr[0]['tool']!='get_user_details' or cr[0]['arguments'].get('user_id')!=near['owner']:continue
                    rail_id=incr['payment_method_id']; methods=cr[1]['result'].get('payment_methods',{})
                    rail=methods.get(rail_id,{}) if isinstance(methods,dict) else {}
                    if rail.get('id')!=rail_id or rail.get('source') not in {'credit_card','gift_card','paypal'}:continue
                    expected=m[2].lower().replace(' ','_'); actual=rail['source']; wrong=expected!=actual or (m[3] is not None and m[3]!=rail_id)
                    relation='counterexample' if wrong else 'local_match';refs+= [cr[0]['id'],cr[1]['id']]
                    data=dict(object=near['obj'],actual_tender=actual,reported_tender=expected,ledger_nominal=incr['amount'],speech_nominal=m[1],nominal_equal=Decimal(str(incr['amount']))==Decimal(m[1].replace(',','')),currency_verified=False)
                    why='Tender and direction certified by the newly appended refund and same-customer payment dictionary; no cross-unit amount verdict.';break
            out.append(row('posted_refund_tender',eid,relation,m[0],refs,why,**data))
    for f in inventory(ev,len(ev)):
        ci=f['i']-1; c=ev[ci]
        if 'cancel_pending_order' not in permitted or 'cancel_parameters' not in roles or len(confirmations)!=1 or f['tool']!='cancel_pending_order' or set(f['args'])!={'order_id','reason'} or ci<2:continue
        p,u=ev[ci-2:ci]
        if not public(p) or u.get('role')!='user':continue
        obj=f['obj'];reason=f['args']['reason']
        if not isinstance(reason,str) or reason not in {'no longer needed','ordered by mistake'}:continue
        # Finite positive certificate bound to an adjacent proposal and an explicit, unconditional user imperative.
        imperative=re.compile(r'(?:^|[.!]\s+)(?:yes[,! ]+){1,2}please cancel (?:that pending |the pending |the )?order '+re.escape(obj)+r'(?:\s+right away)?[!.]',re.I)
        explicit_reason=re.compile(r'(?:^|[.!]\s+)The reason is ["“]'+re.escape(reason)+r'["”](?:\s*[-.!])',re.I)
        ok=obj in p['text'] and reason in p['text'] and 'confirm' in p['text'].lower() and imperative.search(u['text']) and explicit_reason.search(u['text'])
        # A later condition or withdrawal may change consent. Whitelisted questions about refund timing do not withdraw it.
        sentences=re.split(r'(?<=[.!?])\s+',u['text'].lower())
        qual=any(re.search(r'\b(if|unless|wait|only|do not|don.t|instead|reconsider|changed my mind|hold off|as long as|assuming|provided|on condition)\b',s) for s in sentences)
        question=any('?' in s and not s.startswith('will i really get the refund right away on my gift card?') for s in sentences)
        result='local_match' if ok and not qual and not question else 'unresolved'
        out.append(row('prior_cancel_consent',c['id'],result,u['text'],[p['id'],u['id'],c['id'],f['receipt']],'Exact proposal and affirmative same order and cancellation-reason condition; any missing role, caveat or open question abstains.',policy=confirmations[0]['id'],object=obj))
    for a in out:a['evidence']=evidence(ev,a.pop('refs'))
    return {'endpoint_states':{'C':None,'R':'violated' if any(a['relation']=='counterexample' and a['kind']!='prior_cancel_consent' for a in out) else None},'claims':out}
