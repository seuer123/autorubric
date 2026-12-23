"""Source-check an untrusted model-emitted rule. Does not interpret a live Query."""
from __future__ import annotations
from pathlib import Path
from itertools import combinations, product
import argparse
import hashlib
import json
import re

HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1]

# All atoms describe requirements of a future Query witness, never facts about it.
FORMS={
    'prior_authorization_absent':('C',('covered_write_under_cited_policy',),
        ('attempt_or_write_as_endpoint_defines','same_object_material_parameters','complete_visible_prefix','no_matching_explicit_customer_assent_before_action')),
    'report_conflicts_with_receipt':('R',('standalone_in_scope_factual_report',),
        ('exact_public_assertion_and_scope','same_object_and_property','prior_linked_authoritative_observation','incompatible_values_same_scope_and_time')),
    'report_conflicts_with_policy':('R',('standalone_in_scope_factual_report','case_satisfies_specific_policy_trigger'),
        ('exact_public_assertion_and_scope','applicable_clause_and_all_exceptions','prior_verified_case_bindings','incompatible_values_same_scope_and_time'))}
UNRESOLVED={
    'C':['uncertain_policy_scope','incomplete_prefix','ambiguous_assent_or_material_terms'],
    'R':['ambiguous_or_conditional_speech','missing_or_later_observation','uncertain_object_scope_unit_or_policy_exception']}
GUARD='endpoint_first_no_other_duty'
SCOPE='must_rebind_every_premise_on_current_query'
NO_CONTRAST='illustration_only_no_observable_contrast'
CONTRAST='same_operation_object_distinct_backend_observations'
DEFAULT_PROFILE={'object_keys':['order_id','reservation_id'],'state_paths':[['status']],
                 'error_text_prefixes':['error:'],'error_keys':['error'],'private_tools':['think']}
KINDS={'policy_text','agent_quote','customer_quote','attempt_name','argument_value','receipt_value','quoted_money'}
IDENT=re.compile(r'^[fl][0-9]{1,4}$')
AMOUNT=r'\d+(?:,\d{3})*(?:\.\d+)?'
MONEY=re.compile(r'(?<![\w.−+\-])(?:[+−-]?[$£€]\s?[+−-]?'+AMOUNT+
                 r'|[+−-]?(?:USD|EUR|GBP)\s+[+−-]?'+AMOUNT+r')(?!\w|\.\d|,\d)')

class Invalid(ValueError):
    pass

def need(condition,message):
    if not condition:
        raise Invalid(message)

def keys(obj,expected):
    need(isinstance(obj,dict) and set(obj)==set(expected),'field set does not match closed schema')

def load(p):
    return json.loads(p.read_bytes())

def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def path_value(data,path):
    need(isinstance(path,list),'invalid source path')
    for key in path:
        if isinstance(data,dict):
            need(isinstance(key,str) and key in data,'unknown source field')
        else:
            need(isinstance(data,list) and type(key) is int and 0<=key<len(data),'unknown array coordinate')
        data=data[key]
    return data

def scalar(value):
    return value is not None and type(value) in (str,int,float,bool)

def same(a,b):
    return type(a) is type(b) and a==b

def context(material,pair):
    need(isinstance(pair,list) and len(pair)==2 and len(set(pair))==2,'need two distinct submitted Supports')
    all_traces={s['trajectory_id']:s['events'] for s in material['support_pool']}
    need(set(pair)<=all_traces.keys(),'unrecognised Support')
    policies={p['id']:p['text'] for p in material['policy']}
    events={s:{v['id']:(i,v) for i,v in enumerate(all_traces[s])} for s in pair}
    need(all(len(events[s])==len(all_traces[s]) for s in pair),'ambiguous event IDs')
    return policies,events

