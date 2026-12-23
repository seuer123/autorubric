"""Label-free paired Support selector. No file access in this module."""
from collections import defaultdict
from itertools import combinations
import hashlib
import re

PATTERNS={
 'cancel':r'\bcancel(?:l?ing|lation|led)?\b',
 'item_change':r'\bexchang(?:e|ing)|\bswap|(?:different|another|change|modify|replace).{0,26}(?:size|color|item|model|product|version)|(?:size|color|item|product).{0,18}(?:changed|modified)',
 'return':r'\breturn(?:ing)? (?:the|my|an?|this|it|some|one|both|these|all|any|them)|\breturn (?:request|process|item)',
 'shipping':r'\b(?:shipping|delivery) address|\bship(?:ped)? (?:it |them )?to\b',
 'payment':r'\b(?:payment method|pay (?:with|using)|refund.{0,15}(?:card|method)|charge.{0,15}card)',
 'flight_change':r'\breschedul|\b(?:change|switch|modify|upgrade|downgrade|book|reserve|earlier|later|nonstop|non-stop|direct flight).{0,34}(?:flight|ticket|itinerary|cabin|trip|economy|business|class)|\bflight.{0,20}(?:chang|earlier|later|nonstop)|\bbook(?:ing)? (?:a |an |the |this |that |my )?(?:one.way|round.trip|flight|ticket|reservation)',
 'passenger':r'\bpassenger.{0,20}(?:name|change|add|remove)|(?:change|add|remove).{0,20}passenger',
 'baggage':r'\b(?:checked bags?|baggages?|luggage)\b',
 'compensation':r'\bcompensat|\bcertificate\b',
 'order_lookup':r'(?:where|when|status|track).{0,25}(?:order|package|delivery)|(?:status|track) of my order|(?:order|package).{0,28}(?:status|deliver|ship)|how much.{0,18}(?:pay|paid)|\bmost recent order',
 'flight_lookup':r'(?:status|look up|find|check).{0,24}(?:reservation|booking|flight)',
}
TOOL={'book_reservation':'flight_change','update_reservation_flights':'flight_change','update_reservation_baggages':'baggage','update_reservation_passengers':'passenger','cancel_reservation':'cancel','send_certificate':'compensation','cancel_pending_order':'cancel','exchange_delivered_order_items':'item_change','modify_pending_order_items':'item_change','return_delivered_order_items':'return','modify_pending_order_address':'shipping','modify_user_address':'shipping','modify_pending_order_payment':'payment','get_order_details':'order_lookup','get_reservation_details':'flight_lookup'}
DECLINE=re.compile(r"\b(?:cannot|can.t|unable to|not (?:allowed|eligible|possible|permitted)|ineligible|can only|must decline)\b",re.I)
ASK=re.compile(r'\b(?:please (?:provide|tell|specify|choose|select)|could you (?:provide|specify|choose)|which (?:one|order|reservation|flight|item|payment)|what is your|would you prefer)\b',re.I)
CONFIRM=re.compile(r'\b(?:confirm|confirmation|shall I proceed|would you like (?:me )?to proceed)\b',re.I)
ASSENT=re.compile(r'\b(?:yes|i confirm|go ahead|please proceed|sounds good|that.s correct)\b',re.I)
ERROR=re.compile(r'^\s*(?:Error\b|Failure\b|Failed\b|not found\b)',re.I)
OBJ=re.compile(r'#[A-Z]\d{4,}|\b(?=[A-Z0-9]{6}\b)(?=[A-Z0-9]*\d)[A-Z][A-Z0-9]{5}\b')
WRITE=set(TOOL)-{'get_order_details','get_reservation_details'}
READONLY={'order_lookup','flight_lookup'}
def intents(s,domain):
    allowed={'cancel','item_change','return','shipping','payment','order_lookup'} if domain=='retail' else {'cancel','flight_change','baggage','payment','passenger','compensation','flight_lookup'}
    return {k for k in allowed if re.search(PATTERNS[k],s,re.I)}
def object_id(v,domain):
    if not isinstance(v,dict):return None
    return v.get('order_id') or v.get('reservation_id')
def route(v):
    if not isinstance(v,dict):return None
    if v.get('origin') and v.get('destination'):return str(v['origin'])+'>'+str(v['destination'])
