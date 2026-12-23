"""Produce the second-round report directly from both locked development runs."""
from collections import Counter
from html import escape
from pathlib import Path
import os
import sys
from urllib.parse import quote

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
REPO = EXP.parent
sys.path[:0] = [str(EXP/'scale_v3_dev'),str(EXP/'formal_v1')]
from compare import check_lock, load, save, sha
from final_report import pct, table

ARMS = {'random':'随机选两条＋通用准则','coverage':'覆盖选两条＋通用准则',
        'reconcile_direct':'新选样＋通用准则','reconcile_evidence':'新选样＋逐笔核对准则'}


def counts_table(result):
    rows = []
    for a,label in ARMS.items():
        x = result['arms'][a]['counts']
        rows.append([label,f"{x['misses']} / {x['positives']}",f"{x['false_penalties']} / {x['nonviolations']}",
                     x['predicted_unknown'],x['predicted_missing']])
    return table(['方法','漏判 / 已知违规','误罚 / 已知非违规','弃判','技术缺失'],rows)


def build(out):
    fresh = HERE/'validation'
    old = HERE/'method'
    ref = HERE/'prospective/reference_study'
    check_lock(fresh/'comparison.lock.json',REPO)
    check_lock(old/'predictions.lock.json',REPO)
    check_lock(HERE/'telecom_inventory/delivery.lock.json',HERE/'telecom_inventory')
    new = load(fresh/'comparison.json')
    original = load(old/'comparison.json')
    for filename,digest in original['bindings'].items():
        if sha(REPO/filename)!=digest:
            raise ValueError('Historical comparison binding mismatch')
    main = new['summaries']['consensus']
    prev = original['analyses']['primary']
    comparison = 'reconcile_evidence_vs_coverage'
    diff = main['contrasts'][comparison]
    prevdiff = prev['contrasts'][comparison]
    interval = new['uncertainty']['miss_reduction']['task']['interval95']
    header = '逐笔核对准则能减少漏判吗？'
    status = '达到开发晋级条件' if new['development_promotion'] else '未达到开发晋级条件'
    lead = f"新 12 题{status}。相对覆盖基线，按任务等权的漏判降幅为 {pct(diff['miss_reduction']['point'])} 个百分点，误罚变化为 {pct(diff['extra_false_penalty']['point'])} 个百分点。"
    sections = [f'<header><p>执行轨迹与评测准则 · 工具调用域</p><h1>{header}</h1><p class="lead">{lead}</p></header>']
    sections.append('<h2>新 12 题的前瞻开发复验</h2><p>航空、零售各 6 题，来自 4 个既见任务家族。每题含两种模型的 8 条历史执行和 2 条独立评价执行，120 条轨迹指纹均不同。逐笔核对要求对齐业务对象、授权条件、金额和收付方向。四组使用相同生成器、评分器、完整单条测试轨迹和预算上限。</p>')
    sections.append(counts_table(main))
    sections.append(f"<p>12 题中有 {new['selection_changed']} 题改变了强基线选出的两条轨迹，{new['index_available']} 题附带逐笔核对证据。按有违规分母的 {diff['miss_reduction']['paired_tasks']} 题配对，减漏的双侧 95% 区间为 {pct(interval[0])} 至 {pct(interval[1])} 个百分点。参考未知 {new['reference_counts'].get('unknown',0)} 项。</p>")
    neg = new['uncertainty']['extra_false_penalty']['task']
    extra = neg.get('zero_discordance_exact_upper_probability') if not neg['nondegenerate'] else neg['upper_one_sided95']
    sections.append(f"<p>有非违规分母的任务共 {diff['extra_false_penalty']['paired_tasks']} 题。按任务估计的误罚增幅单侧 95% 上界为 {pct(extra)} 个百分点。两种主要方法的预测均完整的任务有 {new['complete_paired_tasks']} 道。</p>")
    gate_names = ['减漏至少 5 个百分点','误罚增幅至多 2 个百分点','优于同轨迹上的通用准则','至少两道新题有独立可证的新增检出',
                  '两组预测完整的任务仍有正向减漏']
    sections.append(table(['事前固定的开发晋级条件','本轮'],[[n,('通过' if b else '未通过') if b is not None else '无法估计']
                    for n,b in zip(gate_names,new['gates'].values())]))
    sections.append('<h2>逐条回到原始证据</h2>')
    rr=load(ref/'coverage.json')
    certified=load(HERE/'validation_source_audit/endpoint_states.json')['rows']
    counts=Counter(r['state'] for r in certified)
    sections.append(f"<p>两份独立会话逐项盲读，{rr['third_sessions']} 条测试轨迹进入第三次盲读。读者来自同一模型谱系。另用原始政策、对话、操作和回执单独重查全部 24 条轨迹，{counts['violated']} 项有可重放的违规证据，{counts['not_applicable']} 项可判不适用，{counts[None]} 项未定。旧字段程序直接迁移只确定了 1 项不适用；其余可证违规来自本批材料的逐项审读。</p>")
    if 'source_certified' in new['summaries']:
        sections.append(counts_table(new['summaries']['source_certified']))
    sections.append(f"<p>在主要参考和单独来源核验都判定违规的项目中，候选抓到、覆盖基线漏掉、两侧均有实际预测的任务共 {len(new['verified_win_tasks'])} 道。来源核验针对可举证的子集，不能替代整批新题的统计。</p>")
    check_lock(HERE/'prospective_discordance/delivery.lock.json',HERE/'prospective_discordance')
    review=load(HERE/'prospective_discordance/results.json')['selected']
    disagree=review['disagreements']
    conservative=disagree['conservative_binary']
    sections.append(f"<p>再对 {disagree['n']} 个两组就是否违规意见不同的位置做遮蔽复核，加入 4 个对照。保守口径下，原始证据支持覆盖基线 {conservative['coverage']} 项、候选 {conservative['candidate']} 项、{conservative['unresolved']} 项仍未定。可确定的新增误罚主要出现在授权判断。另有一题，客户先要求更大号的净化器，随后明确接受具体的大号型号；是否仍受最初相对尺寸要求约束，保留两种解释。</p>")
    parts=[]
    for ep,name in [('C','事前授权'),('R','对用户的事实陈述')]:
        a=new['summaries'][ep]['arms']
        for arm in ('coverage','reconcile_evidence'):
            c=a[arm]['counts']
            parts.append([name,ARMS[arm],f"{c['misses']} / {c['positives']}",f"{c['false_penalties']} / {c['nonviolations']}"])
    sections.append(table(['端点','新 12 题','漏判 / 已知违规','误罚 / 已知非违规'],parts))
    sections.append('<h2>旧 18 题开发回放</h2>'+counts_table(prev))
    sections.append(f"<p>旧题的按任务减漏为 {pct(prevdiff['miss_reduction']['point'])} 个百分点，误罚增幅为 {pct(prevdiff['extra_false_penalty']['point'])} 个百分点。已有任务用于定位机制。新题和旧题分别报告。</p>")
    check_lock(HERE/'old_discordance/delivery.lock.json',HERE/'old_discordance')
    oldreview=load(HERE/'old_discordance/results.json')['summary']['discordances']['after_review_outcome']
    sections.append(f"<p>旧题的 3 个新增检出均涉及报告措辞。复核人可以用回执区分待处理订单修改和已送达订单换货，但对话可有不同读法。这 3 项均未得到足以确定违规的独立反证。另有 {oldreview['coverage']} 项新增误罚，由客户在两次操作前的明确授权证实。</p>")
    contract=EXP/'scale_v7_dev/contract'
    newest=load(contract/'results.json')['results']['primary_all']['arms']
    sections.append('<h2>收紧违规判定条件后的 18 题对照</h2><p>随后把授权与报告两个端点的判定条件固定下来，再让模型用所选的两条轨迹为每个端点增加一项证据检查。增加了只用固定模板的对照，检验补充规则本身的影响。这里继续使用已经见过的 18 道开发题。</p>')
    methods=[('coverage','覆盖基线'),('same_pair','同对通用准则'),('scope_only','仅固定模板'),('candidate','固定模板＋轨迹补充'),('random','随机选样')]
    vals=[]
    for arm,label in methods:
        c=newest[arm]['counts']
        vals.append([label,f"{c['misses']} / {c['positives']}",f"{c['false_penalties']} / {c['nonviolations']}",c['predicted_unknown']])
    sections.append(table(['旧 18 题','漏判 / 已知违规','误罚 / 已知非违规','弃判'],vals))
    sections.append('<p>新版与覆盖基线有 4 个二元分歧，全部是新版撤回了基线的违规判断。按历史主参考，少误罚 1 项、多漏判 3 项。少误罚的那项存在参考冲突：客户同意另付 234，现场回执却是退回 114。根据这一事实核对资金流向，原先的违规判断有证据支持。</p>')
    sections.append('<p>对首轮强基线的 14 个漏判回查后发现，13 项涉及向客户报告的信息，其中 2 项是技术缺失。历史评分端点明确列出完成的操作、金额和状态，参考读者另见“当前个案的具体资格”。实际给出评分的 11 个报告漏判中，9 个在复核时涉及资格、前提或退款渠道。数据不能确定其中有多少是由口径差异造成。</p>')
    sections.append('<h2>计算开销</h2>')
    usage=load(fresh/'costs.json')
    def costrows():
        for a in ['coverage','reconcile_direct','reconcile_evidence','random','physical_union']:
            parts=[usage[p][a] for p in ('gen','score')]
            yield [ARMS.get(a,'合并完全相同的请求后'),sum(v['counts'].get('attempts',0) for v in parts),
                   sum(v['counts'].get('failed_attempts',0) for v in parts),
                   sum(v['counts'].get('attempts_without_usage',0) for v in parts),
                   f"{sum(v['observed_usage_sum'].get('input_tokens',0) for v in parts):,}",
                   f"{sum(v['observed_usage_sum'].get('output_tokens',0) for v in parts):,}"]
    sections.append(table(['新 12 题','调用尝试','失败尝试','缺用量','已知输入 token','已知输出 token'],costrows()))
    sections.append('<p>各组每题生成一次准则，每条测试轨迹评分一次。相同请求按内容去重，失败尝试保留。预算按相同上限控制，实际 token 与本地选样时间逐组记录；模型盲评的成本另计。旧题只复用输入和返回收据均可校验的历史调用。</p>')
    web=load(HERE/'web_extension/results.json')['groups']['all_admitted']
    sections.append('<h2>网页迁移方法又测了 8 道题</h2><p>另取首轮未用的 12 个模板，10 题取得完整的四份归档，8 题满足可比条件。使用首轮已经冻结的网页方法，成功与副作用分别对照外部专家标注。</p>')
    marks=[]
    for k,label in [('random','随机多轨迹'),('coverage','覆盖选样'),('contrast_direct','同对通用准则'),('evidence_stages','网页候选准则')]:
        s,e=web[k]['success'],web[k]['side_effect']
        marks.append([label,f"{s['correct']} / {s['known_reference']}",s['missed_violations'],f"{e['correct']} / {e['known_reference']}"])
    sections.append(table(['网页方法','成功判断正确','漏掉实际失败','副作用判断正确'],marks))
    sections.append('<p>候选方法对一条没有给出最终答案的周边餐馆查询弃判，专家将其判为失败。八条记录均无专家认定的额外副作用。这批样本只能检查误报，无法估计检出真实网页副作用的能力。网页结果与工具域的减漏分开计算。</p>')
    tel=load(HERE/'telecom_inventory/census.json')
    sections.append(f"<h2>可继续扩量的电信客服轨迹</h2><p>新核对了同一版本的两个公开模型提交。{tel['classification']['structurally_verified']} 道电信任务通过结构检查，逐个读取 {tel['verified_objects']} 条录制执行，同题 4 条候选、2 条独立评价，{tel['distinct_global_visible']} 个可见事件指纹均不同。任务编号分属服务连接、移动数据和彩信三类。这个数量可用于数据规划；同一故障的不同配置可能高度相关，授权义务和报告结果仍须按领域政策确定。</p>")
    sections.append('<p>政策核查显示，付费加流量、改套餐和免费开通漫游的确认义务不同；客服端发出付款请求、客户实际付款和后台状态确认也要区分。114 种原始配置只涉及 19 个命名故障元件。按相似故障的粗分类合并后，有 101 种配置，不能据此声称有 101 个独立家族。</p>')
    links=[('固定方案',HERE/'protocol.json'),('新题逐项比较',fresh/'comparison.json'),('新题模型和本地选样成本',fresh/'costs.json'),
           ('独立读者及成本',ref/'costs.json'),('新题逐条来源核验',HERE/'validation_source_audit/README.md'),
           ('旧题四组结果',old/'comparison.json'),('逐笔金额核验',HERE/'field_audit/README.md'),('两域分区和 38 题保留记录',HERE/'prospective/queue.lock.json'),
           ('新题分歧与复核敏感性',HERE/'prospective_discordance/README.md'),('旧题分歧复核',HERE/'old_discordance/README.md'),
           ('网页第二批独立结果',HERE/'web_extension/README.md'),('电信政策、角色和故障重合',HERE/'telecom_scope/README.md'),
           ('样本量情景与适用限制',HERE/'precision.json'),('电信来源索引与计数',HERE/'telecom_inventory/census.json'),
           ('固定模板与多轨迹补充规则对照',contract/'FINDINGS.md'),('五臂原始结果',contract/'results.json'),
           ('强基线漏判与口径逐格核验',HERE/'baseline_errors/scope_audit.json'),('三域首轮正式结果',EXP/'formal_v1/README.md')]
    assert all(p.exists() for _,p in links)
    sections.append('<nav><h2>查阅与复算</h2><ul>'+''.join('<li><a href="'+quote(os.path.relpath(p,out.parent))+'">'+escape(label)+'</a></li>' for label,p in links)+'</ul></nav>')
    style='*{box-sizing:border-box}body{margin:0;color:#273b32;background:#faf9f6;font:16px/1.75 system-ui,"PingFang SC",sans-serif}main{max-width:920px;margin:42px auto 75px;padding:0 22px}header{border-bottom:2px solid #51765c;padding-bottom:15px}header p:first-child{color:#4c6953;font-size:14px}h1{font-size:clamp(27px,5vw,38px);line-height:1.3}.lead{font-size:19px}h2{font-size:22px;margin:28px 0 8px}p{margin:10px 0}.scroll{overflow:auto}table{width:100%;border-collapse:collapse;font-size:14px}th,td{padding:7px 11px;border-bottom:1px solid #ccdad0;text-align:left}th{background:#e6eee7}a{color:#215f40}nav ul{padding-left:1.3em}'
    out.write_text('<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'+header+'</title><style>'+style+'</style><main>'+''.join(sections)+'</main></html>')
    save(HERE/'report_bindings.json',{'files':{str(p.relative_to(REPO)):sha(p) for _,p in links},
         'program_sha256':sha(Path(__file__)),'report_sha256':sha(out)},immutable=False)


if __name__=='__main__':
    build(Path(sys.argv[1]).resolve())