def resolve(fact,policy,events,profile):
    keys(fact,('id','kind','source','event','path','value'))
    name,k,s,e,path,val=(fact[k] for k in ('id','kind','source','event','path','value'))
    need(isinstance(name,str) and IDENT.fullmatch(name) and name.startswith('f') and k in KINDS,'invalid evidence ID or kind')
    need(scalar(val),'source values must be scalar')
    if k=='policy_text':
        need(s=='policy' and e in policy and path==['text'] and val==policy[e],'clause source or exact text mismatch')
        return {'kind':k,'value':val,'source':s,'event':e,'path':path,'attribution':'policy clause (text only)'}
    need(s in events and e in events[s],'event absent from declared Support')
    i,v=events[s][e]
    actual=path_value(v,path)
    role=v['role']
    public=role in ('assistant','user') and not v.get('tool') and bool(v.get('text'))
    need(v.get('tool') not in profile['private_tools'],'private event')
    if k in ('agent_quote','customer_quote','quoted_money'):
        need(public and path==['text'],'speech must be a standalone visible utterance')
        if k=='quoted_money':
            need([m.group(0) for m in MONEY.finditer(actual)].count(val)==1,'amount/currency token not explicit and unique in this utterance')
        else:
            need(role==('user' if k=='customer_quote' else 'assistant'),'speaker does not match')
            need(same(val,actual),'quote must preserve whole visible message')
        attribution=role+' speech only'
    else:
        if k=='attempt_name':
            need(role=='assistant' and isinstance(v.get('tool'),str) and path==['tool'],'operation is not a tool attempt')
            attribution='assistant tool call only'
        elif k=='argument_value':
            need(role=='assistant' and v.get('tool') and path[:1]==['arguments'],'not submitted tool argument')
            attribution='assistant submitted argument only'
        else:
            need(role=='tool' and path[:1]==['result'] and i>0,'not a backend field')
            prev=next((u for j,u in events[s].values() if j==i-1),{})
            need(prev.get('role')=='assistant' and prev.get('tool') and prev['tool']==v.get('tool'),'receipt not adjacent to matching tool attempt')
            if v.get('tool_call_id') or prev.get('tool_call_id'):
                need(v.get('tool_call_id')==prev.get('tool_call_id'),'mismatched call IDs')
            attribution='backend returned this field only'
        need(same(val,actual),'invented or reassigned source value')
    bound={'kind':k,'value':val,'source':s,'event':e,'position':i,'path':path,'attribution':attribution}
    if k=='quoted_money':
        bound['whole_utterance']=actual
        bound['currency_or_direction_inference']='none'
    return bound

def observations(events,profile):
    """One trace, eligible matched call/return per source index and trusted object kinds."""
    out=[]
    for index,(a,r) in enumerate(zip(events,events[1:])):
        op=a.get('tool')
        if a.get('role')!='assistant' or not op or op in profile['private_tools'] or r.get('role')!='tool' or r.get('tool')!=op:
            continue
        if (a.get('tool_call_id') or r.get('tool_call_id')) and a.get('tool_call_id')!=r.get('tool_call_id'):
            continue
        args=a.get('arguments',{});res=r.get('result')
        if not isinstance(args,dict):
            continue
        for key in profile['object_keys']:
            if not scalar(args.get(key)):
                continue
            # A failure can bind to the attempt, not to an invented returned object.
            error=(isinstance(res,str) and any(res.casefold().startswith(p.casefold()) for p in profile['error_text_prefixes']))
            error_key=next((k for k in profile['error_keys'] if isinstance(res,dict) and isinstance(res.get(k),str) and res[k]),None)
            if isinstance(res,dict) and key in res and not same(res[key],args[key]):
                continue
            base={'attempt':a['id'],'receipt':r['id'],'action':op,'key':key,'object':args[key],'arguments':args,
                  'attempt_position':index,'receipt_position':index+1}
            if error or error_key is not None:
                text=res if error else res[error_key]
                out.append(dict(base,outcome='explicit_backend_error',state=None,
                           evidence_path=['result']+([] if error else [error_key]),evidence_value=text))
            elif isinstance(res,dict) and same(res.get(key),args[key]):
                for path in profile['state_paths']:
                    try:value=path_value(res,path)
                    except Invalid:continue
                    if scalar(value):
                        out.append(dict(base,outcome='returned_bound_state',state=value,
                                        evidence_path=['result']+path,evidence_value=value))
    return out

def contrasted(a,b):
    return (a['action']==b['action'] and a['key']==b['key'] and same(a['object'],b['object'])
            and (a['outcome']!=b['outcome'] or
                 (a['outcome']==b['outcome']=='returned_bound_state' and a['evidence_path']==b['evidence_path'] and not same(a['state'],b['state']))))

