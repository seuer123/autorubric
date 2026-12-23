import datetime
import html
from pathlib import Path
from zoneinfo import ZoneInfo

source = Path('/Users/wangxiangyuan/Desktop/毕设')
target = Path('outputs/毕设进展与阶段性结论.html')
phases = [["10 月 10 日","提出选题","从自动生成评测准则和评测器可靠性出发，讨论怎样判断智能体的执行过程，以及评分结果是否可信。"],["10 月 16—19 日","明确评测对象和方法","调研、汇报和研究方案把重点收窄到工具调用任务。先用同一任务的多模型轨迹生成准则，冻结准则后评价独立新轨迹，分别判断任务结果、过程合规和报告真实性。"],["10 月 28—29 日","通过开题","开题评审表记载 10 月 28 日通过评审，文件创建于 29 日。七章提纲和开题稿提出在预算内选择同一要求的正反实例及不同合法做法。评审要求基于已有数据集分析，并在论文中交代工具需求、设计实现与测试。"],["11 月 3 日","τ-bench 首轮复盘","航空和零售共 12 个任务、144 条轨迹。原定 8 个测试任务完成 7 个，得到 63 套冻结准则和 504/576 个有效评分位置，其中 280 个为缓存读取。模型参考完成 60/80，尚无完整方法排名。"],["11 月 4 日","Coding 对照与中文演示","从 SWE-bench 公开记录整理 10 个任务、80 条轨迹。在 Django 和 SymPy 的 6 个测试任务上，以 24 条轨迹生成准则，另用 24 条评价，形成 36 套冻结准则和 860 个逐项判断。另用 ACEBench 中文案例展示证据与判定。"]]
findings = [["关系表示","在 4 个开发任务的 64 种轨迹子集检查中，原方法的“正反覆盖”和“合法替代覆盖”均可由简单覆盖计算复现。原设计没有为这两项目标提供新增信息。"],["完整过程","任务规范与源码强提示的一致率为 85.4%，加入最终补丁为 86.1%，再加入完整过程为 85.4%。完整过程相对补丁低 0.7 个百分点，按 6 个任务重抽样的描述区间为 −2.1 至 0.0 个百分点。参考来自独立模型。"],["候选筛选","36 个候选组均只生成一个候选，筛选程序实际只做校验和编译。评分差异不能归因于在多个候选中作选择。"],["中文案例","点披萨并记录花费的案例包含 5 次固定编排的本地工具执行和 1 个遮蔽日志的观察变体。它展示了如何区分金额写错、操作漏做、工具失败却宣称成功、证据不足；4 条展示准则为专门编写。"]]
phases.append(["11 月 17 日", "两类任务的受控复验", "在既有 4 个工具调用、4 个代码修复开发任务上，32 条轨迹用于生成和检查，另 32 条用于评价。五种方法共享 76 项待评要求，产生 40 套准则。网页操作任务在本轮完成数据源调研。"])
findings[1][0] = "11 月 4 日 · 完整轨迹对照"
findings[2][0] = "11 月 4 日 · 单候选限制"
findings.insert(0, ["11 月 17 日 · 程序确实作出了选择", "原准则和修订版之间有 32 项真正不同的条件，程序接受了其中 4 项修订。同样看到规则、候选与反馈的强模型，在 8 个开发任务上逐项作出了与程序相同的选择。"])
findings.insert(1, ["11 月 17 日 · 跨两类任务的复验", "强基础对照、完整轨迹、反馈修订、强模型选择、程序筛选五组，在工具调用上一致数均为 153/160（95.6%），在代码修复上均为 136/144（94.4%）。个别任务有得有失。1,520 个方法评分位置对应 304 个基础比较格，参考判断来自独立模型。"])
findings.insert(2, ["11 月 17 日 · 还能验证什么", "共享要求清单使比较集中在如何写准则条件，发现遗漏要求的能力仍未检验。代码任务的 7 个参考违规全部属于基准交付要求，功能判断只有正例。要检验实用性，需要能独立核实的真实功能失败、过程违规或失实报告。"])
summary = "两轮先导之后，11 月 17 日又完成了一轮开发集复验。系统与实验记录能离线核查。程序成功选择了候选，但它与同信息强提示选出相同准则，未提高两类任务的总体模型参考一致率。"
files = sorted((f for f in source.iterdir() if f.is_file() and not f.name.startswith('.')), key=lambda f: f.stat().st_birthtime)
tz = ZoneInfo("Asia/Shanghai")
e = html.escape
phase_html = ''.join(f'<li><time>{e(d)}</time><div><h3>{e(t)}</h3><p>{e(p)}</p></div></li>' for d,t,p in phases)
facts = ''.join(f'<h3>{e(t)}</h3><p>{e(p)}</p>' for t,p in findings)
references = ''.join(f'<li><time>{datetime.datetime.fromtimestamp(f.stat().st_birthtime,tz):%m-%d %H:%M}</time><a href="{e(f.as_uri())}">{e(f.name)}</a></li>' for f in files)
repo = Path("/Users/wangxiangyuan/Desktop/autorubric")
records = [
 ("系统入口和运行说明", "README.md"),
 ("系统页面与功能", "static/index.html"),
 ("历史先导汇总", "experiments/initial_summary_v1.json"),
 ("Coding 对照结果", "experiments/coding_pilot/results.json"),
 ("11 月 17 日复验报告", "docs/revalidation_20261117.md"),
 ("复验任务与分母", "experiments/revalidation_20261117/study_counts.json"),
 ("逐项结果与复算程序", "scripts/summarize_revalidation.py"),
 ("网页任务来源调研", "docs/task_expansion_research_20261117.md")]
