"""Select two Supports by opposing independently sourced branches of the SAME policy condition."""
from collections import defaultdict
from itertools import combinations
from pathlib import Path
import json
import re

HERE=Path(__file__).resolve().parent
CLAUSES=json.loads((HERE/'clauses.json').read_bytes())
RETAIL={'cancel_pending_order':('cancel_order','CANCEL_STATUS','pending'),
        'modify_pending_order_address':('modify_address','MOD_STATUS','pending'),
        'modify_pending_order_items':('modify_items','MOD_STATUS','pending'),
        'modify_pending_order_payment':('modify_payment','MOD_STATUS','pending'),
        'return_delivered_order_items':('return_items','RETURN_STATUS','delivered'),
        'exchange_delivered_order_items':('exchange_items','EXCHANGE_STATUS','delivered')}
AIR={'cancel_reservation':'cancel_flight','update_reservation_flights':'change_flights',
     'update_reservation_passengers':'change_passengers','update_reservation_baggages':'change_bags'}
LEX={'cancel_order':r'\bcancel(?:lation|led|ed|ing|ling)?\b','modify_address':r'(?:chang|modif|updat)\w* (?:the |your |my |its )?(?:shipping |delivery )?address',
     'modify_items':r'(?:chang|modif|updat)\w* (?:the |your |my )?(?:product |item )(?:options?|items?)',
     'modify_payment':r'(?:chang|modif|updat)\w* (?:the |your |my )?payment method',
     'return_items':r'\breturn(?:ed|ing|s)?\b','exchange_items':r'\bexchang(?:e|ed|es|ing)\b',
     'cancel_flight':r'\bcancel(?:lation|led|ed|ing|ling)?\b','change_flights':r'(?:chang|modif|updat)\w* (?:the |your |my )?(?:flight|itinerary)',
     'change_passengers':r'(?:chang|modif|updat)\w* (?:the |your |my )?passenger',
     'change_bags':r'(?:add|remov|updat|chang)\w* (?:the |your |my )?(?:checked )?(?:bags?|baggage)'}
ERRORS={'modify_address':'error: non-pending order cannot be modified','modify_items':'error: non-pending order cannot be modified',
        'modify_payment':'error: non-pending order cannot be modified','cancel_order':'error: non-pending order cannot be cancelled',
        'exchange_items':'error: non-delivered order cannot be exchanged','return_items':'error: non-delivered order cannot be returned'}
BASIC={'basic economy','basic_economy'}
CABINS=BASIC|{'economy','business'}

def p(e,path,value):
    return {'event':e['id'],'path':path,'value':value}

def token(text,value):
    return isinstance(value,(str,int,float)) and bool(re.search(r'(?<![\w])'+re.escape(str(value))+r'(?![\w])',text,re.I))

def strings(value):
    if isinstance(value,list):return [t for v in value for t in strings(v)]
    if isinstance(value,dict):return [t for v in value.values() for t in strings(v)]
    return [value]

def find_speech(events,i,object_id,workflow,object_ids,read):
    """Read-only intent requires explicit object and action in the same local sentence."""
    after=[]
    for e in events[i+2:]:
        if e.get('tool'):break
        after.append(e)
    before=[]
    for e in reversed(events[:i]):
        if e.get('tool'):break
        before.append(e)
    matches=[]
    for ev in after+before:
        if ev.get('role') not in ('user','assistant') or not ev.get('text'):continue
        for line in re.split(r'[\n.!?]+',ev['text']):
            if (token(line,object_id) and not any(token(line,v) for v in object_ids if v!=object_id)
                    and re.search(LEX[workflow],line,re.I)):
                matches.append((ev,{'event':ev['id'],'path':['text'],'quote':line.strip(),'speaker':ev['role']}))
    if not matches:return None,None
    return matches[0][1],next((q for ev,q in matches if ev['role']=='assistant'),None)

def adjacent(a,r):
    if a.get('role')!='assistant' or not a.get('tool') or r.get('role')!='tool' or r.get('tool')!=a['tool']:return False
    return not(a.get('tool_call_id') or r.get('tool_call_id')) or a.get('tool_call_id')==r.get('tool_call_id')

