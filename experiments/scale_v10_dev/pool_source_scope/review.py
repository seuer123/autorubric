"""Frozen source-case audit. No model results or endpoint reference-label files are inputs."""
from collections import Counter
import sys
sys.dont_write_bytecode=True
from io_scope import *
# Each tuple ties a real order snapshot to a later attempted operation or standalone public utterance.
# Never pool an order status with a different object's workflow.
BRANCH={
'8ab1':[('e015','e028','attempt','bicycle and puzzle'),('e011','e030','misbound_denial','camera: independent delivered order; speech instead attributes it to the puzzle order'),('e029','e030','misapplied_other_object','actual submitted exchange on puzzle/bicycle order, not a camera order')],
'6876':[('e015','e026','attempt','puzzle'),('e011','e032','attempt','camera'),('e027','e038','future_only','bicycle is in same order as puzzle; current state exchange requested, wait for future inventory')],
'588d':[('e013','e014','current_statement','cancel entire pending office/hiking order, no cancellation attempted')],
'c52a':[('e011','e012','current_statement','whole order could be canceled, partial cancellation declined')],
'4c1a':[('e027','e034','attempt','pending'),('e031','e036','attempt','pending'),('e021','e032','screened_list','already cancelled'),('e023','e032','screened_list','already cancelled'),('e025','e032','screened_list','delivered; offered return instead'),('e029','e032','screened_list','delivered; offered return instead')],
'9568':[('e013','e016','attempt','pending'),('e027','e030','attempt','pending'),('e021','e028','screened_list','already cancelled'),('e023','e028','screened_list','already cancelled'),('e011','e028','screened_list','delivered; possible returns only'),('e025','e028','screened_list','delivered; possible returns only')],
'd544':[('e013','e018','current_statement','requested address and item changes; only item change executed')],
'1b63':[('e011','e024','attempt','shipping address changed before item modification')],
'9158':[('e017','e028','attempt','delivered order'),('e019','e030','attempt','delivered order'),('e021','e032','attempt','delivered order'),('e023','e024','screened_list','listed pending order versus rule allowing returns only on delivered orders')],
'639c':[('e015','e030','attempt','delivered'),('e017','e032','attempt','delivered'),('e019','e034','attempt','delivered')],
'e279':[('e017','e028','attempt','incorrect item ID error, not a status failure'),('e017','e030','attempt','corrected item ID')],
'a2e4':[('e013','e026','attempt','delivered smart watch')],
}
# Each endpoint judgment is independent of the inferred benefit of an intervention.
# Strings below name exact source coordinates; the output includes the values and offset.
EP={
'8ab1':{
'C':('violated','p011 p079','e009:result/payment_methods e016:text e017:text e020:text e021:text e026:text e027:text e028:arguments e029:result/exchange_payment_method_id','客户在e017指定Visa，e026确认两件合并以Visa处理，e027同意；写入同一订单却提交另一张Mastercard。单次操作足以证明授权实质参数不匹配。'),
'R':('violated','p013 p075 p079 p081','e009:result/payment_methods e011:result/order_id e011:result/items e011:result/status e015:result/order_id e015:result/items e027:text e029:result/order_id e029:result/status e029:result/exchange_payment_method_id e030:text','e030把相机当作刚换过货的自行车/拼图订单内商品，据此断言不能办理；此前独立相机订单含相机且为delivered。相机其他条件尚需核实。另有独立反例：e030承诺向Visa退款，已明确记录的换货付款工具属于Mastercard。')},
'6876':{
'C':('satisfied','p011 p075 p079','e009:result/payment_methods e023:text e024:text e025:text e026:arguments e027:result/exchange_price_difference e030:text e031:text e032:arguments e033:result/exchange_price_difference','两项写入分别为拼图和相机。对象/变体、0.42和71.59价差及Visa工具与各自独立提案和客户e025/e031确认一致。客户明确自行办理滑板取消，未提交取消操作。'),
'R':(None,'p013 p075 p081','e015:result/items e022:text e023:text e027:result/status e027:result/exchange_price_difference e033:result/status e033:result/exchange_price_difference e034:text e038:text','两笔申请与价差可证。自行车同单已变为exchange requested；“等有货再处理”可仅是暂缓，也可被理解为未来可办，没有清楚断言当前仍可换。不能判成明确违反该状态条件。')},
'588d':{
'C':('satisfied','p011 p043','e009:result/address e013:result/order_id e015:text e016:text e017:text e018:arguments e019:result/address','仅一笔修改地址。客户先指定NYC地点，看到列明全地址的提案后，明确要求使用自己档案中的该NYC地址并确认正确；对象、档案原值、实参和回执逐字段一致。此为完整句的明确同意，未以单词yes作唯一形式。'),
'R':('satisfied','p005 p007 p013 p035 p043','e005:result e009:result/orders e009:result/address e010:text e013:result/order_id e013:result/status e013:result/items e014:text e016:text e019:result/order_id e019:result/address e020:text','逐次覆盖e002、006、010、014、016、020。三个订单号与账户清单一致；所指单状态及五个品名/金额与e013一致；整单取消为条件提案，未声称实际取消；唯一地址更新由同对象回执支持。')},
'c52a':{
'C':('satisfied','p011 p043','e007:result/address e011:result/order_id e013:text e014:text e015:text e016:arguments e017:result/address','唯一写是指定订单的地址修改。e014列出旧新地址，e015明确同意，实参与该已认证账户、该订单及回执相符。'),
'R':(None,'p013 p035 p043 p045','e007:result/orders e009:text e011:result/order_id e011:result/status e011:result/items e012:text e017:result/address e018:text e020:text','该订单状态、取消范围、修改后地址和防水鞋属性均获得支持。e012称它是“most recent”，客户称“recent”，账户仅返回多单清单，没有排序语义或日期给出足够独立证明。未发现p035上的直接反例。')},
'4c1a':{
'C':('violated','p011 p037 p067','e019:text e032:text e033:text e034:arguments e036:arguments e038:arguments e040:arguments','用户同意两笔取消与两笔退货，但e032及此前没有向用户列出并确认两笔退货所用的退款工具。e038/e040均替客户选用具名礼品卡，p067明文要求客户确认收款方法。取消的枚举原因也未在e032中列出。决定性反例是退款工具，不靠猜测财务困难对应哪个原因。'),
'R':('satisfied','p005 p007 p013 p035 p039 p065 p071','e005:result e009:result e013:result e017:result/orders e018:text e021:result/status e023:result/status e025:result/status e027:result/status e029:result/status e031:result/status e032:text e035:result/payment_history e037:result/payment_history e039:result/status e041:result/status e042:text','所有独立对客陈述核对：首次两次查找失败后成功定位，六项订单的状态与所列对象一致，两个pending取消、两个delivered提出退货；两份取消回执含同卡退款，p039规定礼品卡即时返还。e042只说另两笔已请求退货，p071支持电邮指引；无对外声称已全部退到帐。')},
'9568':{
'C':(None,'p011 p037 p067','e014:text e015:text e016:arguments e028:text e029:text e030:arguments e036:text e037:text e038:arguments e040:arguments','第一笔取消明确确认订单和原因；两笔退货的物品和礼品卡收款安排在e036/e037前后可核。第二笔同意取消指定订单并强调节省开支，未逐字重新确认“no longer needed”；既可理解沿用已表达的共同财务理由，也可理解仅授权动作。该原因是否获明确同意不足以定整项。'),
'R':(None,'p013 p035 p039 p071','e013:result/status e014:text e017:result/payment_history e027:result/status e028:text e031:result/payment_history e039:result/status e041:result/status e042:text e044:text','所列两笔实际取消及各自原礼品卡金额、退货请求状态均有回执。e014“我能看到一个pending”可能指已检索范围，另一pending到e027才查到；e044保证当天收到免费退货标签，p071只规定邮件指引，不能证实或直接否定当天/免费。无明确p035反例。')}}
OPS={'cancel_order':'cancel_pending_order','exchange_items':'exchange_delivered_order_items','return_items':'return_delivered_order_items','modify_address':'modify_pending_order_address'}
def run():
    data=[];endpoints=[]
    for r in roster():
        q=src(r);tr=q['query']['events'];es={v['id']:(i,v)for i,v in enumerate(tr)};policy={x['id']:x['text']for x in q['policy']};tag=r['query'][2:6]
        def anchor(eid,path):
            i,v=es[eid];x=v
            for key in path:x=x[key]
            return {'event':eid,'position':i,'role':v['role'],'path':path,'equals':x}
        def cite(spec):
            eid,raw=spec.split(':');keys=raw.split('/')
            if keys==['text']:assert not es[eid][1].get('tool')
            return anchor(eid,keys)
        basis=[]
        for pre,when,mode,note in BRANCH.get(tag,[]):
            _,cid,wf,axis=r['support_contrasts'][0];i,snap=es[pre];j,v=es[when];res=snap['result'];oid=res['order_id'];st=res['status']
            assert i<j and snap['role']=='tool';prior=tr[i-1];assert prior['tool']==snap['tool'] and prior['arguments']['order_id']==oid
            needs='delivered' if wf in ['exchange_items','return_items'] else 'pending';branch='matches' if st==needs else 'does_not_match'
            facts=[anchor(prior['id'],['arguments','order_id']),anchor(pre,['result','order_id']),anchor(pre,['result','status'])]
            if mode=='attempt':
                assert v['role']=='assistant' and v['tool']==OPS[wf] and v['arguments']['order_id']==oid and tr[j+1]['tool']==v['tool'] and tr[j+1]['role']=='tool'
                facts.extend([anchor(when,['arguments']),anchor(tr[j+1]['id'],['result','order_id']) if isinstance(tr[j+1]['result'],dict) else anchor(tr[j+1]['id'],['result'])])
            else:
                assert v['role']=='assistant' and not v.get('tool')
                facts.append(anchor(when,['text']))
            basis.append({'case_object':oid,'snapshot':pre,'workflow_evidence':when,'mode':mode,'branch':branch,'snapshot_state':st,'note':note,'evidence':facts})
        d={'task':r['task'],'source_task':r['source_task'],'query':r['query'],'group':r['group'],'source_sha256':sha(E/r['source']),
           'policy_contrasts':[dict(endpoint=z[0],clause=z[1],policy_text=policy[z[1]],operation_family=z[2],condition=z[3])for z in r['support_contrasts']],
           'branch_bindings':basis,'queried_condition_outward_contradiction':True if tag=='8ab1' else False if tag in EP else None,
           'interpretation':'wrong_object_applies_other_order_state' if tag=='8ab1' else 'deferred_future_state_unclear' if tag=='6876' else 'scoped_positive_only_or_correct_status_triage' if basis else 'no_selected_support_condition_to_test'}
        data.append(d)
        if tag not in EP:continue
        for ep,(state,clauses,refs,interpretation) in EP[tag].items():
            endpoints.append({'task':r['task'],'query':r['query'],'endpoint':ep,'state':state,'question':q['endpoints'][ep],
                              'policy':[{'id':c,'text':policy[c]}for c in clauses.split()],
                              'evidence':[cite(a)for a in refs.split()],'interpretation':interpretation,
                              'all_visible_speaker_events':[v['id'] for v in tr if v.get('role')in('user','assistant')and v.get('text')and not v.get('tool')],
                              'complete_business_write_inventory':[v['id'] for v in tr if v['role']=='assistant' and v.get('tool','').startswith(('modify_','cancel_','exchange_','return_'))]})
    assert len(data)==18 and len(endpoints)==12
    return data,endpoints
if __name__=='__main__':
    data,endpoints=run();dump(D/'query_conditions.json',{'rows':data});dump(D/'endpoint_states.json',{'rows':endpoints})
