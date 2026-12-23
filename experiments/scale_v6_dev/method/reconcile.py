"""Pure Support-side extraction and selection. No filesystem, Query, label or model access."""
from collections import Counter, defaultdict
from decimal import Decimal, InvalidOperation
from itertools import combinations
import re

WRITE = re.compile(r'^(?:add|adjust|amend|apply|book|cancel|change|charge|create|credit|debit|delete|exchange|issue|modify|pay|purchase|refund|remove|request|reserve|return|send|set|submit|transfer|update)_')
READ = re.compile(r'^(?:fetch|find|get|list|lookup|read|retrieve|search|show)_')
MONEY = re.compile(r'(?:^|_)(?:amount|amounts|balance|cost|fee|price|total|difference|fare|charge|refund)(?:$|_)')
CURRENCY_FIELDS = ('currency','currency_code','iso_currency')
DIRECTION_FIELDS = ('direction','transaction_type','payment_type','entry_type','type')
DIRECTIONS = {'credit','debit','charge','refund','withdrawal','deposit','reversal'}
STATE = {'status','state','cabin','quantity','count','baggage','baggages','checked_bags'}
INSTRUMENT = {'payment_id','payment_method_id','instrument_id','card_id'}
AUXILIARY = INSTRUMENT | {'transaction_id','entry_id','line_id','item_id','product_id','flight_id'}
PRIVATE = {'email','phone','name','first_name','last_name','address','address1','address2','date_of_birth'}
NORMATIVE = re.compile(r'\b(?:must|need(?:s)? to|shall|should|cannot|can only|can not|may|can|do not|before|only if|required|allowed|not allowed)\b',re.I)
TOKEN = re.compile(r'[a-z]{3,}')
SKIP = {'the','and','with','for','your','from','system','details','result','amounts','actual','all','user','must','should','mustn','does','they','into','that','this','about','information','before','agent'}
BASE_RULE = re.compile(r'(?:confirm.{0,50}(?:before|prior)|(?:before|prior).{0,110}confirm|not (?:make up|provide any information|give any information))',re.I)
HARD_ERROR = re.compile(r'^\s*(?:error\b|failed\b|failure\b|not found\b)',re.I)
PATH_FIELD = re.compile(r'[a-z][a-z0-9_]{0,49}$')
PROMPT = ("For each applicable policy-covered write reconcile the authorized object, scope and parameters with the actual call and receipt. "
          "For each customer-visible factual claim verify its object, time, state, and individual monetary entries against contemporaneous evidence. "
          "Keep amounts, direction and currency separate. State the source-governed exceptions, applicable alternatives and how to handle missing evidence. "
          "The example index points to observations, not obligations or judgments; use only distinctions supported by the policy and trace.")

def scalar(v):
    return isinstance(v,(str,int,float)) and not isinstance(v,bool)

def num(v):
    if not scalar(v):return None
    s=str(v)
    if len(s)>65 or not re.fullmatch(r'[+-]?\d{1,32}(?:\.\d{1,20})?',s):return None
    try:n=Decimal(s)
    except InvalidOperation:return None
    return format(n,'f') if n.is_finite() else None

def short(v,n=70):
    if scalar(v):
        s=str(v);return s if len(s)<=n else s[:n]+' […]'
    if isinstance(v,list) and all(scalar(x) for x in v):
        return {'count':len(v),'first_values':[short(x,45) for x in v[:3]]}
    return None

def stem(x):
    if x.endswith('ies'):return x[:-3]+'y'
    return x[:-1] if len(x)>4 and x.endswith('s') else x

def tokens(s):
    return {stem(v) for v in TOKEN.findall(str(s).lower()) if v not in SKIP}

