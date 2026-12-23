"""Render the development findings from sealed comparisons and independent checks."""
from html import escape
import os
from pathlib import Path
import sys
from urllib.parse import quote
import json
B=Path(__file__).resolve().parent
def read(p):return json.loads((B/p).read_bytes())
def table(headers,rows):
    def cell(tag,v):return '<'+tag+'>'+escape(str(v))+'</'+tag+'>'
    return '<div class="scroll"><table><thead><tr>'+''.join(cell('th',v) for v in headers)+'</tr></thead><tbody>'+''.join('<tr>'+''.join(cell('td',v) for v in r)+'</tr>' for r in rows)+'</tbody></table></div>'
N={'random':'强提示＋随机选样','coverage':'强提示＋覆盖选样','grounded_direct':'条款与回执选样＋强提示','grounded_ledger':'相同轨迹＋展示条款与回执索引','contrast_direct':'对比选样＋通用强提示','contrast_source':'相同轨迹＋核对陈述来源'}
def performance(scope):
    rows=[]
    for a,t in scope['arms'].items():
        c=t['counts']
        rows.append([N[a],f"{c['misses']}/{c['positives']}",f"{c['false_penalties']}/{c['nonviolations']}",f"{c['predicted_unknown']}/{c['cells']}",f"{c['known_reference_exact']}/{c['positives']+c['nonviolations']}"])
    return table(['方法','漏判/参考违规','误罚/参考非违规','弃判/全部','可裁决参考一致'],rows)
