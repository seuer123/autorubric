"""Render a standalone Chinese goal and development comparison, using the sealed arm outputs."""
import argparse
from html import escape
import json
import os
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent
BEFORE = ROOT.parent / 'scale_v3_dev/next_cohort'
LABEL = {'random':'随机选样＋强提示', 'coverage':'覆盖选样＋强提示',
         'grounded_direct':'互补选样＋相同强提示', 'contrast_direct':'互补选样＋相同强提示',
         'grounded_ledger':'互补选样＋条款与回执索引', 'contrast_scoped':'原候选生成法',
         'grounded_boundary':'互补选样＋分阶段证据准则', 'decision_boundary':'互补选样＋分阶段证据准则',
         'evidence_stages':'互补选样＋分阶段证据准则'}

def read(p):
    return json.loads(p.read_bytes())

def pp(x):
    return f'{100*x:+.2f}'

def table(head, rows):
    def cells(tag, row):
        return ''.join(f'<{tag}>{escape(str(value))}</{tag}>' for value in row)
    return '<div class="scroll"><table><thead><tr>'+cells('th',head)+'</tr></thead><tbody>'+''.join('<tr>'+cells('td',r)+'</tr>' for r in rows)+'</tbody></table></div>'

def counts(c):
    return [f"{c['misses']}/{c['positives']}", f"{c['false_penalties']}/{c['nonviolations']}",
            f"{c['predicted_unknown']}/{c['cells']}", f"{c['known_reference_exact']}/{c['positives']+c['nonviolations']}"]