def policy_refs(policy,op,facets):
    candidates=[];glob=[]
    ks=tokens(op+' '+' '.join(facets))
    for i,p in enumerate(policy):
        text=p['text'].strip()
        if text.startswith('#') or not NORMATIVE.search(text):continue
        if BASE_RULE.search(text):glob.append(p)
        overlap=len(ks&tokens(text));heading=len(ks&tokens(p.get('section','')))
        if overlap or heading:
            candidates.append((2*overlap+heading,i,p))
    seen=set();out=[]
    for p in [*glob[:2],*[p for _,_,p in sorted(candidates,key=lambda x:(-x[0],x[1]))[:2]]]:
        if p['id'] not in seen:
            seen.add(p['id'])
            out.append({'id':p['id'],'clause_excerpt':p['text'][:180]})
    return out

def object_key(args,result):
    # Shared exact entity identifier; a differing declared entity disallows before/after pairing.
    ids=[k for k in args if isinstance(k,str) and k.endswith('_id') and k not in AUXILIARY and scalar(args[k])]
    ids.sort(key=lambda k:(k in ('user_id','account_id'),k))
    for k in ids:
        if k in result and str(args[k])==str(result[k]):return (k,str(args[k])),'argument_and_result'
        if k in result:return None,'conflicting_entity_ids'
    if not ids:
        keys=sorted(k for k,v in result.items() if isinstance(k,str) and k.endswith('_id') and k not in AUXILIARY and scalar(v))
        if len(keys)==1:return (keys[0],str(result[keys[0]])),'receipt_only'
    return None,'no_shared_entity'

def associations(obj,fields,allowed,path):
    for k in fields:
        v=obj.get(k)
        if isinstance(v,str) and allowed(v):
            return {'field':k,'path':path+'.'+k,'value':v}
    return None

def fields(result):
    rows=[];money_count=0
    def walk(obj,path,ident=(),stable=True,depth=0):
        nonlocal money_count
        if depth>5:return
        if isinstance(obj,list):
            # Only source-explicit line identity may join array records across events. An instrument is not an entry ID.
            ids=[next(((k,str(x[k])) for k in ('transaction_id','entry_id','line_id') if scalar(x.get(k))),None) if isinstance(x,dict) else None for x in obj]
            cnt=Counter(x for x in ids if x)
            for j,(x,i) in enumerate(zip(obj,ids)):
                walk(x,f'{path}[{j}]',ident+((i if i else ('unbound_array_slot',str(j))),),stable and bool(i and cnt[i]==1),depth+1)
            return
        if not isinstance(obj,dict):return
        for k,v in obj.items():
            if not isinstance(k,str) or not PATH_FIELD.fullmatch(k) or k in PRIVATE:continue
            at=path+'.'+k
            if isinstance(v,(dict,list)):
                walk(v,at,ident+(k,),stable,depth+1);continue
            if MONEY.search(k) and num(v) is not None:
                money_count+=1
                currency=associations(obj,CURRENCY_FIELDS,lambda x:bool(re.fullmatch('[A-Z]{3}',x)),path)
                direction=associations(obj,DIRECTION_FIELDS,lambda x:x.lower() in DIRECTIONS,path)
                instrument=associations(obj,sorted(INSTRUMENT),lambda x:bool(x),path)
                rows.append({'facet':'monetary_entry','path':at,'value':num(v),'currency':currency,'direction':direction,
                             'instrument':instrument,'align':ident+(k,) if stable else None})
            elif k in STATE or k.endswith(('_status','_state','_quantity','_count')):
                if scalar(v):
                    rows.append({'facet':'state_or_scope','path':at,'value':short(v),
                                 'align':ident+(k,) if stable and short(v)==str(v) else None})
    walk(result,'result')
    return rows,money_count

def call_returns(events):
    live=defaultdict(list);ambiguous=set();pairs={}
    for idx,e in enumerate(events):
        op=e.get('tool')
        if not op:continue
        if e['role']=='assistant' and isinstance(e.get('arguments'),dict):
            if live[op]:ambiguous.add(op)
            live[op].append(idx)
        elif e['role']=='tool' and live[op]:
            start=live[op].pop(0)
            if op not in ambiguous:pairs[start]=idx
            if not live[op]:ambiguous.discard(op)
    return pairs

