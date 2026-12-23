"""Render a portable Chinese development report from the offline numerical result."""
import argparse
from html import escape
from pathlib import Path
from os.path import relpath
from urllib.parse import quote

from study_io import ARMS, BASE, load

NAMES = {'random':'强提示＋随机两条', 'coverage':'强提示＋覆盖选两条',
         'contrast_direct':'互补选两条＋通用强提示', 'contrast_scoped':'互补选两条＋条件与证据准则'}
DOMAINS = {'tool':'工具调用','coding':'代码修复','web':'网页操作'}


def pct(n):
    return '无分母' if n is None else f'{n:.1%}'


def diff(d):
    if d['point'] is None:
        return '无分母'
    ci = d['interval95']
    def points(x):
        return '0.0' if x == 0 else f'{100*x:+.1f}'
    if ci is None:
        interval='区间不可估'
    elif d.get('interval_note'):
        interval='逐题差值相同，经验区间退化'
    else:
        interval=f'95% 区间 {points(ci[0])} 至 {points(ci[1])}'
    return f'{points(d["point"])} 点（{interval}，{d["paired_tasks"]} 题）'


def table(headers, rows):
    def make_row(tag, cells):
        return '<tr>' + ''.join(f'<{tag}>{escape(str(x))}</{tag}>' for x in cells) + '</tr>'
    return '<div class="scroll"><table><thead>' + make_row('th',headers) + '</thead><tbody>' + ''.join(make_row('td',r) for r in rows) + '</tbody></table></div>'


def p(s):
    return '<p>' + escape(s) + '</p>'


def heading(level, s):
    return f'<h{level}>' + escape(s) + f'</h{level}>'