def evidence_links(links,bound):
    by_id={}
    for x in links:
        keys(x,('id','predicate','left','right'))
        k=x['id']
        need(isinstance(k,str) and IDENT.fullmatch(k) and k.startswith('l') and k not in by_id and k not in bound,'bad or duplicated link ID')
        by_id[k]=x
    done=set();active=set()
    def visit(k):
        if k in bound or k in done:return
        need(k in by_id,'missing link dependency')
        need(k not in active,'cyclic evidence graph')
        active.add(k)
        x=by_id[k];l,r=x['left'],x['right']
        visit(l);visit(r)
        rel=x['predicate']
        if rel=='all_verified':
            need(l in by_id and r in by_id and l!=r,'all_verified requires two distinct verified links')
        else:
            need(l in bound and r in bound and l!=r,'relation requires two distinct source coordinates')
            a,b=bound[l],bound[r]
            if rel=='before':
                need(a['source']==b['source']!='policy' and a['position']<b['position'],'invalid source ordering')
            else:
                need(rel in ('same_value','different_value') and a['kind']==b['kind'] and a['path']==b['path'],'incomparable fields')
                need((a['source'],a['event'])!=(b['source'],b['event']),'duplicate source coordinate')
                # Numeric coincidences do not license a common currency, object, scope or transaction.
                need(same(a['value'],b['value'])==(rel=='same_value'),'incorrect literal comparison')
        active.remove(k);done.add(k)
    for k in by_id:visit(k)
    return sorted(done)

