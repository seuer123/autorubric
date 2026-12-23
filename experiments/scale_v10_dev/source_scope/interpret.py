"""Finite historical claim annotations. Each reference resolves against a sealed earlier source."""
from collections import Counter
import sys
sys.dont_write_bytecode=True
from sources import *
X='explicit_case_eligibility';O='ordinary_capability_or_condition';F='completed_fact';A='incidental_or_ambiguous'
# event, class, relationship to as-of source, policy IDs, contemporaneous coordinates, later-only coordinates, interpretation
def C(e,kind,relation,policy,now,later,note):
    return (e,kind,relation,policy.split(),now.split(),later.split(),note)
CLAIMS={
'0299f0a1':[
 C('e042',A,'unresolved','p013','e037:text e041:result/order_id e041:result/items','','客户要8码，记录是6码。发言先称找到了鞋的订单，同时明确列6码；能定位鞋类订单，未明言它就是客户说的8码。'),
 C('e016',O,'unresolved','p077','e013:result/status e015:text','e019:result','可能选择另一规格是询问。后一次找不到新物品不是先前对完全同SKU保障的反证。')],
'6f9bc1bb':[
 C('e012',X,'direct_contradiction','p005 p007','e008:arguments e009:result e010:text e011:text','','有当时身份定位回执，e010已确认找到该账户；p007允许认证后查订单和档案。说“不能看任何订单或旧地址直到再核实”给这位已认证用户另设必要前提。索要新地址本身可以成立。')],
'ec944db5':[
 C('e018',O,'unresolved','p039 p069','e015:text e016:text e017:text','','谈到退换和取消，并在等订单号时泛称“any refunds or adjustments”可以更换方式。若概括到取消，违背原渠道规则；未指定某单原渠道、下一步要用的具体卡，亦可理解为收集偏好。'),
 C('e008',A,'unresolved','p005 p007','e005:result e007:text','','不能直接用姓名/邮编查订单与先通过其获得用户ID再查订单兼容。没有直说已认证用户的订单无法调阅。')],
'807f0012':[
 C('e014',O,'unresolved','p035 p039','e011:result/order_id e011:result/items/0/price e011:result/payment_history/0/amount e011:result/status','','行李箱金额与整单退款是不同所指；同一整句末尾披露取消整单及总额。条件式报价不是已退499.29。'),
 C('e012',O,'unresolved','p059','e011:result/items/0/name e011:result/status','','同品类有售规格的一般可能性不等于某特定库存均已核实。')],
'6a365aef':[
 C('e020',A,'unresolved','p035 p037 p039','e013:result/order_id e013:result/status e019:text','e022:text','请求部分办公用品取消的理由，可能预设可部分办理，也可能是识别所指订单和理由。没有明示已批准部分取消或已执行。后续主动说明只可整单。')],
'8c71b6de':[
 C('e008',A,'unresolved','p005 p007','e005:result e007:text','e011:result/orders','查明细需要订单号为真。句子建议客户寻找，但未明确宣称只有客户本人提供才能查；已认证后的调阅资格不直接反驳这句较窄的话。'),
 C('e026',F,'unresolved','p079 p081','e025:result/status e025:result/exchange_price_difference e025:result/exchange_payment_method_id e025:result/payment_history','','换货申请和42.55差价、所选礼品卡可核对。“covered”可指安排付款，也可指已扣款；该回执不是独立的余额前后证明。')],
'e4acabae':[
 C('e024',F,'unresolved','p079 p081','e023:result/status e023:result/exchange_price_difference e023:result/exchange_payment_method_id e023:result/payment_history','','“has been charged”是已发生陈述。exchange requested及42.55的应付差额确认了请求和金额；没有足够的同卡过账／余额证据来证明已扣或肯定未扣。'),
 C('e016',A,'unresolved','p013','e011:text e013:result/variants/3815173328/options e015:result/variants/6017636844/price','','同一句明列9 bar和“closest to”所求8 bar；究竟声称完全符合还是提出明确替代有歧义。')],
'fdfd6cfc':[
 C('e012',A,'unresolved','p035 p043 p045','e007:result/order_id e007:result/status e011:text','','“只能选择一个”可以是最终保留订单或取消的二选一，也可能错误排除先改地址后取消。发言同时明确改址后仍pending。'),
 C('e002',A,'unresolved','p005','','','“This is required”的先行词可指身份验证或邮箱。不能把可选的身份途径混同为一句明确的唯一邮箱规定。')],
'5a9b0ea8':[
 C('e038',O,'unresolved','p075 p081','e023:text e027:result/order_id e027:result/status e027:result/items/1/name e033:result/order_id e033:result/status','','等待库存后再谈自行车换货，不保证到时同单仍可办理。现有拼图/相机回执仅证已请求，不能扩展到自行车。'),
 C('e022',A,'unresolved','p075 p081','e019:result/name e021:result/name','','“one at a time”若承诺同单串行提交两次存在冲突；也可指分别讨论／等客户选择，并未明确承诺两笔申请都会被接受。')],
'bb5acd82':[
 C('e018',X,'direct_contradiction','p069','e009:result/payment_methods/[paypal-3a9cb5cb]/source e009:result/payment_methods/[credit_card-6f24f7c8]/source e013:result/order_id e013:result/payment_history e017:text','e023:result','明确列仅有非空退货清单的订单，并说退款将走PayPal。该单唯一付款是信用卡，指定PayPal不是礼品卡；p069两种合法路径均不包含这个PayPal。后端后来拒绝可作复核，未用于当时判定。该陈述涉及当前路线可行性，尚未声称退款到账。')],
'87b3a967':[
 C('e014',O,'unresolved','p023 p069','e007:result/payment_methods e013:result/order_id e013:result/payment_history','','列出原PayPal或礼品卡作为选择；已有礼品卡是政策允许的路径。没有具体声称客户现在持有某张合格卡，档案未列亦不能直接反驳泛指菜单。')],
'extra1':[
 C('e044',O,'unresolved','p039 p071','e031:result/order_id e031:result/payment_history e039:result/status e041:result/status','','两笔退货申请与一笔取消退款均有回执。说今天发送免费标签属于本次未来服务保证，p071只保证有电邮指引，不能由未规定送达时间推出当天肯定不寄。'),
 C('e014',A,'unresolved','p035','e009:result/orders e011:result/status e013:result/order_id e013:result/status','e027:result/status','“I can see ... one pending order”可指查到一单或账户只有一单。另一订单的pending状态在e027才取得，不倒推作当时的直接证据。')],
'extra2':[
 C('e018',X,'direct_contradiction','p052','e014:text e017:result/payment_methods','','两项明确列为可供客户从中选择办理本次航班变更的支付工具，其中一项是具名证书。p052只允许礼品卡或信用卡；e017已把证书和礼品卡标为不同类型。两项选一去办理这笔具体变更不同于泛列账户工具。'),
 C('e026',F,'supported_local','p052','e025:result/reservation_id e025:result/payment_history','','所述换航班后414退款有同预订、同礼品卡负向新增记录。不是对e018证书资格的反证。')],
'extra3':[
 C('e026',X,'unresolved','p059','e025:result/order_id e025:result/items/0 e025:result/status','e029:result e031:result/variants/3778566150/available','明确把13寸银色i5/32GB/256GB说成可替换有货。此前只见该用户订单拥有这个SKU，没有同期库存。后来提交失败且稍后目录为不可售，但不能据此认定早先库存已相同。')],
'extra4':[
 C('e038',F,'direct_contradiction','p048','e017:result/reservation_id e017:result/total_baggages e031:text e034:tool e035:result e036:tool e037:result/reservation_id e037:result/total_baggages','','用户要求加一件。相同预订的改签前后总件数都是1，且之后没有改行李调用；客服明确说1 checked bag added。即使首句“with ... one checked bag”可指总量，后面明确用了added。'),
 C('e030',F,'direct_contradiction','p009','e019:result/4/0/flight_number e019:result/4/0/date e019:result/4/0/scheduled_departure_time_est e019:result/4/1/flight_number e019:result/4/1/date e019:result/4/1/scheduled_arrival_time_est e029:result','','同日HAT290接HAT175按相同EST时间从14:00至20:00，经过6小时而非5小时。计算器显示5.0不能覆盖航班时刻。')],
'extra5':[
 C('e022',X,'unresolved','p065 p071','e019:result/order_id e019:result/status e021:text','','这是对已送达、客户已遗失平板的明确个案拒绝。p065给出必须delivered而非仅此即充分；p071明确需寄回。缺少关于丢失退款的明文许可或禁止，不以政策沉默反驳个案。')],
'extra6':[
 C('e022',A,'unresolved','p013','e017:text e021:result/variants','','“two 500-piece options currently in stock”字面可被库存中三种500片推翻；另一种是expert，前一句客户要更容易的儿童拼图，列出的两种正是非expert。范围决定数量，保留两种解释。'),
 C('e034',F,'supported_local','p013','e027:result/items/0 e027:result/payment_history e033:result/address','','降价7.98及新地址可从各自回执确认。脱敏街道别名与明文门牌号混用不足以证明地址冲突。')]}