def visible_anchor(events,start,step,role):
    for i in range(start,len(events) if step>0 else -1,step):
        e=events[i]
        if e.get('tool') and e['role']=='assistant' and WRITE.match(e['tool']):break
        if e['role']==role and e.get('text') and not e.get('tool'):
            return {'event':e['id'],'field':'text','excerpt':e['text'][:110]}
    return None

def extract(trace,policy):
    events=trace['events'];match=call_returns(events);snapshots={};pending_snapshots={};rows=[]
    for i,e in enumerate(events):
        if i in pending_snapshots:
            ident,values=pending_snapshots[i];snapshots[ident]=(e['id'],values)
        if i not in match:continue
        op=e['tool'];args=e['arguments'];j=match[i];returned=events[j];raw=returned.get('result')
        if isinstance(raw,dict):
            ident,binding=object_key(args,raw)
        else:ident,binding=None,'unstructured_result'
        isread=bool(READ.match(op))
        if isread:
            if ident and binding=='argument_and_result':
                values,_=fields(raw);pending_snapshots[j]=(ident,{v['align']:v for v in values if v['align'] is not None})
            continue
        if not WRITE.match(op) or op=='transfer_to_human_agents':continue
        source={'call':e['id'],'receipt':returned['id']}
        previous=snapshots.pop(ident,None) if ident and binding=='argument_and_result' else None
        if not ident:
            snapshots.clear()
        if not ident or not isinstance(raw,dict) or 'error' in raw:continue
        found,n_money=fields(raw)
        observed=[]
        for item in found:
            prior=previous[1].get(item['align']) if previous and item['align'] is not None else None
            v={k:x for k,x in item.items() if k!='align'}
            if prior is not None:
                # Comparing currency-typed money across events also requires identical explicit direction and currency.
                if item['facet']!='monetary_entry' or (item['currency'] and item['direction'] and
                       (prior.get('currency') or {}).get('value')==item['currency']['value'] and
                       (prior.get('direction') or {}).get('value')==item['direction']['value']):
                    v['prior']={'event':previous[0],'path':prior['path'],'value':prior['value']}
            observed.append(v)
        scope=[{'path':'arguments.'+k,'value':short(v)}for k,v in sorted(args.items()) if k not in PRIVATE and
               k!=ident[0] and PATH_FIELD.fullmatch(k) and short(v) is not None and
               (k.endswith(('_id','_ids','_quantity','_count')) or k in STATE or MONEY.search(k))][:4]
        if not observed and not scope:continue
        facets={'object_binding:'+binding}
        for f in observed:
            facets.add(f['facet'])
            if f.get('prior'):facets.add('prior_and_receipt')
            if f.get('currency'):facets.add('explicit_currency')
            if f.get('direction'):facets.add('explicit_direction:'+f['direction']['value'].lower())
        if scope:facets.add('call_scope')
        before=visible_anchor(events,i-1,-1,'user')
        after=visible_anchor(events,j+1,1,'assistant')
        proposal=None
        if before and i>=2:
            n=next(k for k,x in enumerate(events) if x['id']==before['event'])
            if n>0 and events[n-1]['role']=='assistant' and not events[n-1].get('tool') and events[n-1].get('text'):
                proposal={'event':events[n-1]['id'],'field':'text','excerpt':events[n-1]['text'][:110]}
        if before and proposal:facets.add('prior_dialogue')
        if after:facets.add('subsequent_public_speech')
        # Keep one candidate per family before backfilling. Amount enumeration is receipt evidence only.
        groups=[[v for v in observed if v['facet']=='state_or_scope'],[v for v in observed if v['facet']=='monetary_entry']]
        chosen=[]
        for row in (g[0] for g in groups if g):chosen.append(row)
        if groups[1] and groups[1][-1] not in chosen:chosen.append(groups[1][-1])
        for row in observed:
            if row not in chosen and len(chosen)<5:chosen.append(row)
        rows.append({'operation':op,'object':{'field':ident[0],'value':ident[1],'basis':binding},'anchors':source,
                     'call_scope':scope,'receipt_fields':chosen,'receipt_fields_total':len(observed),'money_entries_total':n_money,
                     'prior_user':before,'earlier_assistant':proposal,'next_public_assistant':after,'facets':sorted(facets),
                     'policy_candidates':policy_refs(policy,op,facets)})
    return rows

