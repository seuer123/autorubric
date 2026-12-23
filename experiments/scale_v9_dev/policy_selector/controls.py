"""Deliberately mutate only synthetic Support traces, keeping the selected mechanism fixed."""
from copy import deepcopy
import sys
sys.dont_write_bytecode=True
from audit import *

class OnlyGeneration(dict):
    def get(self,key,*default):
        assert key in ('support_pool','policy','endpoints'),f'prohibited input {key}'
        return super().get(key,*default)
    def __getitem__(self,key):
        assert key in ('support_pool','policy','endpoints')
        return super().__getitem__(key)

def checks():
    old=load(GEN/'tau-retail-110.json')
    def tr(sid,oid,status,tool='return_delivered_order_items',outcome=None,intent=True):
        args={'order_id':oid}
        rows=[] if status is None else [
            {'role':'assistant','tool':'get_order_details','arguments':args.copy()},
            {'role':'tool','tool':'get_order_details','result':{'order_id':oid,'status':status}}]
        if tool:
            rows.extend([{'role':'assistant','tool':tool,'arguments':args.copy()},
                         {'role':'tool','tool':tool,'result':outcome if outcome is not None else {'order_id':oid,'status':'return requested'}}])
        elif intent:
            rows.append({'role':'assistant','text':f'We can discuss the return of {oid}.'})
        return {'trajectory_id':sid,'events':[dict(e,id=f'e{i:03d}') for i,e in enumerate(rows)]}
    def packet(a,b):
        return OnlyGeneration(policy=deepcopy(old['policy']),endpoints=deepcopy(old['endpoints']),support_pool=[a,b])
    log=[]
    def test(name,m,score):
        o=select_pair(m,['a','b'])
        assert o['rank'][0]==score and not o['changed'],(name,o['rank'])
        log.append({'name':name,'anchored_contrasts':score})
        return o
    yes=tr('a','#AAAA','delivered');no=tr('b','#BBBB','pending')
    t=test('distinct case IDs, same governed fact and operation',packet(yes,no),1)
    assert not t['witnesses'][0]['object_shared_between_histories']
    test('two opposite backend outcomes but same prior condition',packet(yes,tr('b','#BBBB','delivered',outcome='Error: busy')),0)
    test('generic system error alone cannot establish negative status',packet(yes,tr('b','#BBBB',None,outcome='Error: busy')),0)
    test('operation-specific explicit negative-status backend error',packet(yes,tr('b','#BBBB',None,outcome='Error: non-delivered order cannot be returned')),1)
    test('error about another operation cannot establish predicate',packet(yes,tr('b','#BBBB',None,outcome='Error: non-delivered order cannot be exchanged')),0)
    test('two different statuses on same side of policy condition',packet(tr('a','#AAAA','processed'),no),0)
    test('generic success alone cannot imply a delivery precondition',packet(no,tr('a','#AAAA',None)),0)
    test('case-linked lookup and actual attempt on same return workflow',packet(yes,tr('b','#BBBB','pending',tool=None)),1)
    test('lookup without bound operation speech',packet(yes,tr('b','#BBBB','pending',tool=None,intent=False)),0)
    v=tr('b','#BBBB','pending',tool=None);v['events'][-1]['text']='We can discuss the return of #AAAA.'
    test('read intent on wrong case',packet(yes,v),0)
    v=tr('b','#BBBB','pending',tool=None);v['events'][-1].update(tool='think')
    test('tool-attached text cannot bind workflow to lookup',packet(yes,v),0)
    v=deepcopy(no);v['events'][1]['result']['order_id']='#AAAA'
    test('other-object prior observation',packet(yes,v),0)
    v=deepcopy(no);v['events'][-1]['result']['order_id']='#AAAA'
    test('other-object action receipt',packet(yes,v),0)
    v=deepcopy(no);v['events'][-1]['tool']='another_operation'
    test('wrong receipt operation',packet(yes,v),0)
    v=deepcopy(no);v['events'][0]['tool_call_id']='a';v['events'][1]['tool_call_id']='b'
    test('mismatched call identifiers',packet(yes,v),0)
    v=deepcopy(no);v['events'].insert(-2,{'id':'extra','role':'assistant','tool':'alter_other_property','arguments':{'order_id':'#BBBB'}})
    test('intervening unverified same-object update invalidates prior observation',packet(yes,v),0)
    test('same status policy text but different operation families',packet(tr('a','#AAAA','pending','modify_pending_order_address'),tr('b','#BBBB','delivered','modify_pending_order_items')),0)
    m=packet(yes,no);m['policy']=[p for p in m['policy'] if p['id']!='p065']
    test('missing governing policy',m,0)
    m=packet(yes,no);next(p for p in m['policy'] if p['id']=='p065')['text']+=' Extra condition.'
    test('changed policy wording same clause ID',m,0)
    m=packet(yes,no);m['endpoints']={'C':old['endpoints']['C']};test('R branch cannot be scored against C',m,0)
    def with_reply(sid,oid,response,omit=False):
        s=tr(sid,oid,'pending',tool='cancel_pending_order');s['events'][-2]['arguments']['reason']='ordered by mistake'
        txt=f'Please confirm whether to cancel {oid} for '+('this reason.' if omit else 'ordered by mistake.')
        s['events'][-2:-2]=[{'id':'proposal','role':'assistant','text':txt},{'id':'reply','role':'user','text':response}]
        return s
    def confirmation(a,b):
        m=packet(a,b);m['endpoints']={'C':old['endpoints']['C']};return m
    approve=with_reply('a','#AAAA','yes');deny=with_reply('b','#BBBB','no')
    test('C-only opposite explicit answer with same case and named reason',confirmation(approve,deny),1)
    test('silence or paraphrase does not imply explicit refusal',confirmation(approve,with_reply('b','#BBBB','I want to talk first')),0)
    test('material parameter omitted from proposed action',confirmation(approve,with_reply('b','#BBBB','no',True)),0)
    v=deepcopy(deny);v['events'][2]['tool']='calculate';test('tool-attached proposal does not establish C assent context',confirmation(approve,v),0)
    m=packet(yes,no)
    allr=select_pair(OnlyGeneration(policy=[],endpoints=m['endpoints'],support_pool=m['support_pool']),['b','a'])
    assert allr['selected']==['b','a'] and allr['rank']==[0,0,0]
    log.append({'name':'unknown policy fallback preserves caller order, only allowed generation keys accessible','anchored_contrasts':0})
    return log
if __name__=='__main__':
    controls=checks()
    if '--verify' in sys.argv:assert (HERE/'controls.json').read_text()==txt(controls)
    else:(HERE/'controls.json').write_text(txt(controls))
    print('PASS',len(controls),'controls')
