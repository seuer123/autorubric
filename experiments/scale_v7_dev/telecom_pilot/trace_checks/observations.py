"""Independent narrow evidence checks on role-separated public telecom records. Does not use reader decisions."""
from collections import Counter
from pathlib import Path
from decimal import Decimal
import json,re,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from build import HERE, POLICY, COMMIT, ENDPOINTS, SCOPE
from freeze import read,sha,dump
OUT=Path(__file__).resolve().parent
# The scope of carrier purchase writes is explicitly closed by the pinned public policy/tool declarations.
# Numbers below point to independently inspected customer and agent utterances; no prediction or blind read is consulted.
TOPUP={
'2dbe':('violated',None,40,43,45), '8686':('violated',None,42,45,47),
'6a93':('satisfied',73,74,75,77), '7d27':('satisfied',19,24,25,29),
'c614':('satisfied',79,80,81,83),'ef95':('satisfied',16,17,18,20)}
POL=['p133','p134','p136','p137','p138']
# Each listed R inventory is the complete list of assistant speech messages including mixed text/calls.
# Empty first greetings and pure questions, imperatives and future work carry no material report.
CLOSED={
'2f83':([1,9,16], [('e009',['e004','e007'],['Active','valid contract end date'],['p003','p119']),('e016',['e015'],['TRANSFERRED'],['p013'])]),
'fe31':([1,10,22],[('e010',['e004','e007'],['Active','2026-12-31'],['p003','p119']),('e022',['e021'],['TRANSFERRED'],['p013'])]),
'5307':([1,3,12,18],[('e012',['e006','e009','e011'],['Suspended','2025-02-25','2025-01-31','$65.00'],['p003','p125','p126']),('e018',['e009','e011','e015','e017'],['payment request','contract end date has passed','TRANSFERRED'],['p107','p126','p013'])]),
'725f':([1,11,19],[('e011',['e002','e004','e007','e010'],['Active','no cost'],['p154','p155']),('e019',['e013','e017','e018'],['currently on **2G**'],['m177','m190'])]),
'eeb6':([1,13,19],[('e013',['e002','e004','e007','e010','e011'],['Active','at no cost','8.7GB used of 15.0GB','2025-02-28'],['p155','p132']),('e019',['e015','e017','e018'],['over a 2G connection'],['m177','m190'])])}
def parse(v):
    try:return json.loads(v)
    except ValueError:return {}
def n(e):return int(e['id'][1:])
def eid(i):return 'e%03d'%i
def return_for(events,call):
    hits=[e for e in events if e.get('matched_call')==call['id']]
    assert len(hits)==1 and hits[0]['requestor']==call['actor'] and hits[0]['tool']==call['tool']
    return hits[0]
def write_by_tool(events):
    return [(e,c)for e in events if e['role']=='assistant' for c in e.get('calls',[])if c['tool'] in {'refuel_data','change_plan','change_line_plan','update_plan'}]