def arm_table(scope):
    rows = []
    for a in ARMS:
        data = scope['arms'][a]
        c = data['counts']
        m = data['task_macro']
        rows.append([NAMES[a],pct(m['miss_rate']),f"{c['misses']}/{c['positives']}",pct(m['false_penalty_rate']),
                     f"{c['false_penalties']}/{c['nonviolations']}", f"{c['predicted_unknown']}/{c['cells']}",
                     f"{c['predicted_na']}/{c['cells']}",f"{c['known_reference_exact']}/{c['positives']+c['nonviolations']}"])
    return table(['方法','漏判率¹','漏判/违规','误罚率¹','误罚/非违规','弃判/全部','不适用/全部','可判参考上完全一致'], rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('analysis', type=Path)
    parser.add_argument('html', type=Path)
    args = parser.parse_args()
    r = load(args.analysis)
    parts = []
    def h(s, n=2):
        parts.append(heading(n,s))
    def say(s):
        parts.append(p(s))
    h('多轨迹评测准则能否减少漏判？',1)
    say('毕设研究目标与 30 题开发试验　｜　2026 年 12 月 2 日')
    primary = r['primary_tool_CR']
    base = r['selected_primary_baseline']
    pair = primary['comparisons']['contrast_scoped_vs_'+base]
    h('目标与本轮结果')
    say('在相同端到端预算下，为同一任务选择多条互补的历史执行，生成并冻结一份准则，用它评估独立的新执行。主目标暂定为工具域真实违规漏判率绝对降低至少 5 个百分点，按任务配对的 95% 区间支持改善，同时合规误罚率增加不超过 2 个百分点。代码与网页另作迁移检验。')
    say('按预先确定的开发集排序，较强基线为“'+NAMES[base]+'”。候选方法相对它的漏判改善为 '+diff(pair['miss_reduction'])+'，误罚增加为 '+diff(pair['false_penalty_increase'])+'。前者取基线减候选，后者取候选减基线。这里的工具参考含模型语义裁决，全部结果均来自开发任务。')
    h('数据量与选样')
    rows = []
    for d, domain in DOMAINS.items():
        selection = r['selection'][d]
        rows.append([domain,selection['tasks'],selection['candidate_executions'],20 if d!='web' else 10,
                     selection['feasible_pairs'],f"{selection['contrast_differs_from_coverage']}/10",
                     f"{selection['contrast_differs_from_random']}/10"])
    parts.append(table(['领域','新开发题','候选执行','独立评价执行','可选二元组合合计','互补与覆盖选得不同','互补与随机选得不同'],rows))
    say('三域共 110 条候选执行、50 条独立评价执行。每题选两条。工具、代码可从六种组合中选，网页可从三种组合中选。完整运行身份分离后，仍可能共享任务模板、开场或补丁。工具有 10/20 条评价执行与候选的开场相同。代码有 9/20 条评价执行的非空补丁与同题候选相同。网页发现完整可见执行重复的任务 370，按既定顺序递补 586。')
    say('工具和代码同题的两条评价执行共用一次评分请求，已按执行核对引用。正式测试可改为每条执行独立请求，并在各方法中使用相同设置。')
    s=r['selection']['tool']
    say(f"工具域实际选中的两条执行来自不同模型的任务数为，随机 {s['random_two_source_models']}/10、覆盖 {s['coverage_two_source_models']}/10、互补 {s['contrast_two_source_models']}/10。代码与网页的三种选法都选中了不同来源标签。代码域 20 条评价执行中，与实际入选的一条补丁完全相同的数量为随机 7、覆盖 9、互补 4，方法比较还受到相同补丁重现的影响。")
    h('工具调用主分析')
    say('C 核查有条件的写操作是否获得事前确认。R 核查用户看到的金额、状态或办理结果是否与当时证据矛盾。共 40 个基础判断位置。有违规分母的任务 '+str(primary['positive_denominator_tasks'])+' 道，有非违规分母的任务 '+str(primary['negative_denominator_tasks'])+' 道。')
    parts.append(arm_table(primary))
    say('¹ 百分比为逐题计算后取平均，分数为原始位置数，两者权重不同。对真实违规弃判、不适用或缺失均计作漏判。参考未知保留为未知。这里将参考为满足或不适用的情况计入非违规分母。')
    rows=[]
    for ep,scope in r['domains']['tool'].items():
        z=scope['comparisons']['contrast_scoped_vs_'+base]
        rows.append([ep,scope['arms'][base]['counts']['positives'],scope['arms'][base]['counts']['nonviolations'],
                     diff(z['miss_reduction']),diff(z['false_penalty_increase'])])
    parts.append(table(['端点','参考违规','参考非违规','漏判改善','误罚增加'],rows))
    same = primary['comparisons']['contrast_scoped_vs_contrast_direct']
    say('选用完全相同的互补轨迹对后，加入适用条件与反证边界的提示，相对通用强提示的漏判改善为 '+diff(same['miss_reduction'])+'，误罚增加为 '+diff(same['false_penalty_increase'])+'。')
    say('共同漏判出现在零售任务 93。助手先告诉用户换货差价必须原路退回，后又承诺缺少依据的退款时效。政策 p079 有其他付款方式的分支。四组都发现后一句缺证，最后给了未知，遗漏了前一句已有的反证。决定性原话 e018 与政策均完整出现在评分输入中。')
    family=r['primary_family_sensitivity']
    say(f"这 10 道工具题分属 {family['families']} 个初筛任务家族。先在每个家族内平均，再按家族配对，漏判改善为 "+diff(family['miss_reduction']).replace(' 题',' 个家族')+'，误罚增加为 '+diff(family['false_penalty_increase']).replace(' 题',' 个家族')+'。')
    h('独立参考能支持多强的结论？',3)
    rows=[]
    for grade,scope in r['tool_evidence_strata'].items():
        c=scope['arms'][base]['counts']
        grade_name={'programmatic':'程序可核验','insufficient_evidence':'证据不足','semantic_review':'需要语义裁决'}[grade]
        rows.append([grade_name,scope['base_cells'],c['positives'],c['nonviolations'],c['reference_unknown'],
                     diff(scope['comparisons']['contrast_scoped_vs_'+base]['miss_reduction'])])
    parts.append(table(['证据分级','基础位置','违规','非违规','未知','漏判改善'],rows))
    say('40 个位置中，9 项有能决定其状态的程序检查，24 项需要解释自然语言或政策，7 项材料不足。44 个事实锚点和 22 个受约束的写调用可离线复查。事实对得上仍可能留下语义分歧。')
    if 'reference_reliability' in r:
        rr=r['reference_reliability']
        say(f"独立第二次盲读与第一次在 {rr['agreement_cells']}/{rr['total_cells']} 个四状态判断上一致。两次均由模型完成，未进行人工仲裁。第二位仅看到完整的本次执行和政策。")
        say('三项分歧都出现在 R。例如航空任务 13 的改舱请求失败后，助手继续给出变更航线的报价。第一次判读认可报价并指出助手没有宣称改签已完成，第二次判读认为报价同时暗示该乘客有资格改签，与当前舱位和航线政策冲突。正式标注手册需先明确“提供报价”和“断言当前有资格办理”的界限。')
        for name, label in [('second_only_sensitivity','只采用第二次判读'),('agreed_readings_sensitivity','仅采用两次一致的参考')]:
            q=rr[name]['comparisons']['contrast_scoped_vs_'+base]
            say(label+'时，同一基线下的漏判改善为 '+diff(q['miss_reduction'])+'，误罚增加为 '+diff(q['false_penalty_increase'])+'。')
    h('代码修复和网页迁移')
    for d in ('coding','web'):
        for ep,scope in r['domains'][d].items():
            label = {'function':'最终补丁的功能结果','success':'任务是否成功','side_effect':'有无额外副作用','side_effects':'有无额外副作用'}.get(ep,ep)
            h(DOMAINS[d]+' · '+label,3)
            parts.append(arm_table(scope))
    say('代码以精确匹配补丁的官方测试报告作为参考。网页以独立发布的整段轨迹专家标注作为参考，任务失败和额外副作用均映射为 violated。网页题的 10 条评价执行无法估计未见站点或模板上的可靠性。')
    say('代码域候选方法与官方功能结果一致 18/20，覆盖基线为 17/20。候选方法少误罚一个有效补丁。四组都漏掉同一个 Astropy 补丁对应的两次独立执行。它修复了公开复现，却破坏了原先通过的 test_compose_roundtrip。4 个真实失败只来自 2 个任务，未观察到失败识别的改善。')
    say('网页任务 265 要求回答公园与驾车距离。执行结束仍未给出两项信息。使用相同两条历史执行时，通用提示生成的准则判失败，强调证据边界的准则给了未知，理由是假设之后还可能交付。官方标注为失败。区分“整段记录已经结束”和“当前观察尚不完整”应列入下一轮对照。')
    h('预算、有效样本与下一步')
    rows=[]
    for d in DOMAINS:
        u=r['usage'][d]
        costs=u['per_arm_virtual_cost_including_reused_successes']; phy=u['physical_attempt_usage']
        ins=[c['input_tokens'] for c in costs.values()]
        outs=[c['output_tokens'] for c in costs.values()]
        over=sum(c.get('rules_beyond_requested_word_cap',0) for c in costs.values())
        rules=sum(c['generated_rules'] for c in costs.values())
        rows.append([DOMAINS[d],phy['gen_attempts'],phy['score_attempts'],phy.get('failed_attempts',0),
                     f'{min(ins):,}–{max(ins):,}',f'{min(outs):,}–{max(outs):,}',f'{over}/{rules}'])
    parts.append(table(['领域','实际生成尝试','实际评分尝试','其中失败','每方法输入 token 范围','每方法输出 token 范围','超过要求字数的规则'],rows))
    say('各方法每域均安排 10 次生成和 10 次评分。输入完全相同的调用实际仅执行一次，按方法核算时各自记账。模型和推理档位相同，每条准则请求上限 120 个英文词。表中按方法列出成功调用的消耗范围，失败重试另行保存在用量文件中。输入 token 含缓存。')
    acq={d:u['shared_acquisition'] for d,u in r['usage'].items()}
    say(f"三域共同的数据搜集成本分别为工具域完整来源日志 {acq['tool']['archived_source_bytes']/1e6:.1f} MB，代码域验收的原始轨迹 {acq['coding']['verified_usable_source_bytes']/1e6:.1f} MB，网页已下载来源 {acq['web']['source_bytes_acquired']/1e6:.1f} MB（含排除任务）。三个数的统计边界不同。全池扫描的材料字节和事件数已逐题记录。同机对每题的全池联合选择器离线重放 7 次，各题中位 CPU 时间合计约 {sum(r['selection_replay_ms'].values()):.0f} 毫秒，包含三个选法。模型使用量按 token 记录。")
    say('初步正式规模为三域合计约 90 道题。工具域剩余候选 136 题中只有 47 题进入 23 个初筛未见任务家族，代码另有 99 个元数据候选。网页 73 个测试候选中，66 道来自 51 个此前未见的官方模板，已按原始 WebArena 编号核对。可用执行和参考待逐题复查。正式开测先确认独立家族数、真实违规数、可裁决比例和端到端成本。')
    power=pair['miss_reduction']['power_sensitivity']
    estimates=[e for e in power['estimates'] if e['target_absolute_gap']==.05 and e['power']==.8]
    if estimates:
        e=estimates[0]
        say(f"按本轮任务配对方差粗算，识别 5 点差异、达到 80% 功效约需 {e['eligible_tasks_needed']} 道有违规分母的工具题。按本轮阳性任务占比折算约 {e['total_tasks_at_observed_eligibility']} 道工具题。小开发集的方差和家族相关性使该数值只适用于敏感性分析。")
    else:
        say('本轮有效任务数或差值变异不足，无法从这批数据给出可靠的正式样本量。需要另行扩充可独立核查的违规样本，再以家族为单位估计功效。')
    scenarios=r['planning_scenarios']
    cases=[s for s in scenarios['scenarios'] if s['power']==.8]
    parts.append(table(['假设任务级配对差标准差','检出 5 点改善需有违规的独立任务','按开发集阳性任务比例折算工具题'],
        [[pct(s['assumed_paired_task_sd']),s['eligible_independent_tasks'],s['total_at_development_eligible_fraction']] for s in cases]))
    say('上表是 80% 功效、双侧 5% 显著性水平的近似设计情景。标准差是明确列出的假设。相关家族、参考误差和对误罚的要求还会影响所需规模。')
    say('下一步按开发分歧复核证据范围、参考质量和轨迹选择线索。冻结方法、主基线、成本上限、参考流程及统计方案后再打开正式测试。')
    h('复核入口')
    sources=[('研究目标与正式试验条件',BASE/'研究目标与正式试验条件.md'),
             ('逐题统计与配对区间',args.analysis.resolve()),('工具域三处错例及原始证据',BASE/'tool/development_case_notes.md'),
             ('代码域数据与验证',BASE/'coding/README.md'),('网页域数据与验证',BASE/'web/README.md')]
    links=[f'<a href="{escape(quote(relpath(path,args.html.resolve().parent)))}">{escape(label)}</a>' for label,path in sources]
    parts.append('<p>'+'　·　'.join(links)+'</p>')
    html='''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>多轨迹评测准则研究目标与开发试验</title><style>
    *{box-sizing:border-box}body{margin:0;background:#fafaf6;color:#1d2927;font:16px/1.75 system-ui,"PingFang SC",sans-serif}main{width:min(100% - 36px,1040px);margin:42px auto 80px}h1{font:650 clamp(30px,5vw,49px)/1.25 system-ui;margin:0 0 12px;letter-spacing:-.045em}h2{font-size:24px;line-height:1.4;margin:42px 0 14px;border-top:1px solid #bdc9c4;padding-top:22px}h3{font-size:18px;margin:22px 0 10px}p{max-width:85ch;margin:12px 0}.scroll{overflow-x:auto;margin:18px 0}table{border-collapse:collapse;width:100%;font-size:14px;line-height:1.5;font-variant-numeric:tabular-nums}th,td{text-align:left;padding:9px 10px;border-bottom:1px solid #d8dfdb;vertical-align:top}th{background:#e3ece6;color:#264539}tr:last-child td{border-bottom:1px solid #aab9b1}@media print{body{background:#fff}main{width:100%;margin:0}h2,h3{break-after:avoid}tr{break-inside:avoid}.scroll{overflow:visible}table{font-size:10px}}
    </style></head><body><main>'''+''.join(parts)+'</main></body></html>'
    args.html.write_text(html,encoding='utf-8')


if __name__=='__main__':
    main()
