"""Render the complete held-out tool result with fixed denominators and technical sensitivity."""
from html import escape
import json
import os
from pathlib import Path
import sys
from urllib.parse import quote

HERE=Path(__file__).resolve().parent
NAMES={'coverage':'覆盖选样＋强提示','random':'随机选样＋强提示','route_direct':'路径选样＋相同强提示','route_evidence':'同一对轨迹＋证据索引'}

def read(p):
    return json.loads(p.read_bytes())

def val(x):
    return '无法估计' if x is None else f'{100*x:+.2f}'

def ci(xs):
    return ' 至 '.join(val(x) for x in xs) if xs else '无法估计'

def table(headers, rows):
    line=lambda row,t:'<tr>'+''.join('<'+t+'>'+escape(str(v))+'</'+t+'>' for v in row)+'</tr>'
    return '<div class="scroll"><table><thead>'+line(headers,'th')+'</thead><tbody>'+''.join(line(r,'td') for r in rows)+'</tbody></table></div>'

def build(path):
    z=read(HERE/'analysis.json')
    combined=z['analyses']['consensus']
    extra=read(HERE/'missing_sensitivity.json')
    costs=read(HERE/'study/costs.json')
    source=read(HERE/'study/source_processing.json')
    raw=read(HERE/'reference/study/costs.json')
    sels=read(HERE/'study/selection.json')
    audits=read(HERE/'audit_comparison.json')
    votes=audits['binary_direction_on_determinate_discordance']
    different=sum(set(v['coverage'])!=set(v['route_direct']) for v in sels.values())
    indexed=sum(bool(v['route']['selected_score'][0]) for v in sels.values())
    scopes=('consensus','C','R','airline','retail','applicable_only','reader_first','reader_second','no_applicable_event')
    scope_names=('主参考全部','C · 写入前确认','R · 对外报告','航空任务','零售任务','已知且适用的格','第一读者','第二读者','结构可定的无适用操作或报告')
    d=combined['contrasts']['route_evidence_vs_coverage'];miss=d['miss_reduction'];harm=d['extra_false_penalty']
    u=z['primary_uncertainty']
    upper=u['extra_false_penalty']['task'].get('zero_discordance_exact_upper_probability',u['extra_false_penalty']['task']['upper_one_sided95'])
    s=combined['arms']['route_evidence']['counts']
    verdict='正式主比较达到预注册的数值门槛' if z['joint_numeric_pass'] else '正式主比较未达到预注册的数值门槛'
    body=['<header><p>多轨迹评测准则 · 工具域留出检验</p><h1>'+verdict+'</h1></header>',
          f"<p>在开发阶段未使用的 47 道任务上，用两条入选执行生成规则，再在另两条执行上评分。与覆盖选样加强提示相比，候选方法的任务平均减漏为 <strong>{val(miss['point'])} 个百分点</strong>，双侧 95% 配对区间为 {ci(u['miss_reduction']['task']['interval95'])}。合规误罚增量为 <strong>{val(harm['point'])} 个百分点</strong>，单侧 95% 上界为 {val(upper)}。</p>",
          '<p>主目标要求漏判至少下降 5 个百分点、配对区间支持改善，且误罚增量的单侧 95% 上界不高于 2 个百分点。所有计划岗位均计入统计，技术缺失的影响另附上下界。</p>',
          '<h2>47 道工具任务的四组结果</h2>',
          table(['方法','漏判／参考违规','误罚／参考非违规','弃判／188','技术缺失／188','任务平均漏判率','任务平均误罚率'],
                [[NAMES[a],f"{v['counts']['misses']}/{v['counts']['positives']}",f"{v['counts']['false_penalties']}/{v['counts']['nonviolations']}",
                  v['counts']['predicted_unknown'],v['counts']['predicted_missing'],
                  f"{(v['task_macro']['miss_rate'] or 0)*100:.2f}%" if v['task_macro']['miss_rate'] is not None else '无法估计',
                  f"{(v['task_macro']['false_penalty_rate'] or 0)*100:.2f}%" if v['task_macro']['false_penalty_rate'] is not None else '无法估计']
                  for a,v in combined['arms'].items()]),
          f"<p>188 个任务－执行－端点组合中，参考确认违规 {s['positives']} 项，参考非违规 {s['nonviolations']} 项，参考未知 {s['reference_unknown']} 项。主减漏分母包含 {miss['paired_tasks']} 道题，误罚分母包含 {harm['paired_tasks']} 道题。表中计数按端点合计，百分比按有对应分母的任务等权。</p>",
          '<h2>换选轨迹与改写准则分别贡献多少</h2>',
          f'<p>新选样器在 {different}/47 道题中换了入选轨迹，{indexed}/47 道题产生了可以交给生成器核对的路径差异。索引列出的是待验证的历史线索，不能据此直接认定两条轨迹形成有效反例。</p>',
          table(['配对比较','减漏（百分点）','两侧 95% 区间','误罚增量（百分点）'],
                [[NAMES[a]+' 相对 '+NAMES[b],val(v['miss_reduction']['point']),
                  ci(u['miss_reduction']['task']['interval95'] if name=='route_evidence_vs_coverage' else v['miss_reduction']['interval95']),
                  val(v['extra_false_penalty']['point'])]
                 for name,v in combined['contrasts'].items() for a,b in [name.split('_vs_')]]),
          '<p>每题的 8 条候选来自两种历史模型，对两条独立评价执行分别评分。二者从未参与选样。普通提示与索引提示使用同一对轨迹；证据索引只提供历史事件位置，并要求生成器核实对象、规范和实际发生的路径。</p>',
          '<h2>参考质量与技术缺失</h2>',
          f"<p>两名读者为同一谱系模型的隔离会话，分歧由第三个隔离会话复核。输入只包含政策和一条完整的公开执行记录，读者须提供可回到原文的政策和事件证据。按 23 个任务家族重采样，减漏区间为 {ci(u['miss_reduction']['family']['interval95'])} 个百分点。跨家族结论受现有 23 个家族的覆盖限制。</p>",
          f"<p>在固定已知参考的条件下，把缺失预测分别按可能的最好及最坏状态补齐，主比较的减漏可取 {ci(extra['bounds']['miss']['range_on_fixed_known_reference'])} 个百分点，新增误罚可取 {ci(extra['bounds']['false']['range_on_fixed_known_reference'])} 个百分点。有 {extra['fully_paired_tasks']} 道题的两个主方法均返回了全部四项判断。</p>",
          f"<p>盲审覆盖全部 {audits['number_discordant']} 项二元分歧及 4 项对照。独立解释者用可复算的政策条款、金额和回执确定了其中 16 项。在可定的分歧里，只有覆盖基线判出真实违规的有 {votes.get('coverage_alone_caught_violation',0)} 项，只有候选方法判出的有 {votes.get('candidate_alone_caught_violation',0)} 项；两组各独自误罚 {votes.get('coverage_alone_penalized_nonviolation',0)}、{votes.get('candidate_alone_penalized_nonviolation',0)} 项。这批材料专门抽取分歧，其比例不能当作总体准确率。</p>",
          '<details><summary>按端点、业务和参考读者查看</summary>',
          table(['范围','判断格数','任务数','减漏（百分点）','误罚增量（百分点）'],
                [[label,v['cells'],v['tasks'],val(k['miss_reduction']['point']),val(k['extra_false_penalty']['point'])]
                 for name,label in zip(scopes,scope_names) if name in z['analyses'] for v in [z['analyses'][name]] for k in [v['contrasts']['route_evidence_vs_coverage']]]),
          '</details><h2>预算和复算</h2>',
          '<p>每题每组最多一次生成、每条独立执行最多一次评分，每个物理请求最多两次尝试。池大小、请求字节、运行时长及准则词数使用相同上限。失败尝试和未知用量保留在账本里。表中输入 token 含缓存，金额未估算。</p>']
    rows=[]
    for a in [*NAMES,'physical_union']:
        phases=[costs[p][a] for p in ('gen','score')]
        rows.append(['物理并集（去重）' if a=='physical_union' else NAMES[a],
            sum(x['counts'].get('attempts',0) for x in phases),sum(x['counts'].get('failed_attempts',0) for x in phases),
            sum(x['counts'].get('attempts_without_usage',0) for x in phases),
            f"{sum(x['observed_usage_sum'].get('input_tokens',0) for x in phases):,}",
            f"{sum(x['observed_usage_sum'].get('output_tokens',0) for x in phases):,}"])
    body.append(table(['组别','尝试','失败','无用量回执','计量输入','计量输出'],rows))
    body.append(f"<p>共同来源包含 {source['distinct_archives']} 个本地公开归档，去重 {source['distinct_cached_source_bytes']:,} 字节。独立参考读者共作 {sum(v['attempts'] for v in raw.values())} 次尝试，单独计费。</p>")
    links=[('研究计划',HERE.parent/'protocol.json'),('正式锁',HERE.parent/'design.lock.json'),('样本量计算',HERE.parent/'sample_design.json'),
           ('全体配对结果',HERE/'analysis.json'),('固定缺失界与独立证据',HERE/'missing_sensitivity.json'),('四组预测',HERE/'study/predictions.json'),
           ('参考逐项结论',HERE/'reference/study/labels.json'),('模型与选样成本',HERE/'study/costs.json'),('公开归档的取用成本',HERE/'study/source_processing.json')]
    links.extend([('21 项盲审与主结果对照',HERE/'audit_comparison.json'),('分歧项的可复算来源审阅',HERE/'case_review/source_reading/extension/all21.json')])
    body.append('<nav>'+' · '.join(f'<a href="{quote(os.path.relpath(p,path.parent))}">{n}</a>' for n,p in links)+'</nav>')
    css='*{box-sizing:border-box}body{margin:0;background:#fafaf5;color:#263730;font:16px/1.75 system-ui,"PingFang SC",sans-serif}main{max-width:1020px;margin:36px auto 76px;padding:0 22px}header{border-bottom:2px solid #477052}header p{color:#465f4b;font-size:15px}h1{font-size:clamp(26px,4vw,39px);line-height:1.28}h2{font-size:22px;margin:32px 0 12px}.scroll{overflow-x:auto;max-width:100%}table{border-collapse:collapse;width:100%;font-size:14px}td,th{text-align:left;padding:8px;border-bottom:1px solid #ccd8cf}th{background:#e8eee7}a,summary{color:#225b39}nav{border-top:1px solid #c5cfc4;margin-top:26px;padding-top:12px}'
    path.write_text('<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>正式工具域比较</title><style>'+css+'</style><main>'+''.join(body)+'</main></html>')

if __name__=='__main__':build(Path(sys.argv[1]).resolve())
