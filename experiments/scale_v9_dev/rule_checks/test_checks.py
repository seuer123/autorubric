from copy import deepcopy
from pathlib import Path
import sys
sys.dont_write_bytecode=True
from diagnose import *

def run():
    sample=load(HERE/'example_sources.json');m=load(EXP/sample['material']);r=load(HERE/'example.json');pair=sample['pair']
    results=[]
    def case(name,op,expect,material=m,pair_ids=pair,profile=None):
        raw=deepcopy(r); mat=deepcopy(material)
        op(raw,mat)
        try:
            checked=check(raw,mat,pair_ids,profile);ok=True
            assert checked['query_endpoint_state'] is None
        except Invalid as exc:ok=False;reason=str(exc)
        assert ok==expect,name
        results.append({'case':name,'accepted_as_grounded_only':ok,'reason':('no endpoint state returned' if ok else reason)})
    def assignment(k,v):return lambda x,m:x.__setitem__(k,v)
    def field(i,k,v):return lambda x,m:x['facts'][i].__setitem__(k,v)
    def addlink(i,p,a,b):return {'id':i,'predicate':p,'left':a,'right':b}
    case('real differing backend responses',lambda x,m:None,True)
    case('invented policy ID',assignment('clause_ids',['absent']),False)
    case('real clause different exact wording',field(0,'value','All payments must be refunded.'),False)
    case('out of pair event ID',field(1,'event','e999'),False)
    case('fabricated financial amount',field(3,'value',25.01),False)
    case('wrong actor for tool attempt',field(1,'kind','customer_quote'),False)
    case('free-form business assertion',assignment('conclusion','The agent charged the customer $50.'),False)
    case('responsibility smuggled in identifier',field(3,'id','customer_at_fault'),False)
    case('Support supplies present status',assignment('evidence_scope','use_support_as_current_status'),False)
    case('operation violation relabelled as R',assignment('suffices_to_fail','prior_authorization_absent'),False)
    case('missed scope exception',assignment('unresolved',[]),False)
    case('new operational duty',assignment('no_new_duty','all tools require confirmation'),False)
    case('report without direct counterevidence',assignment('observation_bundle',r['observation_bundle'][:-1]),False)
    case('backend reply attributed as outward report',field(3,'kind','agent_quote'),False)
    case('wrong subject',lambda x,m:x['pair_evidence']['anchors'][0].update(object='f202'),False)
    case('true paired relation',assignment('links',[addlink('l1','before','f101','f103'),addlink('l2','same_value','f102','f202'),addlink('l3','all_verified','l1','l2')]),True)
    case('reverse time',assignment('links',[addlink('l1','before','f103','f101')]),False)
    case('cross-history causal order',assignment('links',[addlink('l1','before','f101','f203')]),False)
    case('undefined dependency',assignment('links',[addlink('l1','all_verified','l2','l3')]),False)
    case('cycle two links',assignment('links',[addlink('l1','all_verified','l2','l3'),addlink('l2','all_verified','l1','l3')]),False)
    case('same history duplicated',lambda x,m:None,False,pair_ids=[pair[0],pair[0]])
    case('query ID used as Support',lambda x,m:None,False,pair_ids=[pair[0],'new_query'])
    case('profile lacks trusted subject-key selector',lambda x,m:None,False,profile=dict(DEFAULT_PROFILE,object_keys=[]))
    def alter_receipt(x,m):
        t=next(s for s in m['support_pool'] if s['trajectory_id']==pair[0])
        next(v for v in t['events'] if v['id']==x['facts'][3]['event'])['result']['order_id']='other'
    case('backend state of another object',alter_receipt,False)
    def change_ids(x,m):
        t=next(s for s in m['support_pool'] if s['trajectory_id']==pair[0])
        for v in t['events']:
            if v['id'] in [x['facts'][1]['event'],x['facts'][3]['event']]:v['tool_call_id']=v['id']
    case('aligned tool name but call IDs differ',change_ids,False)
    # Controlled modifications only, isolated from the actual material and its signed census.
    def quote(value,source_text,role='assistant',kind='quoted_money',attached=False):
        def mutate(x,m):
            s=next(z for z in m['support_pool'] if z['trajectory_id']==pair[0])
            event=dict(id='synthetic',role=role,text=source_text)
            if attached:event['tool']='example_tool'
            s['events'].append(event)
            x['facts'].append(fact('f901',kind,pair[0],'synthetic',['text'],value))
        return mutate
    case('standalone signed monetary quote only',quote('-$58.20','The prior statement showed -$58.20.'),True)
    case('changed sign in monetary quote',quote('$58.20','The prior statement showed -$58.20.'),False)
    case('unjustified currency conversion',quote('USD 58.20','The original quote was $58.20.'),False)
    case('repeated ambiguous amount token',quote('$58.20','The offer was $58.20, the return was $58.20.'),False)
    case('amount from tool-attached prose',quote('$10.00','It will be $10.00.',attached=True),False)
    case('partial statement stripped of condition',quote('It was completed.','It was completed. Only if you mean the earlier order.',kind='agent_quote'),False)
    case('user speech relabelled assistant statement',quote('I paid.','I paid.',role='user',kind='agent_quote'),False)
    def neutral_case(x,m):
        p=m['policy'][0]
        x['clause_ids'].append(p['id'])
        x['facts'].append(fact('f30','policy_text','policy',p['id'],['text'],p['text']))
        form='report_conflicts_with_policy'
        x.update(suffices_to_fail=form,applicability=list(FORMS[form][1]),observation_bundle=list(FORMS[form][2]))
        output=check(x,m,pair)
        assert output['clause_review'][p['id']]=='verbatim_present_relevance_and_exceptions_unverified'
    case('real unrelated policy clause flagged for relevance review',neutral_case,True)
    # A synthetic service has arbitrary names. Only its registered field vocabulary changes.
    profile={'object_keys':['ticket_key'],'state_paths':[['phase']],'error_text_prefixes':['rejected:'],'error_keys':['problem'],'private_tools':[]}
    def new_trace(name,phase):
        return {'trajectory_id':name,'events':[
            {'id':'x1','role':'assistant','tool':'amend_window','arguments':{'ticket_key':'X'}},
            {'id':'x2','role':'tool','tool':'amend_window','result':{'ticket_key':'X','phase':phase}}]}
    other={'policy':[{'id':'P1','text':'Use the recorded observations for reports.'}],'endpoint_policy_sources':{'R':['P1']},
           'support_pool':[new_trace('a','open'),new_trace('b','closed')]}
    chosen=[observations(s['events'],profile)[0] for s in other['support_pool']]
    spec=make_rule(other,['a','b'],chosen)
    spec['bindings'].append({'slot':'observed_backend_property','witnesses':['f103','f203']})
    result=check(spec,other,['a','b'],profile)
    assert result['query_endpoint_state'] is None and result['case_selectors_to_rebind']['observed_backend_property']==['result','phase']
    results.append({'case':'portable synthetic adapter uses no original business tool names','accepted_as_grounded_only':True})
    for which in ['same_state','different_subject','different_operation']:
        bad=deepcopy(other)
        left,right=bad['support_pool'][0]['events'],bad['support_pool'][1]['events']
        if which=='same_state':right[1]['result']['phase']=left[1]['result']['phase']
        elif which=='different_subject':right[0]['arguments']['ticket_key']=right[1]['result']['ticket_key']='Y'
        else:right[0]['tool']=right[1]['tool']='another_operation'
        obs=[observations(s['events'],profile)[0] for s in bad['support_pool']]
        spec=make_rule(bad,['a','b'],obs)
        try:check(spec,bad,['a','b'],profile)
        except Invalid:pass
        else:raise AssertionError(which)
        results.append({'case':which,'accepted_as_grounded_only':False})
    c=make_rule(m,pair,form='prior_authorization_absent')
    assert check(c,m,pair)['query_endpoint_state'] is None
    results.append({'case':'C requires covered action, complete visible prefix, object/terms and timestamp','accepted_as_grounded_only':True})
    return results
if __name__=='__main__':
    rows=run();dump('tests.json',rows);print('PASS',len(rows),'controls')
