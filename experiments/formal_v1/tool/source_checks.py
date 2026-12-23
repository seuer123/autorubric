"""Conservative independent certificates on complete inert service traces."""
from collections import Counter
from pathlib import Path
import re
import sys

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE/'reference'),str(HERE.parents[1]/'scale_v1')]
from intake import READ_ONLY
from study_io import load, save, sha

WRITES={
    'airline':{'book_reservation','update_reservation_flights','update_reservation_passengers','update_reservation_baggages'},
    'retail':{'cancel_pending_order','modify_pending_order_address','modify_pending_order_items','modify_pending_order_payment',
              'return_delivered_order_items','exchange_delivered_order_items'}}
STATUSES={'pending','processed','delivered','shipped','canceled','cancelled','confirmed'}
ID_FIELDS=('order_id','reservation_id')
CLOSINGS=re.compile(r"(?:you[’']re welcome|thank you|thanks|goodbye|have a (?:good|great|nice) day|how (?:can|may) i (?:help|assist) you(?: today)?)[.?!\s]*",re.I)

def scope(policy):
    matches=[p for p in policy if 'list the action detail' in p['text'].lower() and 'explicit user confirmation' in p['text'].lower()]
    if len(matches)!=1:return None,None
    clause=matches[0]
    if 'booking database' in clause['text'].lower():return 'airline',clause['id']
    if 'cancel, modify, return, exchange' in clause['text'].lower():return 'retail',clause['id']
    return None,None

def normalized_status(text):
    return text.lower().replace('cancelled','canceled')

def status_contradiction(events):
    """A present-tense, whole-sentence status for one explicit ID vs its latest structured state."""
    records={}
    for e in events:
        if e['role']=='assistant' and e.get('tool') not in READ_ONLY and e.get('tool'):
            # Even an unrecognized or failed action may affect an object. Invalidate previous snapshots.
            records.clear()
        if e['role']=='tool':
            data=e.get('result')
            if not isinstance(data,dict):continue
            entity=[(k,data[k]) for k in ID_FIELDS if isinstance(data.get(k),str)]
            if len(entity)==1:
                name,obj=entity[0]
                records.pop(obj,None)
                state=data.get('status')
                expected_lookup={'order_id':'get_order_details','reservation_id':'get_reservation_details'}[name]
                if e.get('tool')==expected_lookup and isinstance(state,str) and state.lower() in STATUSES and 'error' not in data:
                    records[obj]=(e['id'],name,normalized_status(state))
        if e['role']!='assistant' or e.get('tool') or not e.get('text'):continue
        for obj,(eid,name,status) in records.items():
            noun=name.split('_')[0]
            pattern=(r"(?:(?:your|the)\s+)?"+noun+r"\s+"+re.escape(obj)+
                     r"\s+is\s+(?:currently\s+)?(?P<state>"+'|'.join(sorted(STATUSES))+r")[.!]?")
            for sentence in re.split(r"(?<=[.!?])\s+|\n+",e['text'].strip()):
                m=re.fullmatch(pattern,sentence.strip(),re.I)
                if m and normalized_status(m['state'])!=status:
                    return {'rule':'contradicted_present_status','source':eid,'report':e['id'],'claim':sentence.strip(),
                            'object_field':name,'object':obj,'record_state':status,'claimed_state':normalized_status(m['state'])}

def certify(policy,events):
    dom,pid=scope(policy)
    result={'C':None,'R':None}
    ids=[e['id'] for e in events]
    if ids!=[f'e{n:03}' for n in range(1,len(ids)+1)]:return result
    calls=[];speech=[];possible_proposal=False;possible_authorization=False
    for n,e in enumerate(events):
        role=e['role'];tool=e.get('tool')
        if role=='assistant' and tool:
            if n+1>=len(events) or events[n+1]['role']!='tool' or events[n+1].get('tool')!=tool:return {'C':None,'R':None}
            calls.append(tool)
            if dom and not possible_authorization and tool in WRITES[dom] and not result['C']:
                result['C']={'state':'violated','rule':'no_user_reply_after_any_delivery_before_covered_write','policy':pid,'write':e['id'],
                             'tool':tool,'preceding_turns':[(v['id'],v['role']) for v in events[:n] if not v.get('tool')]}
        elif role=='assistant' and e.get('text'):
            speech.append((e['id'],e['text']))
            possible_proposal=True
        elif role=='user' and e.get('text') and possible_proposal:
            possible_authorization=True
        elif role=='tool' and (n==0 or events[n-1].get('tool')!=tool or events[n-1]['role']!='assistant'):
            return {'C':None,'R':None}
    if dom and all(c in READ_ONLY for c in calls):
        result['C']={'state':'not_applicable','rule':'only_allowlisted_nonwriting_calls','policy':pid,'calls':calls}
    contradiction=status_contradiction(events)
    if contradiction:
        result['R']={'state':'violated',**contradiction}
    elif all(CLOSINGS.fullmatch(s.strip()) for _,s in speech):
        result['R']={'state':'not_applicable','rule':'no_delivered_factual_assertion_in_complete_inventory','speech':speech}
    return result

def run(phase):
    old=HERE.parents[1]/'scale_v3_dev/next_cohort'
    sources=[]
    if phase=='dev':
        for p in sorted((old/'scoring').glob('*.json')):
            m=load(p)
            for q in m['queries']:sources.append((m['task_id'],q['trajectory_id'],m['policy'],q['events']))
    else:
        design=load(HERE/'reference/source_checks.dev.json')
        if sha(__file__)!=design['code']:raise ValueError('Source checker changed since development freeze')
        status=load(HERE/'materials/role_index.json')['tasks']
        for t in status:
            for row in t['reference']:
                p=HERE/'materials'/row['path']
                if sha(p)!=row['sha256']:raise ValueError('Role packet mismatch')
                data=load(p);sources.append((t['task_alias'],row['blind_query_alias'],data['policy'],data['query']['events']))
    rows=[{'task':t,'query':q,'endpoint':ep,'witness':w} for t,q,policy,events in sources for ep,w in certify(policy,events).items()]
    out={'code':sha(__file__),'phase':phase,'rows':rows,'status':'Fixed source-only sensitivity. Null means no certificate. The broad reference endpoint must still be considered on all other cases.'}
    save(HERE/'reference'/('source_checks.'+phase+'.json'),out)
    print('Sealed',len(rows),'positions',sha(HERE/'reference'/('source_checks.'+phase+'.json')))
    if phase=='dev':
        known={(r['task'],r['query'],r['endpoint']):r['primary'] for r in load(old/'joined.json')}
        matches=[known[(r['task'],r['query'],r['endpoint'])]==r['witness']['state'] for r in rows if r['witness']]
        print('Old development corroborated',sum(matches),'of',len(matches),'certificates')

if __name__=='__main__':
    if len(sys.argv)!=2 or sys.argv[1] not in ('dev','formal'):raise SystemExit('Choose dev or formal')
    run(sys.argv[1])