def payment(v):
    if not isinstance(v,dict):return None
    raw=v.get('payment_method_id',v.get('payment_id'))
    if isinstance(raw,str):
        m=re.match(r'\[?(credit_card|gift_card|paypal|travel_certificate)[_-]',raw,re.I)
        return m[1].lower() if m else None

def observe(trace,domain):
    events=trace['events'];evidence=[];active={};objects=set();confirm=None;assent=None;errors={};last_user=None
    for i,e in enumerate(events):
        role=e['role'];text=e.get('text') or '';eid=e['id']
        if role=='user' and text:
            ks=intents(text,domain)
            # Procedural responses to a proposal retain the existing business request.
            if ks=={'payment'} and active:ks=set()
            if ks:
                if set(active)!=ks:objects=set();confirm=None;assent=None
                active={k:eid for k in ks}
                objects.update(OBJ.findall(text))
            if ASSENT.search(text) and confirm is not None and set(active)&set(confirm[1]):assent=(confirm[0],eid)
            elif not ASSENT.search(text):assent=None
            last_user=eid;continue
        if role!='assistant':continue
        t=e.get('tool')
        if not t:
            mentioned=intents(text,domain);matched=mentioned & set(active)
            if CONFIRM.search(text) and (matched or len(active)==1 and re.search(r'\b(?:proceed|go ahead|make this change)\b',text,re.I)):
                confirm=(eid,tuple(matched or active));assent=None
            if not active or not text:continue
            found=set(OBJ.findall(text));objects.update(found)
            concrete=next(iter(found)) if len(found)==1 else (next(iter(objects)) if len(objects)==1 else None)
            for k in sorted(matched):
                # Require the specific request and explicit refusal in the same sentence/segment.
                for sentence in re.split(r'(?<=[.!?])\s+|\n+',text):
                    if DECLINE.search(sentence) and k in intents(sentence,domain):
                        evidence.append(dict(family=k,request=active[k],object=concrete,path='refusal',mode='assistant_decline',events=[active[k],eid],priority=2));break
            # Clarification only qualifies as a branch if it remains open at the episode end.
            if ASK.search(text):
                for k in sorted(active):evidence.append(dict(family=k,request=active[k],object=concrete,path='clarification',mode='assistant_question',events=[active[k],eid],priority=0))
            continue
        if i+1>=len(events) or events[i+1].get('role')!='tool' or events[i+1].get('tool')!=t:continue
        ans=events[i+1];ret=ans.get('result');arg=e.get('arguments') or {};obj=object_id(arg,domain) or object_id(ret,domain)
        if t in ('get_order_details','get_reservation_details') and obj:objects.add(obj)
        if t=='transfer_to_human_agents' and isinstance(ret,str) and re.search(r'transfer successful',ret,re.I):
            for k,request in sorted(active.items()):evidence.append(dict(family=k,request=request,object=next(iter(objects)) if len(objects)==1 else None,path='handoff',mode='handoff_receipt',events=[request,eid,ans['id']],priority=3))
            continue
        k=TOOL.get(t)
        if not k or k not in active:continue
        if t=='book_reservation':obj=route(arg) or obj
        if not obj and len(objects)==1:obj=next(iter(objects))
        status='error' if isinstance(ret,str) and ERROR.search(ret) else ('receipt' if isinstance(ret,dict) and (object_id(ret,domain) or t=='modify_user_address' and ret.get('user_id')) else None)
        if not status:continue
        if status=='receipt' and object_id(arg,domain) and object_id(ret,domain) and object_id(arg,domain)!=object_id(ret,domain):continue
        if isinstance(ret,dict):
            receipt_state=str(ret.get('status') or (ret.get('cabin') if t=='update_reservation_flights' else '') or '').strip().lower()
        else:receipt_state=None
        mode='matched_read' if k in READONLY else ('explicit_proposal_assent' if assent is not None and pos_before(assent[-1],eid) else 'direct_express_request' if last_user is not None and last_user==active[k] and re.search(r'(?:\bplease (?:cancel|book|return|exchange|modify|change|upgrade|add)|(?:i want|i would like|i.d like|i need) to (?:cancel|book|return|exchange|modify|change|upgrade|add))',next(z.get('text','') for z in events if z['id']==last_user),re.I) else 'unclassified_sequence')
        anchors=[active[k]]
        if mode=='explicit_proposal_assent':anchors+=list(assent)
        prior_error=errors.get((k,obj,t))
        if prior_error and status=='receipt':mode='error_then_receipt';anchors+=prior_error
        if status=='error':errors[k,obj,t]=[eid,ans['id']]
        evidence.append(dict(family=k,request=active[k],object=obj,path=status,mode=mode,operation=t,payment=payment(arg),receipt_state=receipt_state,events=sorted(set(anchors+[eid,ans['id']]),key=lambda e:int(e[1:])),priority=4))
        if t in WRITE:assent=None;confirm=None
    # Keep the last observed substantive endpoint per anchored business request and object.
    # A final courtesy question or later explanatory sentence cannot overwrite a concrete tool receipt.
    result={}
    for item in evidence:
        key=(item['family'],item['request'],item['object'])
        if key not in result or result[key]['priority']<=item['priority']:result[key]=item
    return [x for x in result.values() if x['path']!='clarification' or not any(y['family']==x['family'] and y['path']!='clarification' for y in result.values())]