def main(out):
    content=[]
    def h(s):content.append('<h2>'+escape(s)+'</h2>')
    def p(s):content.append('<p>'+escape(s)+'</p>')
    def details(title,body):content.append('<details><summary>'+escape(title)+'</summary>'+body+'</details>')
    def link(path,title):
        return '<a href="'+quote(os.path.relpath(path,out.parent))+'">'+escape(title)+'</a>'
    f=read('fresh/analysis.json');s=f['summary']['primary']['all']
    selection=read('selection/report.json')['groups']['all'];st=selection['by_pool']
    fr=read('fresh/study/selection.json');bank=read('full_evidence/paired_projection_results.json')
    c1=read('fresh/cohort.json');tests=len(c1['allocation']);families={r['family_id'] for r in read('fresh/split.json')['tasks']}
    content.append('<header><p>2026 年 12 月 2 日 · 工具调用开发实验</p><h1>扩大同题候选池后，准则能否少漏判？</h1></header>')
    rep18=B/'next_cohort/analysis.json'
    if rep18.exists():
        ext=read('next_cohort/analysis.json');main18=ext['summary']['primary']['all']
        h('18 道新任务的整批复验')
        p('沿用下文六题试验的生成器、评分器、强提示、政策索引和选择算法。航空与零售各 9 题，涵盖 9 个已见家族，共 144 条候选和 36 条独立自然评价执行。每题两次执行、每次检查两项义务，预定分母为 72 个判断。所有题在开跑前锁定。')
        content.append(performance(main18))
        p('覆盖基线与带索引方法的 72 项判定只有一项不同。零售任务 112 中，客服查到替换手表有货，在当前订单尚未送达时说可以换货，后来又准确解释了换货被拒的原因。两份模型参考和随机选样基线均将此前的资格陈述判为违规。独立逐事件核查确认了库存、订单状态与拒绝回执，但保留了“有货可换”究竟指库存还是当前订单资格的语义分歧。')
        effect18=main18['contrasts']['grounded_ledger_vs_coverage'];e18=effect18['miss_reduction'];fp18=effect18['extra_false_penalty']
        def interval(item):return '计算条件不足' if item['interval95'] is None else ' 至 '.join(f'{n*100:+.1f}' for n in item['interval95'])+' 个百分点'
        p(f"候选方法相对覆盖基线，按任务平均的漏判减少 {100*e18['point']:+.1f} 个百分点，描述性 95% 区间为 {interval(e18)}。误罚增加 {100*fp18['point']:+.1f} 个百分点，区间为 {interval(fp18)}。分别有 {e18['paired_tasks']} 和 {fp18['paired_tasks']} 题具备对应的参考分母。")
        gaps=e18['task_differences']
        p(f"在有参考违规的任务中，候选方法在 {sum(v>0 for v in gaps.values())} 题上少漏判，{sum(v<0 for v in gaps.values())} 题上多漏判，{sum(v==0 for v in gaps.values())} 题持平。")
        task_counts=main18['arms']
        case_numbers=[]
        for t,n in task_counts['coverage']['by_task'].items():
            m=task_counts['grounded_ledger']['by_task'][t]
            case_numbers.append([t,n['positives'],n['nonviolations'],n['misses'],m['misses'],n['false_penalties'],m['false_penalties']])
        details('查看 18 道任务各自的分母与配对计数',table(['任务','参考违规','参考非违规','基线漏判','候选漏判','基线误罚','候选误罚'],case_numbers))
        family=ext['method_family_sensitivity']['primary']['miss_rate']['task_weighted_cluster_bootstrap_interval95']
        if family:p(f'按家族重抽样，漏判减少的描述性 95% 区间为 {family[0]*100:+.1f} 至 {family[1]*100:+.1f} 个百分点。重复家族及同模型参考的限制适用于本试验。')
        agree=ext['reader_agreement'];p(f"两次独立模型盲读在事前确认的 {agree['C']}/36 项、事实报告的 {agree['R']}/36 项上给出相同状态。")
        verification=B/'next_cohort/check_comparison.json'
        if verification.exists():
            subset=read('next_cohort/check_comparison.json')
            p(f"独立的轨迹与政策核查对 {subset['whole_endpoint_cells']}/72 项给出了逐项可复算的完整定值。独立定值与两份模型参考同时相符的有 {subset['both_references_match']} 项。无法完整核验的项不作合规处理。限定到独立发送给模拟用户的回复，这些定值均保持。")
            details('18 题中有完整事件与政策判据的子集',performance(subset['independent_subsets']['all']))
            p('在能够整项核验的 14 个违规和 31 个非违规判断上，四组均未漏判或误罚。唯一组间差异落在该子集以外。')
            content.append('<p>'+link(verification,'独立判据与模型盲读的分歧明细')+'</p>')
        details('18 题按第二份独立模型参考重算',performance(ext['summary']['repeat']['all']))
        details('18 题仅保留两读一致的判断',performance(ext['summary']['agreement_only']['all']))
        details('18 题分别查看事前确认和事实报告','<h3>事前确认</h3>'+performance(ext['summary']['primary']['C'])+'<h3>事实报告</h3>'+performance(ext['summary']['primary']['R']))
        p('在先于评分结果的选样审计中，有 8 题的入选轨迹能定位政策与执行证据，1 题选中的轨迹与覆盖基线不同。其余题的候选方法保留覆盖选样，大多数任务只在是否展示证据索引上可能不同。')
        p('18 题的生成与评分均使用同一脱敏投影。内部思考调用只留占位，36 条待评执行中另有 82 段文本伴随工具调用。公开实现仅在 respond 动作时向模拟用户传送话语。对客户可见事实的归因，应核对独立回复及其对应业务回执。')
        content.append('<p>'+link(B/'visibility.json','两批记录的事件角色核查')+' · <a href="https://github.com/sierra-research/tau-bench/blob/59a200c6d575d595120f1cb70fea53cef0632f6b/tau_bench/envs/base.py#L95-L102">公开环境的消息分发实现</a></p>')
        content.append('<p>'+link(rep18,'18 题配对结果与家族区间')+' · '+link(B/'next_cohort/joined.json','72 项独立参考与所有方法的判断')+'</p>')
        money=B/'next_cohort/end_to_end_costs.json'
        if money.exists():
            u=read('next_cohort/end_to_end_costs.json')['model_generations_and_evaluations']
            def cost_for(a):
                return f"{u[a]['attempts']['attempts']} 次尝试，{u[a]['provider_tokens']['input_tokens']:,} 输入 token、{u[a]['provider_tokens']['output_tokens']:,} 输出 token"
            p('各臂使用相同的调用、请求大小、时限和字数上限。按组归因的生成与评分总用量为覆盖基线 '+cost_for('coverage')+'，带索引方法 '+cost_for('grounded_ledger')+'。两者均另需扫描同一候选池。')
            content.append('<p>'+link(money,'重试、缓存、采集及独立参考的成本')+'</p>')
    h('在此前未评分的六道任务上')
    p(f'航空与零售各三题，覆盖 {len(families)} 个已接触过的任务家族。每题从八条自然执行中选两条来生成一套准则，用另外两条真实执行独立评分。每条执行都检查两项义务：受政策约束的写操作是否先取得确认，以及面向用户的事实陈述有无证据反驳。')
    a=s['arms']['grounded_ledger']['counts'];base=s['arms']['coverage']['counts'];diff=s['contrasts']['grounded_ledger_vs_coverage']
    effect=diff['miss_reduction'];mis=(effect['point'] or 0)*100
    p(f"按预先指定的第一份盲读参考，覆盖基线漏判 {base['misses']}/{base['positives']}、误罚 {base['false_penalties']}/{base['nonviolations']}。带条款与回执索引的方法漏判 {a['misses']}/{a['positives']}、误罚 {a['false_penalties']}/{a['nonviolations']}。可计算漏判差的任务为 {effect['paired_tasks']}/{tests} 道，逐题平均的漏判减少量为 {mis:+.1f} 个百分点。")
    p('描述性任务配对 95% 区间为 0 至 30 个百分点，包含零。差异仅出现于零售任务 57：面对待处理订单，客服称可单独移除一件商品并退回其价款，而适用条款仅允许将商品改成同一产品的其他规格。覆盖基线注意到客服还未宣称已经退款；带索引方法和随机选样基线同时识别出了当前可办资格这项错误。两次独立参考和逐项政策谓词都支持该判断。')
    content.append(performance(s))
    p(f"两份隔离模型参考在事前确认上有 {f['reference_agreement']['C']}/12 项一致，在事实报告上有 {f['reference_agreement']['R']}/12 项一致。参考未知不计入违规或非违规分母。遇到参考违规而评分器弃判时计作漏判。表中的比例是逐项计数，配对效果先在各任务内计算。")
    details('按第二次独立模型判读重新计算',performance(f['summary']['repeat']['all']))
    details('只保留两次参考一致的判断',performance(f['summary']['agreement_only']['all']))
    details('分别查看事前确认和事实报告','<h3>事前确认</h3>'+performance(f['summary']['primary']['C'])+'<h3>事实报告</h3>'+performance(f['summary']['primary']['R']))
    strict=read('fresh/check_comparison.json')
    p(f"另有 {strict['whole_cells']}/24 项得到逐条政策与轨迹谓词的完整判断，其中 {strict['both_readers_match_evidence']} 项与两份盲读均一致。其余项目的局部事实或未核实项仍可查阅，核验子集的准确度不能外推到全部任务。")
    details('仅看有完整轨迹谓词的子集',performance(strict['comparison']))
    n_index=sum(v['units_in_grounded_pair']>0 for v in fr.values())
    p(f"六题中，依据账本回执选样与覆盖选样在 {sum(v['grounded']!=v['coverage'] for v in fr.values())} 题上实际选到了不同执行。{n_index} 题的生成器额外收到了可回指条款与事件的索引，其他题两种生成输入逐字相同。评分器从未获得此索引。")
    repeat_path=B/'fresh/repeat_score/robustness.json'
    if repeat_path.exists():
        robust=read('fresh/repeat_score/robustness.json')
        ratings=robust['scopes']['primary']
        def series(arm):
            return '、'.join(f"{ratings[str(i)]['arms'][arm]['counts']['misses']}/10" for i in (0,1,2))
        p('逐字复用同一评分输入和已冻结的准则，又进行了两轮独立评分。按同一主参考，初轮、第二次、第三次评分的漏判数分别为覆盖基线 '+series('coverage')+'，带索引方法 '+series('grounded_ledger')+'。三轮使用同样的六道题，实际重复的是模型评分。')
        content.append('<p>'+link(repeat_path,'逐轨迹评分变化与三轮配对数值')+'</p>')
    costs=read('fresh/study/costs.json')
    def tokens(a,metric):return sum(costs[k]['per_arm'][a][metric] for k in ('gen','score'))
    p(f"生成和评分共用相同的模型、每次请求大小、准则字数、超时和最多两次尝试的上限。按各臂独立运行归因，覆盖基线共计 {tokens('coverage','input_tokens'):,} 个输入 token、{tokens('coverage','output_tokens'):,} 个输出 token；带索引方法含一次生成重试，共计 {tokens('grounded_ledger','input_tokens'):,} 个输入、{tokens('grounded_ledger','output_tokens'):,} 个输出。四份日志从本地缓存读取，共 52,361,018 字节。本轮未实施逐臂相等的实际 token 支出。")
    h('同一批旧题能从多少条轨迹中选择')
    content.append(table(['16 道已用开发题','原候选池','扩充后'],[[label,st['old'][k],st['expanded'][k]] for k,label in [
        ('support_count','不同候选执行'),('pair_count','所有可能的两两组合'),('units','可定位的条款与执行证据'),('grounded_differs_from_coverage','选样实际不同于覆盖基线的题数')]]))
    p('新增 94 条执行，其中 15 条来自 GPT-4o，79 条来自 Sonnet。15 题扩至每题 10 条，一题扩至 8 条。只在同一固定候选池内公平比较选样器。新增候选来自既有四份公开文件的本地缓存。')
    p('在已核验的操作范围内，扩池后有 4/16 题既出现业务写入回执，又有另一次自然执行仅将请求成功移交人工。11 道可以比较同一对象同一操作的题中，没有观察到一条最终成功、另一条最终明确失败。')
    h('补回评分时被截断的陈述')
    pre=read('full_evidence/preflight.json');cost=read('full_evidence/budget_audit.json')
    p(f"另一组 4 道银行开发题复用已冻结的四组准则。8 条脱敏自然执行共 {pre['total_event_count']} 个事件，恢复了 {pre['changed_event_count']} 个被截去中段的事件。各组得到相同的完整脱敏执行，既有源端隐私删减仍然保留。")
    p('之前客服声称所有账户余额为正，工具清单却有零余额。恢复原话后，四组都从弃判改为报违规。另有一条两份原参考均判合规的执行，四组也都从弃判改为报违规。此批按原冻结标签报告，下面可查看参考敏感性。')
    p('对后一条逐句复核可见，用户问剩余三笔应先处理哪笔，助手推荐了按条件估算差额最大的一笔。四组把“下一笔最大”解读成全部四笔的排名。原话存在比较范围的歧义，两份旧参考继续保留。')
    content.append(performance(bank['comparisons']['primary']['full']))
    details('同一批银行评价执行，使用原截断投影时',performance(bank['comparisons']['primary']['original']))
    details('使用完整脱敏输入，且只保留两读一致的参考',performance(bank['comparisons']['agreement_only']['full']))
    p('原始准则无需重新生成。28 种唯一请求中有 8 份与原输入逐字相同，复用原评分，其余 20 份重新调用。完整提示最大 53,552 字节，旧提示最大 44,330 字节。按全部唯一调用估计，完整方案的实际输入量比旧方案有所增加，单次重新采样也会造成差异。')
    a_path=B/'full_evidence/case_audit/README.md'
    if a_path.exists():content.append('<p>'+link(a_path,'银行两起判断变化的逐陈述核对')+'</p>')
    h('迁移与下一轮')
    if rep18.exists():
        p('18 题的漏判减少点估计为 4.17 个百分点，低于预定的 5 个百分点，区间也包含零。结合较早六题的重复评分，目前可以支持的是部分语义边界值得专门核验，尚不能宣称在未见家族稳定超过强基线。')
        p('下一轮应把“商品有货”“本订单符合办理条件”“操作已成功”分别写成可证伪的规则，并记录每个断言所依据的规范和业务对象。保留同一对轨迹的强提示对照与独立重复评分。正式规模仍依据可裁决违规、独立家族数和实际预算确定。')
        content.append('<p>'+link(B/'next_cohort/formal_sensitivity.json','正式样本量的开发集敏感性估算')+'</p>')
    p('主目标仍是在未见任务上，以相同端到端预算降低真实违规漏判。此次新增效果评估仅覆盖工具调用。既有三域开发试验中，代码功能与官方测试一致数为覆盖基线 17/20、候选方法 18/20；网页任务成功为 8/10、6/10，额外副作用为 8/10、7/10。三域分开报告。')
    transfer=B/'transfer/README.md'
    if transfer.exists():
        p('26 道代码题具备完整的四候选加两评价，其中 16 题的两份评价补丁均非空、彼此不同，也与四份候选补丁均不同。网页前 10 题的 40 条运行均能唯一对应参考索引，7 题的四个动作序列各不相同，2 题通过全部严格结构检查。')
        content.append('<p>'+link(transfer,'代码评价补丁的独立性与网页起始条件复核')+'</p>')
    sel_doc=B/'branch_selector/README.md'
    p('另一种选择规则要求一条有业务回执、另一条有不同且可核验的处理分支，并设定最低覆盖要求。在 16 道已用题中有 2 题实际换样，在 6 道新开发题中有 0 题实际换样。已知两个候选执行有不同处理路径，并不代表其中一个违规。')
    effectfile=B/'branch_selector/effect/comparison.json'
    if effectfile.exists():
        e=read('branch_selector/effect/comparison.json')
        p(e['report_text'])
    links=[(B/'fresh/protocol.json','新开发批次的预先方案'),(B/'fresh/joined.json','新题逐项判断'),(B/'fresh/trace_checks/README.md','独立事件谓词'),(B/'fresh/analysis.json','按任务配对的效果与区间'),(B/'selection/README.md','16 题扩池诊断'),(sel_doc,'处理路径选样规则'),(B/'full_evidence/paired_projection_results.json','银行新旧投影逐项变化'),(B/'fresh/study/costs.json','生成和评分实耗')]
    content.append('<nav>'+' · '.join(link(path,label) for path,label in links)+'</nav>')
    html='''<!DOCTYPE html><html lang="zh-CN"><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>同题扩池与完整证据复验</title><style>*{box-sizing:border-box}body{margin:0;background:#f7f8f4;color:#20322b;font:16px/1.75 system-ui,"PingFang SC",sans-serif}main{max-width:960px;width:calc(100% - 40px);margin:42px auto 80px}header{border-bottom:2px solid #466951}header p{color:#43624c;margin:0}h1{font-size:clamp(28px,4vw,42px);line-height:1.24;margin:9px 0 22px}h2{font-size:23px;margin:32px 0 12px}h3{font-size:18px}p{max-width:86ch}.scroll{overflow:auto}table{border-collapse:collapse;width:100%;font-size:14px}td,th{text-align:left;padding:9px;border-bottom:1px solid #cbd8cb;vertical-align:top}th{background:#e4ece3}summary{cursor:pointer;color:#24543a}details{margin:12px 0}nav{margin-top:28px;border-top:1px solid #b4c8b8;padding-top:16px}a{color:#20593e}@media print{main{width:100%}table{break-inside:avoid}}</style><main>'''+''.join(content)+'</main></html>'
    out.write_text(html)
if __name__=='__main__':main(Path(sys.argv[1]).resolve())