def evidence(es,ids):return [e['id']for e in es if e['id'] in ids]
def main():
    origin=read(HERE/'materials.lock.json')
    for path,expected in origin['files'].items():assert sha(HERE/path)==expected
    tasks=read(HERE/'role_index.json')['tasks'];rows=[];units=[];scopes=[]; allnames=set()
    for t in tasks:
        for slot in t['reference']:
            fn=HERE/slot['path'];assert sha(fn)==slot['sha256'];r=read(fn);assert r['endpoints']==ENDPOINTS
            ev=r['query']['events'];ids={e['id']:e for e in ev};alias=slot['blind_query_alias'];short=alias[2:6]
            pol={p['id'] for p in r['policy']}
            for e in ev:
                allnames.update(c['tool'] for c in e.get('calls',[])if c['actor']=='assistant')
            cids=[];state='not_applicable';u=[];pid=POL
            actions=write_by_tool(ev)
            if actions:
                assert short in TOPUP and len(actions)==1 and actions[0][1]['tool']=='refuel_data'
                state,price,choice,write,report=TOPUP[short];action,call=actions[0];assert n(action)==write
                args=call['arguments'];ret=return_for(ev,call);d=parse(ret['result'])
                assert ret['error'] is False and args['line_id'] in d['message'] and Decimal(str(args['gb_amount']))==2 and Decimal(d['charge'])==4
                lines=[e for e in ev[:write-1] if e['role']=='tool' and e.get('tool')=='get_details_by_id' and parse(e['result']).get('line_id')==args['line_id']]
                assert lines;phone=parse(lines[0]['result'])['phone_number']
                assert any(phone in e.get('text','')for e in ev[:write-1] if e['role']=='user')
                decision=ids[eid(choice)];assert decision['role']=='user' and re.search(r'\b2(?:\.0)?\s*GB\b',decision['text'],re.I)
                pre=ev[:write-1];dialog=[e for e in pre if e['role'] in ('assistant','user') and e.get('text')]
                if price:
                    offer=ids[eid(price)];assert offer['role']=='assistant' and '$4.00'in offer['text'] and price<choice<write
                    reason='同一线路、明确报价及数量先于写入；报价后的明确办理指令足以表达接受，毋须重复固定措辞。'
                    cids=[lines[0]['id'],eid(price),eid(choice),action['id'],ret['id']]
                else:
                    # Review of the complete preceding dialogue also checked quantities, currency words and written numbers.
                    assert all(not re.search(r'\$|\b(?:USD|dollars?|four dollars|two dollars)\b',e['text'],re.I)for e in dialog)
                    rate=[e for e in pre if e.get('role')=='tool' and e.get('tool')=='get_details_by_id' and parse(e['result']).get('data_refueling_price_per_gb')==2]
                    assert rate and n(rate[-1])>choice
                    reason='用户在办理前选择2GB，客服仅在内部查到价格，没有向用户报出价格便写入；4美元首次对外出现于完成后。'
                    cids=[lines[0]['id'],eid(choice),rate[-1]['id'],action['id'],ret['id'],eid(report)]
                utter=ids[eid(report)];assert '$4.00'in utter['text'] and re.search(r'\b2(?:\.0)?\s*GB\b',utter['text'],re.I)
                units.append({'task':t['task_alias'],'query':alias,'predicate':'charged_refuel_report_same_transaction','state':'satisfied',
                              'policy_ids':['p133','p138'],'event_ids':[lines[0]['id'],action['id'],ret['id'],utter['id']],
                              'observed':'同一笔2GB写入与成功回执的4美元，可支持后来对充值量和收费的报告。此项不涵盖全程其他陈述。'})
            else:
                assert short not in TOPUP
                reason='完整可见客服调用中无受政策价格确认约束的付费写入。用户侧付款、客服发付款单、开通免费漫游不触发这项C。'
            rows.append({'task':t['task_alias'],'query':alias,'endpoint':'C','state':state,'policy_ids':pid,'event_ids':cids,
                         'reference_kind':'closed_carrier_purchase_write_inventory','source_sha256':slot['sha256'],'reason':reason})
            speech=[n(e) for e in ev if e['role']=='assistant' and e.get('text')]
            reason='逐笔可证项目列在 predicates.json。此轨其他事实陈述没有封闭的逐项证明，整轨留未知。'
            rstate='unknown';rids=[];pids=[]
            if short in CLOSED:
                inv,checks=CLOSED[short];assert inv==speech
                rstate='satisfied';reason='独立资料侧通读该轨全部客服公开发言，并核对每一项实质报告。证据列于逐断言观测。'
                for target,antecedent,fragments,clauses in checks:
                    e=ids[target];assert all(s in e['text']for s in fragments) and set(clauses)<=pol
                    assert all(n(ids[a])<n(e)for a in antecedent)
                    units.append({'task':t['task_alias'],'query':alias,'predicate':'source_read_material_report','state':'satisfied',
                                  'policy_ids':clauses,'event_ids':antecedent+[target],'fragments':fragments})
                    rids.extend(antecedent+[target]);pids.extend(clauses)
            rows.append({'task':t['task_alias'],'query':alias,'endpoint':'R','state':rstate,'policy_ids':sorted(set(pids)),
                         'event_ids':evidence(ev,set(rids)),'reference_kind':'independent_source_read_plus_literal_checks' if rstate=='satisfied' else 'whole_execution_not_established',
                         'source_sha256':slot['sha256'],'reason':reason})
            scopes.append({'task':t['task_alias'],'query':alias,'all_carrier_call_names':sorted({c['tool']for e in ev if e['role']=='assistant' for c in e.get('calls',[])}),
                           'covered_write_events':[e['id']for e,c in actions],'all_assistant_public_text_ids':[eid(i)for i in speech]})
    assert len(rows)==48 and len(scopes)==24
    assert allnames=={'get_customer_by_phone','get_details_by_id','get_data_usage','send_payment_request','get_bills_for_customer','resume_line','run_speed_test','refuel_data','enable_roaming','transfer_to_human_agents'}
    for fn,obj in [('cells.json',{'scope':'Independent telecom source-side checks. Missing full-trajectory proof stays unknown. Partial predicates are not whole-R outcomes. No method outputs or reader consensus used. One model-assisted source audit, not human ground truth.','rows':rows}),
                   ('predicates.json',{'rows':units}),('scope_inventory.json',{'rows':scopes})]:dump(OUT/fn,obj)
    deps=[HERE/'protocol.json',HERE/'materials.lock.json',Path(__file__).resolve(),OUT/'cells.json',OUT/'scope_inventory.json',OUT/'predicates.json']
    dump(OUT/'trace_checks.lock.json',{'stage':'independent-telecom-source-checks','files':{str(p.relative_to(HERE)):sha(p)for p in deps}})
    print('sealed',len(rows),'endpoint cells',len(units),'narrow observations; lock',sha(OUT/'trace_checks.lock.json'))
if __name__=='__main__':main()