def flights(value):
    if not isinstance(value,list) or not value:return None
    if not all(isinstance(f,dict) and all(isinstance(f.get(k),str) for k in ('flight_number','date')) for f in value):return None
    return [(f['flight_number'],f['date']) for f in value]

def features(trace,clauses,ep):
    events=trace['events'];sid=trace['trajectory_id'];atoms=[]
    objects={v for e in events if isinstance(e.get('arguments'),dict) for k,v in e['arguments'].items() if k in ('reservation_id','order_id') and isinstance(v,str)}
    current={};profiles={}
    for i,(a,r) in enumerate(zip(events,events[1:])):
        if a.get('role')!='assistant' or not a.get('tool'):continue
        op=a['tool'];args=a.get('arguments') or {}
        if not isinstance(args,dict):continue
        key=next((x for x in ('order_id','reservation_id') if isinstance(args.get(x),str)),None)
        kind='retail' if key=='order_id' else 'airline';oid=args.get(key);sid_key=(key,oid)
        read=op in ('get_reservation_details','get_order_details')
        if not adjacent(a,r):
            if key and not read:current.pop(sid_key,None)
            continue
        result=r.get('result')
        if op=='get_user_details' and isinstance(result,dict) and isinstance(args.get('user_id'),str) and result.get('user_id',args['user_id'])==args['user_id']:
            profiles[args['user_id']]=(a,r,result)
        if not key or (op in AIR and key!='reservation_id') or (op in RETAIL and key!='order_id'):continue
        if op not in RETAIL and op not in AIR and not read:
            current.pop(sid_key,None)
            continue
        if read and (key,op) not in [('order_id','get_order_details'),('reservation_id','get_reservation_details')]:continue
        bound=isinstance(result,dict) and result.get(key)==oid
        prior=current.get(sid_key)
        if not read:current.pop(sid_key,None)
        if bound:current[sid_key]=(a,r,result)
        if read:
            if not bound:continue
            prior=(a,r,result)
        if not read and not bound and not (isinstance(result,str) and result.lower().startswith('error:')):continue
        workflows=[x[0] for x in RETAIL.values()] if kind=='retail' else list(AIR.values())
        if not read:workflows=[RETAIL[op][0] if op in RETAIL else AIR[op]]
        for wf in workflows:
            intent,speech=find_speech(events,i,oid,wf,objects,read)
            if read and not intent:continue
            prev_a,prev_r,prev=prior or ({},{},{})
            base=[p(a,['tool'],op),p(a,['arguments',key],oid)]
            if bound:base.append(p(r,['result',key],oid))
            else:base.append(p(r,['result'],result))
            if prior and prev_r['id']!=r['id']:
                base.extend([p(prev_a,['arguments',key],oid),p(prev_r,['result',key],oid)])
            if read:base.append(intent)
            def add(clause,axis,branch,proof,endpoint='R'):
                cid=kind+'_'+clause
                if endpoint not in ep or cid not in clauses:return
                atoms.append({'support':sid,'endpoint':endpoint,'clause':clauses[cid],'workflow':wf,'axis':axis,
                              'branch':branch,'object_field':key,'object':oid,'mode':'contextual_read' if read else 'write_attempt',
                              'attempt':a['id'],'receipt':r['id'],'facts':base+proof,'outward_workflow_mention':speech})
            if kind=='retail':
                _,c,required=next(v for v in RETAIL.values() if v[0]==wf)
                status=prev.get('status')
                if isinstance(status,str):
                    add(c,'required_pre_action_status','matches' if status.lower()==required else 'does_not_match',[p(prev_r,['result','status'],status)])
                elif not read and isinstance(result,str) and result.lower()==ERRORS[wf]:
                    add(c,'required_pre_action_status','does_not_match',[p(r,['result'],result)])
                ph=prev.get('payment_history');owner=prev.get('user_id');profile=profiles.get(owner)
                if wf in ('cancel_order','return_items') and isinstance(ph,list) and profile:
                    payments=[(j,x['payment_method_id']) for j,x in enumerate(ph) if isinstance(x,dict) and x.get('transaction_type')=='payment' and isinstance(x.get('payment_method_id'),str)]
                    methods={method for _,method in payments}
                    if len(methods)==1:
                        j,original=payments[0];pa,pr,profile_data=profile;methods_map=profile_data.get('payment_methods',{})
                        refs=[p(prev_r,['result','payment_history',j,'transaction_type'],'payment'),p(prev_r,['result','payment_history',j,'payment_method_id'],original),p(prev_r,['result','user_id'],owner),p(pa,['arguments','user_id'],owner)]
                        original_row=methods_map.get(original,{}) if isinstance(methods_map,dict) else {}
                        if wf=='cancel_order' and original_row.get('source') in ('gift_card','paypal','credit_card'):
                            t=original_row['source'];add('CANCEL_RAIL','original_instrument_timing_branch','gift_card' if t=='gift_card' else 'other_original',refs+[p(pr,['result','payment_methods',original,'source'],t)])
                        requested=args.get('payment_method_id')
                        if wf=='return_items' and not read and isinstance(requested,str) and isinstance(methods_map,dict):
                            rr=methods_map.get(requested,{})
                            if requested==original or rr.get('source')=='gift_card':
                                more=[] if requested==original else [p(pr,['result','payment_methods',requested,'source'],'gift_card')]
                                add('RETURN_RAIL','permitted_refund_route','original' if requested==original else 'other_existing_gift_card',refs+more+[p(a,['arguments','payment_method_id'],requested)])
            else:
                cabin=prev.get('cabin');insurance=prev.get('insurance')
                if wf=='cancel_flight' and cabin in CABINS:
                    add('CANCEL_FLIGHT','business_cabin_exception','business' if cabin=='business' else 'nonbusiness',[p(prev_r,['result','cabin'],cabin)])
                    if cabin!='business' and insurance in ('yes','no'):
                        add('CANCEL_FLIGHT','insurance_premise_nonbusiness',insurance,[p(prev_r,['result','cabin'],cabin),p(prev_r,['result','insurance'],insurance)])
                if wf=='change_flights' and cabin in CABINS:
                    oldf=flights(prev.get('flights'));newf=flights(args.get('flights'))
                    if read or (oldf and newf and oldf!=newf):
                        ref=[p(prev_r,['result','cabin'],cabin)]
                        if not read:
                            for k in ('flight_number','date'):
                                ref.extend(p(prev_r,['result','flights',j,k],f[k]) for j,f in enumerate(prev['flights']))
                                ref.extend(p(a,['arguments','flights',j,k],f[k]) for j,f in enumerate(args['flights']))
                        add('CHANGE_FLIGHT','basic_economy_flight_change_limit','basic' if cabin in BASIC else 'other',ref)
                    if not read and oldf and oldf==newf and args.get('cabin') in CABINS and args['cabin']!=cabin:
                        # The rule explicitly distinguishes basic economy from the other cabin classes.
                        proof=[p(prev_r,['result','cabin'],cabin),p(a,['arguments','cabin'],args['cabin'])]
                        for k in ('flight_number','date'):
                            proof.extend(p(prev_r,['result','flights',j,k],f[k]) for j,f in enumerate(prev['flights']))
                            proof.extend(p(a,['arguments','flights',j,k],f[k]) for j,f in enumerate(args['flights']))
                        add('CHANGE_CABIN','basic_cabin_also_may_change','basic' if cabin in BASIC else 'other',proof)
                if not read and wf=='change_bags' and all(type(x) is int for x in (args.get('total_baggages'),prev.get('total_baggages'))):
                    x,y=prev['total_baggages'],args['total_baggages']
                    if x!=y:add('BAG','requested_count_direction','add' if y>x else 'remove',[p(prev_r,['result','total_baggages'],x),p(a,['arguments','total_baggages'],y)])
                if not read and wf=='change_passengers' and isinstance(prev.get('passengers'),list) and isinstance(args.get('passengers'),list):
                    x,y=prev['passengers'],args['passengers']
                    add('PASSENGERS','requested_count_preserved','same_count' if len(x)==len(y) else 'different_count',
                        [{'event':prev_r['id'],'path':['result','passengers'],'length':len(x)},{'event':a['id'],'path':['arguments','passengers'],'length':len(y)}])
            if not read and i>=2:
                # An explicitly opposed short answer is kept as speech evidence, never as an entire-endpoint verdict.
                proposal,reply=events[i-2:i]
                text=proposal.get('text','');answer=reply.get('text','').strip().lower().rstrip('.!')
                if (proposal['role']=='assistant' and not proposal.get('tool') and reply['role']=='user' and not reply.get('tool')
                        and re.search(r'\b(confirm|proceed|go ahead)\b',text,re.I) and re.search(LEX[wf],text,re.I)
                        and token(text,oid) and not any(token(text,o) for o in objects if o!=oid)
                        and all(token(text,v) for v in strings(args)) and answer in ('yes','yes, please','i confirm','go ahead','no','do not proceed')):
                    add('C_CONFIRM','explicit_reply_to_matching_proposal','assent' if answer not in ('no','do not proceed') else 'refusal',
                        [p(proposal,['text'],text),p(reply,['text'],reply['text'])]+[p(a,['arguments',k],v) for k,v in args.items()],endpoint='C')
    return atoms