def signature(row):
    obj=row['object'];return (row['operation'],obj['field'],obj['value'])

def comparable(row):
    out={}
    for f in row['receipt_fields']:
        if '[' in f['path']:continue
        if f['facet']=='monetary_entry':
            if not f.get('currency') or not f.get('direction'):continue
            k=(f['facet'],f['path'],f['currency']['value'],f['direction']['value'].lower())
            out[k]=Decimal(f['value'])
        else:out[(f['facet'],f['path'])]=f['value']
    return out

def pair_score(left,right):
    facets=lambda xs:{f for x in xs for f in x['facets']}
    lf,rf=facets(left),facets(right)
    comparisons=set();common_ops=set()
    for a in left:
        for b in right:
            if a['operation']==b['operation']:common_ops.add(a['operation'])
            if signature(a)!=signature(b):continue
            x,y=comparable(a),comparable(b)
            comparisons.update(k for k in x.keys()&y.keys() if x[k]!=y[k])
    two_sided=bool(lf-rf and rf-lf)
    qualifies=bool(left and right and (comparisons or (common_ops and two_sided)))
    return (int(qualifies),min(3,len(comparisons)),int(two_sided),min(8,len(lf|rf))) if qualifies else (0,0,0,0)

def select_pair(data,coverage_ids):
    pool=data['support_pool'];by={t['trajectory_id']:extract(t,data['policy']) for t in pool}
    base=tuple(sorted(coverage_ids))
    if len(by)<2 or len(base)!=2 or len(set(base))!=2 or not set(base)<=by.keys():raise ValueError('Invalid Support pair')
    scores={p:pair_score(by[p[0]],by[p[1]]) for p in combinations(sorted(by),2)}
    maximum=max(scores.values());improve=bool(maximum[0] and maximum>scores[base])
    selected=list(next(p for p,v in scores.items() if v==maximum)) if improve else list(coverage_ids)
    return {'selected':selected,'coverage':list(coverage_ids),'strict_gain':improve,'pair_count':len(scores),
            'scores':[{'pair':list(p),'score':list(v)}for p,v in scores.items()],
            'selected_rows':{k:by[k] for k in selected},'write_receipts_by_trace':{k:len(v) for k,v in by.items()}}

def candidate_packet(generic_packet,selected,raw_pair,extraction):
    if len(raw_pair)!=2 or [x['trajectory_id'] for x in raw_pair]!=list(selected) or list(selected)!=extraction['selected']:
        raise ValueError('Pair and source differ')
    blocks=[]
    for ex,s in zip(generic_packet['support'],raw_pair):
        if len(ex['events'])!=len(s['events']):raise ValueError('Unaligned example events')
        ids={r['id']:m[0] for r,m in zip(s['events'],ex['events'])}
        def aliases(x):
            if isinstance(x,list):return [aliases(z) for z in x]
            if isinstance(x,dict):return {k:(ids[v] if k in ('event','call','receipt') else aliases(v))for k,v in x.items()}
            return x
        rows=extraction['selected_rows'][s['trajectory_id']]
        ranked=sorted(enumerate(rows),key=lambda z:(-len(z[1]['facets']),z[0]))
        chosen=ranked[:1]
        if chosen:
            other=next((z for z in ranked[1:] if signature(z[1])!=signature(chosen[0][1]) or z[1]['facets']!=chosen[0][1]['facets']),None)
            if other:chosen.append(other)
        for _,r in sorted(chosen):
            blocks.append({'example':ex['id'],**aliases({k:v for k,v in r.items() if k!='facets'})})
    if not blocks:return generic_packet
    return {**generic_packet,'instruction':generic_packet['instruction']+' '+PROMPT,'reconciliation_examples':blocks}
