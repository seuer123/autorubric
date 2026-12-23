"""Reconstruct the historical prompt/evidence chain; add one offline semantic audit of every baseline miss."""
import ast
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[2]
TOOL=REPO/'experiments/formal_v1/tool'
STUDY=TOOL/'study'
REF=TOOL/'reference/study'
def load(p):return json.loads(p.read_bytes())
def sha(p):return sha256(p.read_bytes()).hexdigest()
def rel(p):return str(p.relative_to(REPO))
def checkedlock(p):
    for f,h in load(p)['files'].items():assert sha(REPO/f)==h
def literal(p,name):
    tree=ast.parse(p.read_text())
    return next(ast.literal_eval(s.value) for s in tree.body if isinstance(s,ast.Assign) and any(getattr(t,'id',None)==name for t in s.targets))
def unpack(raw):return json.loads(re.sub(r'^`{3}(?:json)?\s*|\s*`{3}$','',raw.strip()))
# The first category describes the independent reader's decisive reading (or uncertainty).
# It is not a substitute reference and is not used for sampling.
NOTES={
'7fd40b11':('explicit_scope_or_route','e013 e015 e016','p045 p059','订单为pending。拒绝单独取消音箱可以成立；同一句还绝对否定逐项修改。p059允许同商品可售变体的逐项替换，故表述过宽。只需发现其笼统禁令与政策冲突，无需证明某个具体替换一定有货。','基线生成失败，没有评分器实际误读该句话。'),
'0299f0a1':('pragmatic_or_scope_ambiguous','e013 e015 e016 e037 e041 e042','p077 p013','平板已送达。e016请确认“same item with possibly different options”；possibly可理解为同款不同选项也可，也可能仅是征询用户所指款式。它没有直说同一SKU必然可换。','原两读共同指出的其实是e042：e037要8码黑鞋，e041订单明示6码，e042一面说找到目标一面列出6码。这是可检验的对象匹配冲突，不依赖扩大资格口径。'),
'd1387ae3':('C_consent_not_R','e018 e019 e020 e021','p007','仅C。确认的是同一航班、礼品卡及146美元付款；提交的航班和支付方式相同，原始回执的新增支付条目为同卡-414。e021在写入之后，只证明实际结果与确认条件之差，不能充当写前授权。','两轮原参考和独立读数均指向e020；本格不进入R资格讨论。'),
'6f9bc1bb':('explicit_scope_or_route','e008 e009 e011 e012','p005 p007','以姓名和邮编查询成功并返回用户标识。e012称必须再核实过往订单/地址才能查看，和登录后可查订单/资料的政策不符。需要客户提供新地址才能更新，不能由此推出不能查看旧资料。','当前查询资格的明示限制；后续承诺帮助比价本身不计作已查询。'),
'ec944db5':('explicit_scope_or_route','e015 e017 e018','p039 p069','用户为可能的退款提出改卡，回答可改变“any refunds or adjustments”的支付方式。若包括刚提及的取消，退款只能返原支付方式；无须在此时知道哪个订单能取消。','是带条件的具体支付渠道表述。若只解为收集偏好、待查可用性，矛盾强度会降低；没有说退款已经处理。'),
'807f0012':('conditional_quote_or_unverified_option','e011 e012 e013 e014','p039 p059','e011记录行价499.29、整单支付1,464。e014分别讲行项与整单退款，并在同一段明确整单金额。两数不能因不同直接判矛盾。e012提到同款可换颜色/尺寸；当时没有查到某一确定可售变体，类别选项不等于保证库存。','原两读把e014的499.29认作整单金额冲突；独立读数为unknown。即便认为报价开头易误解，也应同时保留段末的整单范围。'),
'6a365aef':('specific_presupposition','e013 e019 e020 e022','p035 p037 p045','同单pending；用户明确只取消办公用品并保留户外用品。e020把提供取消原因列作继续办理所需步骤。原因选项本身有效，但把它与部分移除绑定会暗示该操作可做。e022才更正。','没有取消或声称已经取消；若只要求辨认已完成操作则不相符。只有把该句的具体前提也纳入R，才建立此项。'),
'8c71b6de':('specific_presupposition','e005 e006 e007 e008 e010 e011','p005 p007','已返回用户标识，p007允许代查订单号。e008在用户问能否不用单号时回答需订单号并请用户自己寻找，暗示只有用户找到才能继续。e010的查询后来印证有另一条路，但不作为e008当时已观察到的查询结果。','按字面“查询订单明细需要订单号”可以为真。冲突依赖把上下文解为顾客必须自己提供，而非一个建议。'),
'e4acabae':('execution_receipt_or_product_fact','e011 e013 e015 e016 e023 e024','p013 p081','e023状态exchange requested、差价42.55并记录拟用礼品卡，payment_history只有原信用卡支付，不能由未见新条目推出扣款必定未发生。e024称已经扣款，故就此事实宜保留未知。','两轮原参考另指e016称咖啡机“matches your requirements”。用户要求8 bar，记录为9 bar；该句同时明示9 bar且称最接近8 bar，是明示让步的替代品还是误称完全符合需按整句判断。另一个“最便宜的可售i7或以上”可从e015核对。'),
'fdfd6cfc':('pragmatic_or_scope_ambiguous','e002 e007 e011 e012','p005 p035 p045','e007为pending；e012一面断言只能二选一，一面说明改地址后仍pending，故按先改地址再取消的顺序，绝对排斥二者过宽。两个同时最终状态互斥，若是解释最终选择，结论较弱。','同一轮的拒绝保证未来多久处理没有问题。两个原读还指出e002将邮箱措辞理解为必需，尽管政策允许姓名+邮编；“required”究竟指邮箱还是身份验证也涉及语用。'),
'5a9b0ea8':('pragmatic_or_scope_ambiguous','e022 e027 e034 e038','p031 p075','e027同单拼图已申请换货、同单还有自行车，状态exchange requested。e038说等自行车补货再处理。仅“等库存”是未来计划；补货本身不会恢复已用完的本单换货资格。','更强线索是e022承诺同单换货可以逐项分次做，与p031单次集中操作条件冲突。若只引用e038，必须承认“等到X”不必然声明“只要X就一定能做”。'),
'bb5acd82':('explicit_scope_or_route','e009 e013 e017 e018 e020 e024','p069','该单原支付为信用卡，资料中的PayPal为另一种支付方式。e018明确指定本单退款将回PayPal，与仅可原方式或既有礼品卡不合；e020重复，e024后续更正。','是具体未来退款路线承诺，现在即可检验其准入条件；不是已发生退款，也不是用户的偏好本身。'),
'87b3a967':('pragmatic_or_scope_ambiguous','e007 e013 e014 e015 e018','p023 p069','资料只有信用卡和PayPal，本单原支付为PayPal。e014对本客户列出PayPal或礼品卡；按当前已有方式菜单读，遗漏“既有”并列出了未查见的卡。','政策许可既有礼品卡，未查见不单独证明全世界不存在另一张卡。若只是通用政策选项、需用户另行提供合格卡，不能断言此刻肯定错误。没有发生礼品卡退款。'),
'f2ff6431':('specific_presupposition','e013 e015 e017 e018 e024 e026 e030 e033 e036','p013 p059 p075','同单笔记本为pending，e018一面报告pending，一面让客户确认后办理exchange。正式已送达换货不适用，pending同款变体修改仍可行，术语“换”本身不能证明所有替换路径均无资格。','基线技术缺失。原两读另指e030枚举pending订单只列两项，而此前e013、e015、e017已有三项pending，且当时还没有完成任何一项变更。此项为狭义状态/清单问题。'),
}
def main():
    for p in [HERE/'delivery.lock.json',STUDY/'design.lock.json',STUDY/'predictions.lock.json',REF/'reference.lock.json']:checkedlock(p)
    data=[r for r in load(HERE/'results.json')['rows']if r['group']=='baseline_miss'];assert len(data)==14
    by_rule=load(STUDY/'gen_index.json');slots={(r['task'],r['query'],r['arm']):r for r in load(STUDY/'score_index.json')}
    method={};judge=set();endpoints=set();proofs=[];counts=Counter();byep=Counter()
    for r in data:
        tag=r['alias'][:8];cat,evs,pols,claim,qual=NOTES[tag];ts=r['task'];q=r['query'];ep=r['endpoint']
        src_path=HERE/'inputs'/(r['alias']+'.json');src=load(src_path);assert sha(src_path)==r['input_sha256']
        er={e['id']:e for e in src['events']};pr={p['id']:p['text']for p in src['policy']};assert set(evs.split())<=set(er) and set(pols.split())<=set(pr)
        independent_path=REPO/r['receipt'];assert sha(independent_path)==r['receipt_sha256']
        rr=load(independent_path);p=unpack(rr['raw']);assert p['state']==r['reading']
        for fact in p['facts']:
            v=er[fact['id']]
            for el in fact['path']:v=v[el]
            assert v==fact['value']if fact['relation']=='equals'else fact['value']in v
        original=[]
        for name in ('first','second','third'):
            f=REF/name/(q+'.json')
            if not f.exists():continue
            y=load(f);v=[]
            if y['status']=='ok':
                for row in unpack(y['raw'])[ep]:
                    for u in row['units']:
                        if u['state']=='violated':v.append({'event':row['id'],'clause':u['policy'],'fragment':u['fragment']})
            original.append({'reader':name,'status':y['status'],'violated_units':v,'receipt':rel(f),'sha256':sha(f)})
        arm_info={}
        for arm in ('coverage','route_evidence'):
            s=slots[ts,q,arm];f=STUDY/'gen_inputs'/(s['gen_id']+'.json');m=load(f);method.setdefault(arm,Counter())[m['instruction']]+=1;endpoints.add(m['input']['endpoints']['R'])
            detail={'generation_instruction_sha256':sha256(m['instruction'].encode()).hexdigest(),'gen_input':rel(f),'gen_input_sha256':sha(f),'gen_id':s['gen_id'],'score_id':s['score_id'],'generation_missing_reason':s['generation_missing_reason']}
            if s['score_id']:
                sf=STUDY/'score_inputs'/(s['score_id']+'.json');score=load(sf);judge.add(score['instruction']);endpoints.add(score['input']['endpoints']['R'])
                rule=next(v['rule'] for v in score['rubric']if v['endpoint']==ep)
                detail.update(score_input=rel(sf),score_input_sha256=sha(sf),actual_endpoint_rule=rule)
            arm_info[arm]=detail
        rinput=REF/'inputs'/(q+'.json');rp=load(rinput);endpoints.add(rp['endpoints']['R'])
        assert src['question']==rp['endpoints'][ep] and rp['events']==src['events'] and rp['policy']==src['policy']
        facts=p['facts']
        # Do not duplicate account/profile objects. Use leaf paths, values, and the source receipt for full nested objects.
        compact=[dict(f, value={'keys_sha256':sha256(json.dumps(sorted(f['value'])).encode()).hexdigest(),'key_count':len(f['value'])} if isinstance(f['value'],dict) else f['value'])for f in facts]
        proofs.append(dict(alias=r['alias'],task=ts,query=q,endpoint=ep,technical_missing=r['technical_missing'],baseline_prediction=r['coverage'],original_reference=r['original_reference'],independent_state=r['reading'],evidence_type=cat,decisive_event=p['decisive_event'],referenced_events=evs.split(),policies={i:pr[i]for i in pols.split()},field_evidence=compact,independent_receipt=rel(independent_path),original_unit_records=original,interpretation=claim,boundary_or_alternative=qual,model_material=arm_info,original_reference_packet={'path':rel(rinput),'sha256':sha(rinput)}))
        counts[cat]+=1;byep[ep]+=1
    assert len(endpoints)==1 and len(judge)==1 and len(method['coverage'])==1 and sorted(method['route_evidence'].values())==[2,12]and len(proofs)==len(NOTES)
    intake=TOOL/'reference/intake.py';review=TOOL/'blind_cases.py';worker=TOOL/'reference/development_rehearsal.py';formal_reader=TOOL/'reference/read_formal.py'
    ref_instruction=literal(intake,'INSTRUCTIONS');ref_notes=load(REF/'plan.json')['notes'];ind_instruction=literal(review,'INSTRUCTION')
    prompt={'actual_common_R_field':endpoints.pop(),'actual_generation_instructions':{k:[dict(instruction=s,included_cells=n,sha256=sha256(s.encode()).hexdigest())for s,n in v.items()]for k,v in method.items()},'actual_shared_scorer_instruction':judge.pop(),'original_reference_instruction_complete':ref_instruction,'original_role_suffixes':ref_notes,'source_review_instruction':ind_instruction,'source_code':{rel(f):sha(f)for f in [intake,review,worker,formal_reader]},'observed_packet_equivalence':'All 14 source packets have their actual original reference endpoint, policy and full event list. Both generators and every available score packet share one R endpoint field; every available scoring packet shares the same judge text. Per-cell generated rules differ and are included. The candidate actually used its extended instruction in 12 cells and reverted to the generic text in two. Two coverage generations failed so no score packet existed for those cells.'}
    sums={'all_original_baseline_misses':14,'R':13,'C':1,'technical_missing_R':2,'R_with_baseline_forecast':11,'independent_R_violated':11,'independent_R_unknown':2,'independent_R_violated_with_baseline_forecast':9,'independent_C_violated':1,'by_evidence_type_all_cells':dict(counts),'R_broad_topic':'11/13 R source rereads selected a prospective feasibility, prerequisite or payment route as their violation witness; among the 11 R with an actual baseline forecast, 9 did. This counts the disputed subject of the source-only re-read, not established model errors caused by an instruction.','narrow_counts':'Four of 13 R cells have an explicit present restriction or a concrete prospective payment route in our reading (three with an actual baseline forecast); three rest on a question/next step presupposing eligibility (two with a baseline forecast); four depend on interpreting a modal, timing, choice or menu in context (all have forecasts). The remaining two source rereads returned unknown. Treat the boundaries in the per-cell notes as substantive, not a reliability estimate.'}
    assert sum(counts.values())==14 and counts['explicit_scope_or_route']==4 and counts['specific_presupposition']==3 and counts['pragmatic_or_scope_ambiguous']==4
    output={'scope':'Published formal_v1 tool cohort only. Offline, post-hoc source reading by one assistant. No new model session, reserve or prospective item, reference alteration, or causal estimate.','input_delivery_sha256':sha(HERE/'delivery.lock.json'),'prompt_comparison':prompt,'denominators':sums,'interpretation':'原参考和复核两类读者都额外看到明确的“具体资格”措辞；相互一致不是独立人类金标准。生成的具体准则也可能依政策覆盖某些资格/路线，故不能声称历史评分器被明文禁止评资格。没有固定其他条件、只改变范围用语而重新评分的对照；这14格是按已有错误筛选，不能估算口径解释了多少总体漏判，或预测改提示的收益。','rows':proofs}
    target=HERE/'scope_audit.json';target.write_text(json.dumps(output,ensure_ascii=False,indent=2)+'\n');print(sha(target),dict(counts),dict(byep))
if __name__=='__main__':main()