links = ''.join(f'<li><span>代码与记录</span><a href="{e((repo/path).as_uri())}">{e(label)}</a></li>' for label,path in records)
target.write_text('''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>毕设进展与阶段性结论</title>
<style>
*{box-sizing:border-box} body{margin:0;background:#f8f7f2;color:#202b27;font:16px/1.75 system-ui,"PingFang SC",sans-serif}main{max-width:940px;margin:auto;padding:48px 6vw 64px}header{border-top:4px solid #215647;padding-top:22px}h1,h2,h3,p{margin:0}h1{font-size:clamp(28px,4vw,40px);line-height:1.3;color:#163f35}h2{font-size:22px;margin:30px 0 12px;border-bottom:1px solid #adbbb4;padding-bottom:6px}h3{font-size:17px;margin:14px 0 2px}header p{margin-top:12px}.scope,time,small{color:#566760;font-variant-numeric:tabular-nums}.scope,small{font-size:14px}ol,ul{list-style:none;margin:0;padding:0}li{display:grid;grid-template-columns:8.5em 1fr;gap:10px;padding:10px 0;border-bottom:1px solid #dce1db}li h3{margin-top:0} time{white-space:nowrap}a{color:#175846;text-underline-offset:3px;overflow-wrap:anywhere}summary{cursor:pointer;font-weight:600;color:#215647}details{margin-top:28px}footer{margin-top:26px} @media(max-width:590px){main{padding:24px 6vw}li{grid-template-columns:1fr;gap:0}h2{margin-top:24px}}
</style><main><header><h1>毕设进展与阶段性结论</h1><p>基于执行轨迹的智能体评测准则生成方法设计与实现</p><p class="scope">13 份毕设文档及 AutoRubric 代码仓库 · 最近一次有记录的实验为 2026 年 11 月 17 日</p></header>'''
+ f'<h2>当前阶段</h2><p>{e(summary)}</p><h2>进展时间线</h2><ol>{phase_html}</ol>'
+ '''<h2>系统与实验核查</h2><p>本地系统提供任务与轨迹浏览、预算选样、准则冻结、独立评分与证据跳转、实验回放和导出。8 个页签展示已归档案例；11 月 17 日的复验另存于报告和 JSON。当前网页关闭了模型调用，部分历史回放依赖未随仓库分发的 SQLite 工作库。</p><p>在代码副本上运行 328 项单元测试，全部通过。中文案例经离线重放与存档一致。用冻结的作业记录重新生成 11 月 17 日的汇总和逐项结果，两份文件均与归档逐字节一致。11 月 4 日 Coding 的结果、评分格与证据审计也能由原始作业逐字节复算；11 月 3 日归档中可定位 63 套准则和 504 条评分记录。核查使用现有作业与本地工具。</p>'''
+ f'<h2>阶段性结论</h2>{facts}'
+ '''<h2>与开题计划的对照</h2><p>原计划 11 月完成可行性验证，12 月开展轨迹选择与初步对照。系统原型、初步对照与一次跨两类任务的开发集复验已有可追溯产出，可支撑论文的设计实现、软件测试与先导实验章节。正式未见任务上的主要效果仍待验证。</p><p>仓库已调研 AgentRewardBench 的 WebArena 网页任务。抽查 4 道开发题取得 10/16 份记录，同实例与初始状态仍待确认，人工标签与细粒度准则也需对齐。目前尚无第三类任务的效果结果。</p>'''
+ f'<details open><summary>复核代码与实验结果</summary><ul>{links}</ul></details><details><summary>按创建时间查看 13 份原始文档</summary><ul>{references}</ul></details>'
+ '''<footer><small>文档按本机创建日期排序，开题日期取评审表。仓库副本在 11 月 30 日落盘，研究进展按 Git 提交、协议与结果记录确定。当前本地分支最新提交为 11 月 17 日 23:09 的 cb0da05（上海时间）。</small></footer></main></html>''',encoding='utf-8')