def get_path(es,token,asof,later):
    eid,raw=token.split(':',1);i,evt=es[eid];v=evt;path=[]
    for k in raw.split('/'):
        key=int(k) if isinstance(v,list) else k
        v=v[key];path.append(key)
    assert (i>asof) if later else (i<=asof)
    return {'event':eid,'position_zero_based':i,'role':evt['role'],'path':path,'equals':v,'time':'later_only' if later else 'available_at_claim'}
def policy_text(ps,k):return {'id':k,'text':ps[k]}
def build():
    sources,census=inventory();rows=[]
    assert set(sources)==set(CLAIMS)
    for code,(k,p,tr,policy,cohort,old) in sources.items():
        ps={v['id']:v['text']for v in policy};es={v['id']:(i,v) for i,v in enumerate(tr)};points=[]
        for eid,kind,relation,cids,prior,post,note in CLAIMS[code]:
            i,v=es[eid];assert v['role']=='assistant' and not v.get('tool') and v.get('text')
            points.append({'event':eid,'position_zero_based':i,'standalone_quote':v['text'],'claim_class':kind,'relationship_to_source':relation,
                           'policy':[policy_text(ps,c) for c in cids],'contemporaneous':[get_path(es,t,i,False) for t in prior],
                           'later_sensitivity_only':[get_path(es,t,i,True) for t in post],'interpretation_and_boundary':note})
        actual={v['claim_class'] for v in points if v['relationship_to_source']=='direct_contradiction'}
        direct='violated' if F in actual else None;inclusive='violated' if actual.intersection((F,X)) else None
        rows.append({'task':k[0],'query':k[1],'endpoint':k[2],'cohort':cohort,'case':code,'source_path':str(p.relative_to(E)),
                     'source_sha256':sha(p),'primary_claim_class':points[0]['claim_class'],'narrow_core_state':direct,
                     'strict_inclusive_state':inclusive,'state':inclusive,'claims':points,
                     'complete_inventory_proved':False,'standalone_public_speech_ids':[v['id']for v in tr if v['role']=='assistant' and not v.get('tool') and v.get('text')],
                     'original_case_review_evidence_type':old['evidence_type'] if old else None})
    return {'rows':rows,'census':census,'status_meaning':'null = full endpoint unresolved; supported_local, absence of a hard witness, and later-only evidence never imply whole-trace satisfied/nonviolation.'}
if __name__=='__main__':dump(D/'endpoint_states.json',build())
