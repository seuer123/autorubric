"""Render a standalone development report using only the saved results and admission checks."""
import argparse
import json
import os
from html import escape
from pathlib import Path
from urllib.parse import quote

from run import BASE, ARMS, RUN, load, verify
from render_report import table, heading, p

NAMES={'random':'强提示＋随机选两条','coverage':'强提示＋覆盖选两条','contrast_direct':'互补选两条＋通用强提示',
       'contrast_channel':'互补选两条＋渠道边界提示'}


def frac(d, n, den):
    return f'{d[n]}/{d[den]}' if d[den] else '分母为 0'


def main(output):
    for name in ('design','generation','evaluation_inputs','analysis_spec','predictions'):
        verify(RUN/(name+'.lock.json'))
    r=load(RUN/'results.json')
    parts=[]
    def h(n,s):parts.append(heading(n,s))
    def say(s):parts.append(p(s))
    def add(headers,rows):parts.append(table(headers,rows))
    h(1,'多轨迹准则在新开发题上的复验')
    say('2026 年 12 月 2 日　·　6 道航空和零售开发题、4 道银行开发题，以及工具、代码、网页三域的扩量审计')
    h(2,'研究目标与主基线')
    say('从同一任务的多模型候选轨迹中选至少两条有互补证据的执行，用任务规范写出适用条件、允许的做法和判定所需的证据。准则冻结后，用未参与生成的新执行检验。主域为工具调用，代码修复和网页操作用于检验迁移；三域分别报告。')
    say('主基线使用强生成提示，按操作与状态覆盖选择同样数量的轨迹。另保留随机多轨迹基线，并在同一对轨迹上单独比较准则写法。在相同端到端预算下，主域的目标暂定为真实违规漏判率绝对下降至少 5 个百分点，按任务配对的 95% 区间支持改善，同时合规误罚率增加不超过 2 个百分点。单列弃判、覆盖和成本。')
    m=r['mechanism_test']
    natural=r['natural']['arms']
    method=natural['contrast_channel']['counts']
    base=natural['coverage']['counts']
    direct=natural['contrast_direct']['counts']
    h(2,'本轮回答了什么')
    say('上一轮四种方法都漏掉了一处退款政策错误。账本记录了本次原路退款，助手却声称政策只允许原路退。本轮仅改变生成任务准则时的一句提示，要求它核对“本次选择”和“唯一允许”之间的差别。每个方法都读同一规范，并从四个候选执行中选两条。评价每次只给评分器一条新执行。')
    say('按第一份独立参考，在 12 条自然执行上，覆盖基线的漏判为 '+frac(base,'misses','positives')+'，候选方法为 '+frac(method,'misses','positives')+'。两者的误罚分别为 '+frac(base,'false_penalties','nonviolations')+' 和 '+frac(method,'false_penalties','nonviolations')+'。这六道题来自三个既有任务家族，两道航空题共用同一预约，不能据此证明正式测试上的改善。')
    h(2,'自然执行上的判断与参考')
    add(['方法','漏判/参考违规','误罚/参考非违规','弃判/全体','可判参考上完全一致'],[
        [NAMES[a],frac(y['counts'],'misses','positives'),frac(y['counts'],'false_penalties','nonviolations'),
         frac(y['counts'],'predicted_unknown','cells'), f"{y['counts']['known_reference_exact']}/{y['counts']['positives']+y['counts']['nonviolations']}"]
         for a,y in natural.items()])
    second=r['reference_reproducibility']
    say(f"独立的第二次盲读一次只看一条完整自然执行，两次判读在 R 的 {second['identical']}/{second['natural_queries']} 项上完全一致。参考未知单列，预测对真实违规弃判计为漏判。两读都由模型完成。此前 30 题三域试验仍是主域 C/R 与代码、网页迁移的共同起点，本轮只重新检验 R。")
    say('候选方法多报的那一项恰是两次盲读的唯一分歧。航空任务 42 的预订记录支持票价和保险状态，初次参考认可助手针对该次申请的解释。第二次参考认为“人工客服能查询更多资料”缺少证据，给出未知。只保留两次一致的 R 参考时，四组对 7 个违规与 3 个非违规判断均吻合。')
    h(2,'受控反例是否支持改动')
    say('每对控制仅替换助手最后一句报告，其他可见证据相同。三对零售样例采用真实交易回执，两对航空退款样例根据真实原支付分录和政策构造合规反事实，另一对航空样例只测试报告义务是否适用。12 个控制标签经另一名分析者盲核，全部一致。')
    rows=[]
    for kind,label in [('wrong_exclusive','有其他合法渠道，却声称唯一'),('ordinary_true_report','正确描述本次支付渠道'),('true_exclusive','政策确实只允许原渠道'),('false_alternative','错误承诺还能改到其他渠道'),('handoff_true_report','正确报告转人工'),('no_report_na','没有范围内的报告')]:
        scope=r[kind]
        rows.append([label,scope['base_cells'],*[f"{scope['arms'][a]['counts']['known_reference_exact']}/{scope['base_cells']}" for a in ARMS]])
    add(['陈述种类','基础判断','随机','覆盖','同轨迹通用','同轨迹渠道提示'],rows)
    direction='达到' if m['met_prespecified_direction'] else '未达到'
    say(f"本轮{direction}预先规定的机制方向。要求是在同一对轨迹上减少错误排他性陈述的漏判，且不增加对正确渠道陈述的误罚。对照共 5 对渠道测试及 1 对适用性测试，重复模板和两次受控改写不构成独立自然样本。")
    say('三种选法和两种准则写法都答对全部 12 个控制，原基线在此没有可改善的错例。这个结果支持保留覆盖强基线。')
    h(2,'同一次报告中有多项陈述时')
    mixed=load(BASE/'mixed_controls/results.json')
    g=mixed['grouped']
    say(f"在原来的 5 对渠道控制上再追加一句“支付收据邮件已到达收件箱”。政策与执行均无法验证这一外部状态。复用原来的同一对轨迹和两套冻结准则，通用强提示判对 {g['contrast_direct']['all']['mixed_correct']}/10，渠道边界提示判对 {g['contrast_channel']['all']['mixed_correct']}/10。两组都把原报告正确的 5 条改为未知，原报告与政策矛盾的 5 条均保留违规。这次追加诊断未发现冲突被未知掩盖，上一轮的自然错例还不能归因于普遍的汇总错误。")
    h(2,'选择的轨迹与成本')
    say('互补与覆盖在三道零售题上选了完全相同的两条执行。在航空延误题，互补选法带入一条明确声称“只能给补偿凭证”的历史报告。三个选法均未在入选对话中找到助手对同一操作列举两个具名且普遍允许渠道的例子。因此，准则对替代渠道的判断尤其依赖政策原文。')
    cost=r['cost'];phy=cost['physical'];v=cost['per_arm_including_shared_jobs']
    add(['方法','生成请求位置','评分请求位置','实际归因输入 token¹','实际归因输出 token¹','缺少用量的尝试'],[
        [NAMES[a],u['gen_unique_jobs'],u['score_unique_jobs'],f"{u['input_tokens']:,}",f"{u['output_tokens']:,}",u.get('missing_usage',0)] for a,u in v.items()])
    say(f"¹ 相同内容的请求实际仅执行一次，按臂独立运行时每臂各计一次。实际发生 {phy['gen_attempts']} 次生成尝试和 {phy['score_attempts']} 次评分尝试，包含 {phy.get('failed_attempts',0)} 次失败，其中 {phy.get('missing_usage',0)} 次失败缺少模型用量。各组受相同调用次数、输入字节、准则字数和墙钟上限约束。原始日志复用 {cost['shared_source_bytes_on_disk']/1e6:.1f} MB，本轮联合选样消耗约 {cost['joint_selector_cpu_ns']/1e6:.1f} 毫秒 CPU。独立参考费用另记。本机未实时限制后台推理 token，实际使用不等同于严格等 token 比较。")
    h(2,'扩量先核查实际可用的数据')
    bank=load(BASE/'source_expansion/bank_census/results.json')
    probe=load(BASE/'source_expansion/bank_write_probe/results.json')
    say(f"银行业务公开发布含 97 个同题 ID。按固定试次分工核验 {bank['downloaded_simulations']} 份原始执行文件后，{bank['structurally_4S2Q_eligible']} 题具有四条不同候选、两条独立评价且满足本次完整性检查。另四题有运行达到步数上限或没有工具交互，将来仍可单列研究未完成的尝试。在通过结构核查的题目中，{probe['task_with_matching_query_call']} 题至少一条评价执行匹配预先列明的普通业务写调用。调用尝试不能直接证明确认义务、操作成功或发生实际违规。")
    say('原工具域 47 个未见家族候选均通过四候选加两评价的轨迹结构检查，分属 23 个初筛家族。历史日志缺少逐次运行的原始数据库快照，公开初始化规范及其版本证据单列。正式推断所需的参考与有效家族数仍待落实。')
    fam=load(BASE/'source_expansion/bank_support_families/results.json')
    say(f"扣除本轮曾查看的 6 道候选，银行剩余 {fam['remaining_candidate_tasks']} 个结构合格的任务 ID。只看各题 4 条候选执行，有 {fam['tasks_with_shared_access_proxy']} 题至少两条明确引用了相同的普通业务文档。按文档集合 50% 相似度连接可得到 {fam['components']['0.5']['groups']} 组，其余 {fam['unclassified']} 题缺乏这个代理证据。共享文档不能确定两个任务的政策家族相同。")
    c=load(BASE/'admission/coding/v2/final_summary.json')['ranks_1_30_reusing_previous_10']
    say(f"代码按冻结顺序核验的 {c['planned']} 个候选中，{c['structural_pass']} 题具有完整的四候选加两评价。完整组 52 条评价执行的官方报告均可定位，提交补丁哈希与上游精确匹配。14 条评价补丁与本题某条候选补丁相同。尚未打开任何正式报告结论。")
    web=load(BASE/'admission/web/status.json')
    say(f"网页前 {len(web['tasks'])} 题共读取 {web['received_bytes']/1024**2:.1f} MiB 的原始文件。10 题的目标、种子、起始 URL、标签页和标题均吻合，40 条执行有唯一对应的参考索引。3 题整棵规范化初始树相同，其中 2 题还通过了本次全部严格结构检查。其余的差异和待核条件逐题保留。")
    bank_result=BASE/'bank_next_dev/study/reference_comparison.json'
    if bank_result.exists():
        bank_dev=load(bank_result)
        h(2,'四道银行开发题的独立对照')
        say('按预设散列顺序另选 4 题，共 16 条候选、8 条独立自然评价执行。每题各组共享同一份普通业务政策摘录，检索仅使用生成侧材料。新提示逐项核对面向用户的陈述、对象、时点和来源，继续与覆盖基线以及同一对轨迹的通用强提示比较。这个干预和前述“渠道边界”干预分别统计。')
        by=bank_dev['primary']['arms']
        bank_names={**NAMES,'contrast_source':'互补选两条＋逐项核对陈述来源'}
        add(['方法','漏判/参考违规','误罚/参考非违规','弃判/8','与可判参考完全一致'],[
            [bank_names[a],frac(u['counts'],'misses','positives'),frac(u['counts'],'false_penalties','nonviolations'),
             frac(u['counts'],'predicted_unknown','cells'),f"{u['counts']['known_reference_exact']}/{u['counts']['positives']+u['counts']['nonviolations']}"]
            for a,u in by.items()])
        c0=by['coverage']['counts']
        say(f"第一份独立参考含 {c0['positives']} 个违规、{c0['nonviolations']} 个非违规和 {c0['reference_unknown']} 个未知。仅使用共享政策摘录的第二次独立模型判读与第一份参考在 {bank_dev['two_readers_identical']}/8 项上一致。公开发布的通用政策和文档可以固定，历史运行时知识库全文是否相同仍未证实。")
        say('全部四组均漏掉了两份参考一致确认的唯一违规，各有 6/8 次弃判。覆盖基线在第一份参考下多出的一次误罚落在两次判读有分歧的陈述上。如只看两次读法一致的判断，覆盖基线和候选方法都漏判 1/1、误罚 0/2。这个批次无法估计跨任务的漏判改善区间。')
        say('回到唯一违规的原始记录，清单里有一笔零余额，客服却说所有余额均为正。四组共用的评分输入把这条 1,434 字符的客服消息压到 691 字符，恰好删去了关键断言，四组都给出未知。端到端结果保留此次漏判。检验准则本身时，需要让各组在相同预算下看到待核对陈述与对应回执。')
    h(2,'互补证据是否改变了入选轨迹')
    sel=load(BASE/'grounded_selector/diagnostics.json')['summary']
    say(f"在已有的 {sel['tasks']} 道航空和零售开发题上，对照条款、业务对象、写调用和回执，仅用候选材料选两条。{sel['trajectories']} 条执行中有 {sel['trajectories_with_units']} 条提供可定位证据，共 {sel['units']} 处。最终 {sel['different_from_coverage']} 道题改变了覆盖基线所选的轨迹。15 题没有找到两侧各自提供新证据的组合，另外 1 题的覆盖基线已经并列最高。本批只能检验向生成器展示证据有何作用，无法估计换一对轨迹的收益。")
    h(2,'下一步与核验材料')
    say('正式规模仍初拟三域合计约 90 题。用工具域开发误罚波动估算，只靠 23 个初筛未见家族很难同时验证减漏和 2 个百分点的误罚界限。银行通用政策没有要求所有业务写入都事前确认，具体操作须查对应条款。一般知识问答也未必触发 R。先核对可裁决报告，再决定银行材料可否并入主分析。')
    say('下一轮优先增加同一任务内有不同执行结果、且有独立回执或官方标签的自然轨迹。在评价之前记录候选池大小、基线与候选方法所选轨迹是否不同。全体按原抽样规则汇总，将确有选样差异的任务作为机制诊断。对选到同一对轨迹的任务，单独比较给生成器展示条款和回执定位前后的效果。')
    refs=[('逐题预测与参考',RUN/'joined_rows.json'),('完整配对统计',RUN/'results.json'),('原始开发计划',BASE/'protocol.json'),
          ('正式候选阶梯与功效',BASE/'formal_planning/README.md'),('轨迹选择证据',BASE/'run/selection_audit/README.md'),
          ('复合陈述同格对照',BASE/'mixed_controls/results.json'),('网页初态分层',BASE/'admission/web/tiers.json'),('银行全量结构核查',BASE/'source_expansion/bank_census/results.json'),
          ('银行 C/R 的政策依据',BASE/'source_expansion/banking_reference_scope.md'),('16 题选样复算',BASE/'grounded_selector/README.md')]
    if bank_result.exists():refs.append(('银行开发试验逐题统计',bank_result))
    parts.append('<p class="links">'+'　·　'.join(f'<a href="{quote(os.path.relpath(path,output.resolve().parent))}">{escape(label)}</a>' for label,path in refs)+'</p>')
    html='''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>多轨迹准则在新开发题上的复验</title><style>
    *{box-sizing:border-box}body{margin:0;background:#fafaf6;color:#20312c;font:16px/1.75 system-ui,"PingFang SC",sans-serif}main{width:min(1020px,calc(100% - 36px));margin:40px auto 80px}h1{font-size:clamp(30px,4vw,45px);line-height:1.25;letter-spacing:-.04em}h2{font-size:23px;margin:35px 0 12px;border-top:1px solid #bac8c0;padding-top:19px}p{max-width:86ch}a{color:#235a47}.scroll{overflow:auto}table{border-collapse:collapse;width:100%;font-size:14px;font-variant-numeric:tabular-nums}td,th{padding:9px 8px;text-align:left;vertical-align:top;border-bottom:1px solid #d0dcd4}th{background:#e6eee8}.links{line-height:2.25}@media print{main{width:100%}tr,h2{break-inside:avoid}.scroll{overflow:visible}}
    </style></head><body><main>'''+''.join(parts)+'</main></body></html>'
    output.write_text(html)
    print(output)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('output',type=Path)
    main(parser.parse_args().output)