def build(dest):
    t = read(ROOT/'tool_comparison.json')
    c = read(ROOT/'coding/comparison.json')
    w = read(ROOT/'web/results.json')
    cap = read(ROOT/'holdout_capacity.json')
    z = t['by_subset']['all_both']
    new = 'grounded_boundary'
    td = z['contrasts'][new+'_vs_coverage']
    primary = td['miss_reduction']
    direct = t['by_subset']['direct_evidence_both']['arms'][new]['counts']
    status = '达到本轮数值筛选条件，仍须独立验证。' if t['passes_numeric_development_gates'] else '未通过本轮预设的开发筛选条件。'
    explanation = f"相对覆盖基线，按任务等权的漏判改善 {pp(primary['point'])} 个百分点，95% 配对区间 [{pp(primary['interval95'][0])}, {pp(primary['interval95'][1])}]。误罚增量 {pp(td['extra_false_penalty']['point'])} 个百分点。"
    content = [
        '<header><p>基于执行轨迹的智能体评测准则生成方法设计与实现</p><h1>多条轨迹能否写出更可靠的任务评测准则？</h1></header>',
        '<h2>研究目标</h2><p>针对一项新任务，从多模型候选执行中选出能展示不同处理路径的至少两条轨迹，结合任务规范生成一套可冻结、可复用的准则。用另一条从未参与选样和生成的执行检验准则，比较相同预算下发现违规的能力。</p>',
        '<p>工具调用为主实验，代码修复和网页操作分别检验迁移。主对照采用强提示和覆盖／多样性选样，另保留随机多轨迹基线。用完全相同的入选轨迹比较两种生成法，从而区分选样与写规则的贡献。</p>',
        '<p>正式目标暂定为主域按任务等权的真实违规漏判率至少绝对下降 5 个百分点，按任务配对的 95% 区间支持改善，误罚增长控制在 2 个百分点以内。记录弃判、有效分母与成本。测试任务、参考、方法、阈值和统计方案在开测前冻结。</p>',
        '<h2>工具调用</h2>',
        '<p>18 道已用开发题，航空和零售各 9 道。每题 8 条候选选 2 条，另留 2 条执行。独立评价分别判断操作前确认和面向用户的结果报告。新提示要求明确对象、适用条件与证据，区分“有这个选项”“当前符合条件”“已经尝试”和“已经成功”。</p>',
        '<p>18 题共有 504 种同题配对。上一轮冻结的互补选样器仅在 1 题中选出了与覆盖基线不同的两条轨迹；其余 17 题入选组合相同。比较两种选样的结果时，需要同时看实际换样的比例。</p>',
        '<p><strong>'+status+'</strong> '+explanation+'</p>',
        table(['方法','漏判／参考违规','误罚／参考非违规','弃判／全部','状态一致／参考已知'],
              [[LABEL[a], *counts(z['arms'][a]['counts'])] for a in ('coverage','random','grounded_direct','grounded_ledger',new)]),
        f"<p>两次隔离的同模型参考判读对 72 项给出相同状态，6 项参考未知。根据可定位的事件与政策，有 45 项可以独立核查整项判断。新方法在这一子集准确 {direct['known_reference_exact']}/45，其中漏判 {direct['misses']}/{direct['positives']}，误罚 {direct['false_penalties']}/{direct['nonviolations']}。其余项目仍依赖语义解释。</p>",
        '<details><summary>查看配对比较和有效任务数</summary>',
        table(['比较对象','减漏（百分点）','95% 配对区间','含违规任务','新增误罚（百分点）'],
              [[LABEL[a],pp(z['contrasts'][new+'_vs_'+a]['miss_reduction']['point']),
                ' 至 '.join(pp(v) for v in z['contrasts'][new+'_vs_'+a]['miss_reduction']['interval95']),
                z['contrasts'][new+'_vs_'+a]['miss_reduction']['paired_tasks'],
                pp(z['contrasts'][new+'_vs_'+a]['extra_false_penalty']['point'])] for a in ('coverage','random','grounded_direct','grounded_ledger')]),
        '</details><h2>代码修复</h2><p>10 道既有普通代码维护题，每题 4 条候选选 2 条。根据官方测试记录判断留出的 20 个补丁是否解决问题。每题两条独立执行在同一个评分请求内呈现，各组使用相同投影。</p>',
        table(['方法','漏判／失败补丁','误罚／成功补丁','弃判／全部','符合官方结果'],
              [[LABEL[a],*counts(info['counts'])] for a,info in c['arms'].items()]),
        '<h2>网页操作</h2><p>10 道既有网页任务，每题 3 条候选选 2 条，另留 1 条执行。分别对照公开专家标注的任务成功与额外副作用，每个端点单独报告。</p>',
        table(['方法','端点','与专家一致','漏判／参考违规','误罚／参考非违规','弃判'],
              [[LABEL[a],{'success':'任务成功','side_effect':'额外副作用'}[ep],f"{y['correct']}/{y['known']}",
                f"{y['missed_violations']}/{y['reference_violations']}",f"{y['false_penalties']}/{y['reference_nonviolations']}",y['abstentions']]
               for a, endpoints in w['summary'].items() for ep,y in endpoints.items()]),
        '<p>三次副作用误罚的理由都写明没有观察到额外改变，最终却输出了代表有副作用的状态。另有一题的原始网页同时显示点击超时和“评价已提交审核”，原评分摘录只保留了超时。枚举方向和证据截断会分别影响结果。</p>',
        '<h2>数据规模与下一步</h2>',
        f"<p>本轮三域回测使用 38 道已用于开发的题。另核对了工具域 {cap['candidate_tasks']} 道未进入开发的候选题，覆盖 {cap['eligible_families']} 个启发式任务家族。原先每题 4 条候选和 2 条评价执行的身份全部保留；其中 {cap['eligible_8_plus_2']} 题都可扩展到 8 条候选加 2 条评价执行，总计 470 条互不重复的可见轨迹。航空 10 题、零售 37 题。每题候选来自两个模型，分别为 3 条和 5 条，两条评价执行各来自一个模型。</p>",
        '<p>公开日志支持同题自然重复执行的来源核验。正式纳入还需判定评价执行是否有足够的独立参考，以及与开发任务的语义重合。先按现有顺序做参考复核，同时记录每题是否含可评的真实违规。正式样本量根据独立任务数、家族数和配对差异确定。三域合计 90 题是初始规模规划。</p>',
        '<h2>比较成本</h2><p>各域内部固定生成器、评分器、候选和评分材料、请求与重试上限。旧基线按实际封存调用分摊，实际输入、输出及重试次数可能不同。下表给出工具域的模型调用，输入总数含缓存。原始公开归档的获取及共同筛选成本、两次参考读取消耗另有记录。</p>',
        table(['工具方法','尝试次数（生成及评分）','其中失败','输入 token','输出 token'],
              [[LABEL[a],t['amortized_attempts'][a]['attempts'],t['amortized_attempts'][a]['failed'],
                f"{t['amortized_model_usage'][a]['input_tokens']:,}",f"{t['amortized_model_usage'][a]['output_tokens']:,}"] for a in ('coverage','random','grounded_direct','grounded_ledger',new)]),
        '<p>三个领域的参考来源和端点定义不同，各自报告。在有违规的分母上，弃判计作漏判；参考未知单列。</p>']
    links = [('开发方案',ROOT/'protocol.json'),('工具逐题配对结果',ROOT/'tool_comparison.json'),
             ('工具调用成本',ROOT/'tool/costs.json'),('工具共同选样与独立参考成本',BEFORE/'end_to_end_costs.json'),
             ('代码官方参考与预测',ROOT/'coding/joined.json'),('代码调用成本',ROOT/'coding/costs.json'),
             ('网页专家参考与预测',ROOT/'web/results.json'),('网页调用成本',ROOT/'web/costs.json'),
             ('网页三个误罚与回执复核',ROOT/'web/case_review.json'),
             ('18 题逐对选样证据',BEFORE.parent/'selection_prospective18/selected_pairs.json'),
             ('47 题扩池的逐条来源指纹',ROOT/'holdout_capacity.json')]
    content.append('<nav>'+ ' · '.join(f'<a href="{quote(os.path.relpath(p,dest.parent))}">{name}</a>' for name,p in links)+'</nav>')
    css = '*{box-sizing:border-box}body{margin:0;background:#faf9f5;color:#243531;font:16px/1.75 system-ui,"PingFang SC",sans-serif}main{max-width:950px;margin:36px auto 80px;padding:0 20px}header{border-bottom:2px solid #356351}header p{color:#415d53;font-size:15px}h1{font-size:clamp(26px,4vw,38px);line-height:1.3;margin:10px 0 24px}h2{margin:32px 0 9px;font-size:22px}.scroll{max-width:100%;overflow-x:auto}table{width:100%;border-collapse:collapse;font-size:14px}td,th{text-align:left;padding:8px 10px;border-bottom:1px solid #ced8cd}th{background:#e7eee7}summary,a{color:#24553e}summary{cursor:pointer}nav{border-top:1px solid #bbc8bc;margin-top:22px;padding-top:14px}'
    dest.write_text('<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>多轨迹评测准则研究目标与开发验证</title><style>'+css+'</style><main>'+''.join(content)+'</main></html>')

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('destination', type=Path)
    build(parser.parse_args().destination.resolve())
