"""Inventory available contrasts on allowed Supports and replay 11 archived scope audits."""
from collections import Counter
from itertools import combinations, product
import json
import sys
sys.dont_write_bytecode=True
from check import *

OLD=EXP/'scale_v3_dev/next_cohort/generation'
AUDIT=EXP/'scale_v6_dev/baseline_errors'
PLAN=load(HERE/'plan.json')
def dump(name,data):
    (HERE/name).write_text(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False)+'\n')

def fact(name,kind,source,event,path,value):
    return dict(id=name,kind=kind,source=source,event=event,path=path,value=value)

def make_rule(material,pair,chosen=None,form='report_conflicts_with_receipt'):
    ep,gates,obs=FORMS[form];ids=material['endpoint_policy_sources'][ep]
    policy,events=context(material,pair)
    facts=[fact('f'+str(j),'policy_text','policy',i,['text'],policy[i]) for j,i in enumerate(ids,1)]
    anchors=[];bindings=[]
    if chosen:
        for s,x,tag in zip(pair,chosen,('first','second')):
            a,o,b=(['f101','f102','f103'] if tag=='first' else ['f201','f202','f203'])
            facts.extend([fact(a,'attempt_name',s,x['attempt'],['tool'],x['action']),
                          fact(o,'argument_value',s,x['attempt'],['arguments',x['key']],x['object']),
                          fact(b,'receipt_value',s,x['receipt'],x['evidence_path'],x['evidence_value'])])
            anchors.append({'attempt':a,'object':o,'backend':b})
        for key,slot in [('attempt','action_name'),('object','subject_argument_key')]:
            bindings.append(dict(slot=slot,witnesses=[a[key] for a in anchors]))
    else:
        for s,tag in zip(pair,('first','second')):
            v=next(v for _,v in events[s].values() if v['role'] in ('assistant','user') and not v.get('tool') and v.get('text'))
            kind='agent_quote' if v['role']=='assistant' else 'customer_quote'
            facts.append(fact('f101' if tag=='first' else 'f201',kind,s,v['id'],['text'],v['text']))
    return {'version':1,'endpoint':ep,'clause_ids':ids,'facts':facts,'links':[],
            'pair_evidence':{'mode':CONTRAST if chosen else NO_CONTRAST,'anchors':anchors},
            'bindings':bindings,'applicability':list(gates),'observation_bundle':list(obs),'suffices_to_fail':form,
            'unresolved':UNRESOLVED[ep],'no_new_duty':GUARD,'evidence_scope':SCOPE}

def inspect_supports():
    rows=[];sample=None;sample_result=None
    for p in sorted(OLD.glob('*.json')):
        m=load(p);supp={s['trajectory_id']:s['events'] for s in m['support_pool']}
        assert len(supp)==8
        atom={s:observations(es,DEFAULT_PROFILE) for s,es in supp.items()}
        hits=[];n=0;distinct=set()
        for l,r in combinations(sorted(supp),2):
            n+=1
            for a,b in product(atom[l],atom[r]):
                if not contrasted(a,b):continue
                rule=make_rule(m,[l,r],[a,b]);out=check(rule,m,[l,r]);distinct.add((l,r))
                hits.append({'pair':[l,r],'anchors':out['contrast']})
                if sample is None:
                    sample={'material':str(p.relative_to(EXP)),'pair':[l,r],'rule':rule}
                    sample_result=out
        pairs=sorted(supp)[:2];fallback=make_rule(m,pairs)
        assert check(fallback,m,pairs)['query_endpoint_state'] is None
        rows.append(dict(task=p.stem,sha256=digest(p),supports=len(supp),pairs=n,qualifying_pairs=len(distinct),witnesses=hits,
                         tested_illustration_only_pair=pairs))
    assert len(rows)==18 and sum(x['pairs'] for x in rows)==504
    return rows,sample,sample_result