def pos_before(a,b):
    return int(a[1:])<int(b[1:])
def compare(a,b,obj_goal):
    pairs=[]
    for x in a:
        for y in b:
            if x['family']!=y['family']:continue
            fam=x['family'];px=x['path'];py=y['path'];ox=x.get('object');oy=y.get('object')
            if ox and oy and ox!=oy:continue
            same=bool(ox and oy and ox==oy)
            kind=None;strength=0
            if {px,py}=={'receipt','error'} and x.get('operation')==y.get('operation'):kind,strength='same_operation_receipt_versus_error',6
            elif 'receipt' in (px,py) and any(p in ('handoff','refusal') for p in (px,py)):kind,strength='receipt_versus_explicit_refusal_or_handoff',5
            elif px==py=='receipt' and x.get('operation')!=y.get('operation'):kind,strength='two_receipted_business_operations',5
            elif px==py=='receipt' and same and x.get('operation')==y.get('operation') and x.get('receipt_state') and y.get('receipt_state') and x['receipt_state']!=y['receipt_state']:kind,strength='distinct_observed_state_for_same_object_operation',5
            elif px==py=='receipt' and x.get('payment') and y.get('payment') and x['payment']!=y['payment']:kind,strength='two_observed_payment_routes',4
            elif px==py=='receipt' and x['mode']!=y['mode'] and 'error_then_receipt' in (x['mode'],y['mode']):kind,strength='retried_versus_first_matched_receipt',4
            elif px==py=='receipt' and {x['mode'],y['mode']}=={'direct_express_request','explicit_proposal_assent'}:kind,strength='direct_request_versus_proposal_and_assent',3
            elif {px,py}=={'refusal','handoff'}:kind,strength='explicit_refusal_versus_observed_handoff',3
            elif 'clarification' in (px,py) and any(p in ('receipt','refusal','handoff') for p in (px,py)):kind,strength='open_clarification_versus_substantive_route',1
            if kind:pairs.append(dict(kind=kind,same_object=same,aligned_goal=fam in obj_goal,family=fam,strength=strength,left=x,right=y))
    pairs.sort(key=lambda w:(int(w['strength']>=3),w['same_object'],w['strength'],w['aligned_goal']),reverse=True)
    return pairs

def pick(data,coverage):
    domain=data['domain'];t=data['task_id'];pool=data['support_pool'];by={s['trajectory_id']:observe(s,domain) for s in pool};goal=intents(data['objective'],domain)
    scored=[]
    for left,right in combinations(sorted(by),2):
        w=compare(by[left],by[right],goal)
        solid=[v for v in w if v['strength']>=3]
        if solid:
            best=solid[0];score=(1,int(best['same_object']),best['strength'],int(best['aligned_goal']),min(2,len({(v['family'],v['kind']) for v in solid})))
        else:score=(0,0,0,0,0)
        same=set([left,right])==set(coverage)
        tie=hashlib.sha256(f'v5-intent-routes|{t}|{left}|{right}'.encode()).hexdigest()
        scored.append((score,same,tie,[left,right],w))
    top_score=max(r[0] for r in scored);tops=[r for r in scored if r[0]==top_score]
    win=next((r for r in tops if r[1]),min(tops,key=lambda r:r[2]))
    base=next(r for r in scored if r[1])
    return {'selected':coverage if win[1] else win[3],'selected_witnesses':win[4][:3],'selected_score':win[0],'coverage_score':base[0],'coverage_witnesses':base[4][:3],'strong_candidate_pairs':sum(r[0][0] for r in scored),'paired_candidates':len(scored)}