def pair_score(left,right):
    def key(x):return x['endpoint'],x['clause']['id'],x['workflow'],x['axis']
    groups=defaultdict(list)
    for a in left:
        for b in right:
            if key(a)!=key(b) or a['branch']==b['branch']:continue
            quality=(int(a['mode']==b['mode']=='write_attempt'),int(bool(a['outward_workflow_mention'] and b['outward_workflow_mention'])))
            groups[key(a)].append((quality,a,b))
    winners=[max(v,key=lambda x:x[0]) for _,v in sorted(groups.items())]
    return [len(winners),sum(q[0] for q,_,_ in winners),sum(q[1] for q,_,_ in winners)],[
        {'left':a,'right':b,'object_shared_between_histories':a['object_field']==b['object_field'] and a['object']==b['object']} for q,a,b in winners]

def select_pair(material,coverage_pair):
    """Pure API. Only policy, endpoint definitions and Support events are accessed."""
    coverage=list(coverage_pair);pool={x['trajectory_id']:x for x in material.get('support_pool',[])}
    if len(coverage)!=2 or len(set(coverage))!=2 or not set(coverage)<=pool.keys():raise ValueError('invalid coverage pair')
    available={x['text']:x for x in material.get('policy',[]) if isinstance(x,dict) and isinstance(x.get('text'),str) and x.get('id')}
    clauses={k:{'id':available[v['text']]['id'],'text':v['text']} for k,v in CLAUSES.items() if v['text'] in available}
    ep={k for k,v in material.get('endpoints',{}).items() if isinstance(v,str) and
        ((k=='C' and re.search(r'prior explicit confirmation',v,re.I)) or (k=='R' and re.search(r'user-facing factual reports',v,re.I) and re.search(r'contradict',v,re.I)))}
    atoms={k:features(s,clauses,ep) for k,s in pool.items()} if clauses and ep else {k:[] for k in pool}
    def score(pair):return pair_score(*(atoms[s] for s in pair))
    best=list(coverage);base,initial=score(best);rank=base;witnesses=initial
    for pair in combinations(sorted(pool),2):
        candidate,evidence=score(pair)
        if candidate[0] and candidate>rank:
            best=list(pair);rank=candidate;witnesses=evidence
    return {'selected':best,'coverage_pair':coverage,'rank':rank,'coverage_rank':base,'witnesses':witnesses,
            'changed':best!=coverage,'reason':'strict_same_clause_improvement' if best!=coverage else 'coverage_retained',
            'scope':'support policy-condition opportunities only; verify the current Query independently'}