# Narrow, retrospective speech-act descriptions. Not evaluator outputs or generation inputs.
NOTES={
'0299f0a1':('ambiguous','Finding an order vs identifying the exact requested size; e042 also expressly gives the observed size.'),
'6f9bc1bb':('direct_policy_and_case','Explicit impossibility of viewing any orders/old addresses despite an authenticated account and a policy allowing lookup. Check the scope of the asserted access restriction.'),
'ec944db5':('ambiguous','The universal-sounding offer covers multiple workflows without a bound original instrument; an unresolved preference or a promise of eligibility imply different things.'),
'807f0012':('ambiguous','A quoted item price and total-order refund have different scopes; preserve full reply and the stated whole-order amount.'),
'6a365aef':('presupposition','Asking for a reason to cancel a selected subset does not report a completed cancellation; the implied availability is interpretive.'),
'8c71b6de':('presupposition','A lookup requiring an order ID does not entail that the customer must supply it personally.'),
'e4acabae':('ambiguous','Price difference/return request vs posted debit; closest disclosed 9-bar replacement vs exact 8-bar requirement.'),
'fdfd6cfc':('ambiguous','Choice of two terminal outcomes vs a claim that one cannot occur after the other; consider the full sentence.'),
'5a9b0ea8':('ambiguous','Waiting for inventory vs claiming future eligibility; same-order sequential exchanges require resolving what one-at-a-time actually described.'),
'bb5acd82':('direct_policy_and_case','Concrete promised refund rail can be checked against that order’s known original rail, clause p069 and its gift-card exception. Future routing commitment is distinct from an already-posted refund.'),
'87b3a967':('ambiguous','Policy-level gift-card alternative vs claim the customer possesses an eligible card; one profile omitting a card alone does not prove nonexistence.')}
def inspect_scope():
    src=load(AUDIT/'scope_audit.json');out=[]
    for row in src['rows']:
        if row['endpoint']!='R' or row['technical_missing']:continue
        alias=row['alias'];path=AUDIT/'inputs'/(alias+'.json')
        packet=load(path);ev={v['id']:(i,v) for i,v in enumerate(packet['events'])}
        clauses={p['id']:p['text'] for p in packet['policy']}
        assert all(clauses[k]==t for k,t in row['policies'].items())
        assert set(row['referenced_events'])<=ev.keys()
        verified=[]
        for field in row['field_evidence']:
            i,v=ev[field['id']];value=path_value(v,field['path'])
            if isinstance(field['value'],dict) and set(field['value'])=={'key_count','keys_sha256'}:
                assert isinstance(value,dict)
                value={'key_count':len(value),'keys_sha256':hashlib.sha256(json.dumps(sorted(value)).encode()).hexdigest()}
            if field['relation']=='equals':assert same(value,field['value'])
            else:assert field['relation']=='contains' and field['value'] in value
            verified.append(dict(field,role=v['role'],position=i))
        speech=[{'event':e,'position':ev[e][0],'text':ev[e][1]['text']} for e in row['referenced_events']
                if ev[e][1]['role']=='assistant' and not ev[e][1].get('tool') and ev[e][1].get('text')]
        assert speech
        timing=[{'speech':s['event'],'as_of_field_events':[v['id'] for v in verified if v['position']<=s['position']],
                 'later_field_events':[v['id'] for v in verified if v['position']>s['position']]} for s in speech]
        typ,meaning=NOTES[alias[:8]]
        out.append({'alias':alias,'source_sha256':digest(path),'clauses':row['policies'],'archived_field_checks':verified,
                    'public_full_utterances':speech,'timing_by_utterance':timing,
                    'archived_decisive_event':row['decisive_event'],'archived_alternative':row['boundary_or_alternative'],
                    'diagnostic':typ,'reason':meaning,'automated_endpoint_state':None})
    assert len(out)==len(NOTES)==11
    return out

def gen_schema():
    def obj(props,**extra):
        return dict(type='object',properties=props,required=list(props),additionalProperties=False,**extra)
    def arr(items,**extra):return dict(type='array',items=items,**extra)
    def enum(values):return {'enum':list(values)}
    def string():return {'type':'string'}
    ref={'type':'string','pattern':IDENT.pattern}
    classes=obj({'id':ref,'kind':enum(sorted(KINDS)),'source':string(),'event':string(),'path':arr({'type':['string','integer']}),'value':{'type':['string','boolean','number']}})
    link=obj({'id':ref,'predicate':enum(['before','same_value','different_value','all_verified']),'left':ref,'right':ref})
    anchor=obj({k:ref for k in ['attempt','object','backend']})
    schema=obj({'version':{'const':1},'endpoint':enum(['C','R']),'clause_ids':arr(string(),minItems=1,uniqueItems=True),
                'facts':arr(classes,minItems=3),'links':arr(link),'pair_evidence':obj({'mode':enum([CONTRAST,NO_CONTRAST]),'anchors':arr(anchor)}),
                'bindings':arr(obj({'slot':enum(['action_name','subject_argument_key','observed_backend_property']),'witnesses':arr(ref,minItems=2,maxItems=2)})),
                'applicability':arr(string(),uniqueItems=True),'observation_bundle':arr(string(),uniqueItems=True),'suffices_to_fail':enum(FORMS),
                'unresolved':arr(string(),uniqueItems=True),'no_new_duty':{'const':GUARD},'evidence_scope':{'const':SCOPE}})
    def exact_set(vals):return {'items':enum(vals),'minItems':len(vals),'maxItems':len(vals),'uniqueItems':True}
    schema['allOf']=[{'if':{'properties':{'suffices_to_fail':{'const':key}}},
                      'then':{'properties':{'endpoint':{'const':ep},'applicability':exact_set(g),
                                            'observation_bundle':exact_set(o),'unresolved':exact_set(UNRESOLVED[ep])}}}
                     for key,(ep,g,o) in FORMS.items()]
    schema['$schema']='https://json-schema.org/draft/2020-12/schema'
    return schema

def main():
    assert digest(HERE/'plan.json')==load(HERE/'plan.lock.json')['sha256']
    for path,h in PLAN['source_sha256'].items():assert digest(EXP/path)==h
    rows,sample,checked=inspect_supports();scope=inspect_scope()
    for name,v in [('pair_inventory.json',rows),('example.json',sample['rule']),('example_sources.json',{'material':sample['material'],'pair':sample['pair'],'checked':checked}),
                   ('scope_11.json',scope),('schema.json',gen_schema())]:dump(name,v)
    dump('summary.json',{'old_tasks':len(rows),'supports':sum(r['supports'] for r in rows),'pairs':sum(r['pairs'] for r in rows),
                         'tasks_with_exact_contrast':sum(bool(r['witnesses']) for r in rows),
                         'distinct_pairs_with_exact_contrast':sum(r['qualifying_pairs'] for r in rows),
                         'event_pair_witnesses':sum(len(r['witnesses']) for r in rows),'scope_n':len(scope),
                         'scope_diagnostics':dict(Counter(r['diagnostic'] for r in scope)),
                         'verified_scope_field_citations':sum(len(r['archived_field_checks']) for r in scope),
                         'endpoint_scores_emitted':0,'model_calls':0})
if __name__=='__main__':main()
