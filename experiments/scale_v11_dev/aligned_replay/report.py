"""Render the full-cohort retrospective rescore and keep its reference limits visible."""
from html import escape
import os
from pathlib import Path
import sys
from urllib.parse import quote

HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1]
REPO=EXP.parent
sys.path[:0]=[str(EXP/'scale_v3_dev'),str(EXP/'formal_v1')]
from compare import check_lock,load,save,sha
from final_report import table

NAMES={'random':'随机多轨迹','coverage':'强覆盖基线','route_direct':'同一对轨迹＋通用准则',
       'route_evidence':'互补选样＋证据索引'}


def percent(v):
    return '无法估计' if v is None else f'{v*100:+.2f}'


def build(dest):
    check_lock(HERE/'analysis.lock.json',REPO)
    data=load(HERE/'results.json')
    primary=data['analyses']['aligned']['consensus']
    effects=primary['contrasts']['route_evidence_vs_coverage']
    miss=effects['miss_reduction']['point'];harm=effects['extra_false_penalty']['point']
    ia=data['aligned_uncertainty']['miss_reduction']['task']['interval95']
    lo,hi=ia
    title='原 47 道工具题的统一口径复评'
    sections=[f'<header><p>基于执行轨迹的智能体评测准则生成</p><h1>{title}</h1>'
              f'<p class="lead">四组都把“明确宣称当前个案可办理”纳入报告端点后，候选相对强覆盖基线的按任务减漏为 {percent(miss)} 个百分点，'
              f'95% 配对区间为 {percent(lo)} 至 {percent(hi)}。误罚变化为 {percent(harm)} 个百分点。</p></header>']
    sections.append('<h2>实验控制</h2><p>复评已发布的 47 道航空与零售任务、94 条独立执行。保留四组原选轨迹、原冻结准则、模型、原始政策、任务目标和单条评价执行。'
                    '只修改报告端点 R 的说明，事前授权 C 的说明不变。对原生成缺失的准则，保留该组的原计划位置并记录缺失。</p>')
    sections.append('<p>此前配对的 30 条执行只检验修改措辞的影响，样本包含较多历史错例。本轮纳入完整 47 题，并另报去掉上一轮登记的 32 条评价执行后的结果。'
                    '复评与原发布运行发生在不同时间，仍可能有模型重新抽样或服务变化。</p>')
    def detail(view):
        r=[]
        for arm,name in NAMES.items():
            for stage,release in [('original','原发布'),('aligned','口径对齐后')]:
                c=data['analyses'][stage][view]['arms'][arm]['counts']
                r.append([name,release,f"{c['misses']}/{c['positives']}",f"{c['false_penalties']}/{c['nonviolations']}",
                          c['predicted_unknown'],c['predicted_missing']])
        return table(['方法','阶段','漏判 / 已知违规','误罚 / 已知非违规','弃判','技术缺失'],r)
    sections.append('<h2>四组的任务整体结果</h2>'+detail('consensus'))
    sections.append('<h2>报告端点 R</h2>'+detail('R'))
    sections.append('<h2>事前授权端点 C</h2>'+detail('C'))
    source='source_witness'
    m=data['analyses']['aligned'].get(source)
    if m:
        qs=m['arms']['coverage']['counts']
        sections.append(f'<p>既有来源证据能为 {m["cells"]} 个端点核对完整判定，其中 {qs["positives"]} 个是违规。'
                        '另列人可复算的来源见证结果。两次原参考会话来自同一模型谱系，判断有争议的原参考仍保留未知。</p>')
    contrast=data['analyses']['aligned']['outside_previous_crossover']['contrasts']['route_evidence_vs_coverage']
    sections.append(f'<p>排除先前登记的 32 条评价执行后，仍有 {data["analyses"]["aligned"]["outside_previous_crossover"]["cells"]//2} 条执行，'
                    f'在这个分层候选相对覆盖基线的减漏为 {percent(contrast["miss_reduction"]["point"])} 个百分点。'
                    f'两组全四格均有预测的任务为 {data["complete_aligned_tasks"]} 道。先前有意纳入了旧基线的错误案例，'
                    '因此剩余部分本来就含有更少的旧基线漏判。完整性与技术缺失范围在逐项分析中可查。</p>')
    potential=load(HERE/'headroom.json')['views']
    p=potential['full']['maximum_reduction_if_only_returned_baseline_misses_were_fixed']
    v=potential['outside_prior_crossover']['maximum_reduction_if_only_returned_baseline_misses_were_fixed']
    sections.append(f'<p>在这批原参考下，即使把强覆盖基线所有已成功评分但判漏的项目都改对，按任务等权的减漏上界也只有 {percent(p)} 个百分点。'
                    f'排除先前择入的执行后，上界是 {percent(v)} 个百分点。上界只描述本样本的评测空间，未计新误罚，不能当作新任务功效估计。</p>')
    source_review=HERE.parent/'aligned_source_review/README.md'
    if source_review.is_file():
        sections.append('<p>候选与强覆盖在双方都返回的报告端点上，有 3 项就是否违规意见不同。'
                        '逐条盲核政策、对话和回执后，3 项都因表述范围或事实依据不足保留未定。'
                        '数值差异依托已冻结的原参考。来源回查未证实这 3 项里有候选找回的真实违规或消除的真实误罚。</p>')
    sections.append('<h2>调用与复现</h2>')
    cost=load(HERE/'costs.json')
    rows=[]
    for k,tag in [('physical_union','本次复评各不同请求合计'),('new_physical','本轮新增'),('inherited_physical','复用同字节已封收据')]:
        v=cost[k]
        rows.append([tag,v['jobs'],v['counts'].get('attempts',0),v['counts'].get('failures',0),
                     v['counts'].get('no_usage',0),f"{v['usage'].get('input_tokens',0):,}",f"{v['usage'].get('output_tokens',0):,}"])
    sections.append(table(['评分请求','不同输入','总尝试','失败尝试','缺用量','已知输入 token','已知输出 token'],rows))
    sections.append('<p>本轮新增准则生成调用为零。各臂采用同预算上限。去重后的实际消耗分各方法与物理请求计算，原始来源、选择和生成成本另在首轮登记。</p>')
    web=HERE.parent/'web_transfer'; ad=web/'analysis.lock.json'
    if ad.is_file():
        group=load(web/'results.json')['groups']['all_admitted']
        lines=[]
        for a,name in [('random','随机多轨迹'),('coverage','覆盖基线'),
                       ('contrast_direct','同一对轨迹＋通用准则'),('evidence_stages','原网页候选法')]:
            r=group[a]
            lines.append([name,*[f"{r[e]['correct']}/{r[e]['known_reference']}" for e in ('success','side_effect')],
                          r['side_effect']['missed_violations'],r['side_effect']['missing']])
        sections.append('<h2>WebArena 的独立续测</h2><p>十个预登记模板中有七题符合准入。每题三条支持候选、一条独立评价执行，'
                        '结果继续沿用此前网页四组方法和专家标注，成功和副作用分别统计。</p>')
        sections.append(table(['方法','任务成功判断正确','副作用判断正确','漏掉专家标出副作用的案例','副作用判断技术缺失'],lines))
        sections.append('<p>专家明确标出的额外副作用只有一项。三个对照方法均判无副作用，候选的原准则生成在两次长度检查后仍未返回合格结果。'
                        '原计划分母保留该题，网页成绩独立于工具域的减漏与误罚。</p>')
    links=[('本轮方案',HERE/'protocol.json'),('四组逐项结果',HERE/'results.json'),('评分取证与费用',HERE/'costs.json'),
           ('余下漏判的数学上界',HERE/'headroom.json'),('原三域正式报告',EXP/'formal_v1/README.md'),
           ('历史错例配对复测',EXP/'scale_v10_dev/scope_crossover/results.json')]
    check=HERE.parent/'replay_audit/README.md'
    if check.is_file():links.insert(2,('逐项独立复核',check))
    for name,p in [('原文反例与可执行核证原型',HERE.parent/'claim_verifier/README.md'),
                   ('复评后 R 分歧的来源回查',source_review),
                   ('新网页原始轨迹与准入',HERE.parent/'web_intake/README.md'),
                   ('WebArena 续测材料',web/'README.md'),
                   ('WebArena 评分与专家结果',web/'results.json'),
                   ('原任务家族与留出边界',HERE.parent/'admission_notes/README.md')]:
        if p.is_file():links.append((name,p))
    sections.append('<nav><h2>材料</h2><ul>'+''.join(f'<li><a href="{quote(os.path.relpath(p,dest.parent))}">{escape(n)}</a></li>' for n,p in links)+'</ul></nav>')
    css='*{box-sizing:border-box}body{margin:0;background:#faf9f5;color:#293d33;font:16px/1.73 system-ui,"PingFang SC",sans-serif}main{max-width:950px;margin:42px auto 76px;padding:0 21px}header{border-bottom:2px solid #4b7257;padding-bottom:13px}h1{font-size:clamp(27px,4vw,37px);line-height:1.3}.lead{font-size:18px}header p:first-child{font-size:14px;color:#5b6e5d}h2{font-size:23px;margin:28px 0 7px}.scroll{overflow:auto}table{border-collapse:collapse;width:100%;font-size:14px}th,td{padding:7px 9px;border-bottom:1px solid #cfdacf;text-align:left}th{background:#e8eee8}a{color:#2b5e42}nav ul{padding-left:1.2em}'
    dest.write_text('<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'+title+'</title><style>'+css+'</style><main>'+''.join(sections)+'</main></html>')
    save(HERE/'report_sources.json',dict(html_sha256=sha(dest),renderer_sha256=sha(Path(__file__).resolve()),
                                       links={str(p.relative_to(REPO)):sha(p) for _,p in links}),immutable=False)


if __name__=='__main__':build(Path(sys.argv[1]).resolve())