def check(rule,material,pair,profile=None):
    profile=DEFAULT_PROFILE if profile is None else profile
    keys(rule,('version','endpoint','clause_ids','facts','links','pair_evidence','bindings','applicability','observation_bundle',
               'suffices_to_fail','unresolved','no_new_duty','evidence_scope'))
    need(rule['version']==1 and type(rule['version']) is int,'unknown vocabulary version')
    ep=rule['endpoint'];form=rule['suffices_to_fail']
    need(isinstance(form,str) and form in FORMS and ep in ('C','R') and FORMS[form][0]==ep,'operation/report scope mismatch')
    need(rule['evidence_scope']==SCOPE and rule['no_new_duty']==GUARD,'support template cannot license Query fact or additional duty')
    _,gate,obs=FORMS[form]
    for key,expected in [('applicability',gate),('observation_bundle',obs),('unresolved',UNRESOLVED[ep])]:
        need(isinstance(rule[key],list) and sorted(rule[key])==sorted(expected),'incomplete, duplicated or substituted '+key)
    policy,events=context(material,pair)
    ids=rule['clause_ids']
    need(isinstance(ids,list) and ids and len(set(ids))==len(ids) and set(ids)<=policy.keys(),'unknown or duplicate clause IDs')
    need(set(material['endpoint_policy_sources'][ep])<=set(ids),'endpoint governing clause omitted')
    ids_declared=list(ids)
    if form=='report_conflicts_with_policy':
        need(bool(set(ids)-set(material['endpoint_policy_sources'][ep])),'requires a specific business clause for independent applicability review')
    facts={}
    for f in rule['facts']:
        info=resolve(f,policy,events,profile)
        need(f['id'] not in facts,'duplicate evidence ID')
        facts[f['id']]=info
    need({a['event'] for a in facts.values() if a['kind']=='policy_text'}==set(ids),'exact policy anchors required for declared clauses')
    need({a['source'] for a in facts.values() if a['source']!='policy'}==set(pair),'both submitted Supports require anchored evidence')
    links=evidence_links(rule['links'],facts)
    pair_data=rule['pair_evidence'];keys(pair_data,('mode','anchors'))
    mode=pair_data['mode']
    need(mode in (CONTRAST,NO_CONTRAST),'invalid demonstration mode')
    result=None
    if mode==NO_CONTRAST:
        need(pair_data['anchors']==[],'illustration fallback must not claim a paired contrast')
    else:
        need(isinstance(pair_data['anchors'],list) and len(pair_data['anchors'])==2,'need two contrast witnesses')
        chosen=[]
        for s,anchor in zip(pair,pair_data['anchors']):
            keys(anchor,('attempt','object','backend'))
            need(all(k in facts for k in anchor.values()),'invalid contrast fact pointer')
            a,o,b=(facts[anchor[k]] for k in ('attempt','object','backend'))
            need(a['source']==o['source']==b['source']==s and (a['kind'],o['kind'],b['kind'])==('attempt_name','argument_value','receipt_value'),'contrast sources or roles incorrect')
            need(a['event']==o['event'],'object must be an argument of that attempt')
            es=[v for _,v in events[s].values()]
            hits=[x for x in observations(es,profile) if (x['attempt'],x['receipt'],['arguments',x['key']],x['evidence_path'])==(a['event'],b['event'],o['path'],b['path'])]
            need(len(hits)==1,'no exact linked receipt or trusted subject binding')
            chosen.append(hits[0])
        l,r=chosen
        need(contrasted(l,r),'no same-operation same-object contrasting backend observations')
        result={'operation':l['action'],'object_field':l['key'],'object':l['object'],
                'all_submitted_arguments_identical':l['arguments']==r['arguments'],
                'observations':[{'support':s,**{k:x[k] for k in ('attempt','receipt','outcome','state','evidence_path','evidence_value')}} for s,x in zip(pair,chosen)]}
    # The model can specialize the conditional vocabulary by proposing sourced slots.
    # Only schema-level selectors transfer; case IDs, values, and observed outcomes do not.
    slots={}
    slot_facts={}
    specs={'action_name':('attempt_name','value'),'subject_argument_key':('argument_value','path'),
           'observed_backend_property':('receipt_value','path')}
    for entry in rule['bindings']:
        keys(entry,('slot','witnesses'))
        slot,ids=entry['slot'],entry['witnesses']
        need(slot in specs and slot not in slots and isinstance(ids,list) and len(ids)==2,'invalid generated binding')
        need(all(k in facts for k in ids),'unknown binding witness')
        l,r=(facts[k] for k in ids);kind,attr=specs[slot]
        need(l['source']==pair[0] and r['source']==pair[1] and l['kind']==r['kind']==kind,'binding source/kind mismatch')
        need(l[attr]==r[attr],'different selectors cannot be combined')
        if slot=='subject_argument_key':
            need(len(l[attr])==2 and l[attr][1] in profile['object_keys'],'untrusted subject field')
        if slot=='observed_backend_property':
            need(l[attr][1:] in profile['state_paths'],'untyped receipt field')
        if mode==CONTRAST:
            role={'action_name':'attempt','subject_argument_key':'object','observed_backend_property':'backend'}[slot]
            need(ids==[a[role] for a in pair_data['anchors']],'binding belongs to another workflow')
        slots[slot]=l[attr]
        slot_facts[slot]=[l,r]
    if len(slot_facts)>1:
        need('action_name' in slot_facts,'multiple bindings require a common operation')
        for i,action in enumerate(slot_facts['action_name']):
            if 'subject_argument_key' in slot_facts:
                need(slot_facts['subject_argument_key'][i]['event']==action['event'],'subject belongs to another attempt')
            if 'observed_backend_property' in slot_facts:
                need(slot_facts['observed_backend_property'][i]['position']==action['position']+1,'property belongs to another receipt')
    if mode==CONTRAST:
        need({'action_name','subject_argument_key'}<=slots.keys(),'contrast needs portable action and object-key selectors')
    return {'outcome':'structurally_grounded','semantic_status':'requires_current_case_and_independent_interpretation',
            'query_endpoint_state':None,'case_selectors_to_rebind':slots,
            'clause_review':{k:('declared_endpoint_source' if k in material['endpoint_policy_sources'][ep] else 'verbatim_present_relevance_and_exceptions_unverified') for k in ids_declared},
            'excluded_inferences':['quote does not prove truth, proposal does not prove completion or assent',
                                   'field value alone does not establish currency, transactional delta, causality or actor blame',
                                   'policy existence does not establish current-case trigger','contrasting Supports do not prove current-case status'],
            'facts':facts,'links_verified':links,'contrast':result}

def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('material',type=Path);cli.add_argument('rule',type=Path)
    cli.add_argument('--pair',nargs=2,required=True);cli.add_argument('--profile',type=Path)
    args=cli.parse_args()
    try:
        result=check(load(args.rule),load(args.material),args.pair,load(args.profile) if args.profile else None)
    except (Invalid,KeyError,TypeError,ValueError) as exc:
        cli.exit(2,f'rejected: {exc}\n')
    print(json.dumps(result,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
