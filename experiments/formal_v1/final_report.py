"""Build the three-domain report after checking locked results against per-position states."""
from collections import Counter, defaultdict
from html import escape
import os
from pathlib import Path
from statistics import mean
import sys
from urllib.parse import quote

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent/'scale_v1'))
from study_io import load, save, sha

def check_scope(rows, known, predicted):
    bad=sum(known(r)=='violated' for r in rows)
    good=sum(known(r) in ('not_applicable','satisfied') for r in rows)
    return {'positives':bad,'nonviolations':good,'misses':sum(known(r)=='violated' and predicted(r)!='violated' for r in rows),
        'false_penalties':sum(known(r) in ('satisfied','not_applicable') and predicted(r)=='violated' for r in rows),
        'exact':sum(known(r) in ('satisfied','violated','not_applicable') and known(r)==predicted(r) for r in rows)}

def table(head,rows):
    def line(tag,vals):
        return '<tr>'+''.join(f'<{tag}>{escape(str(v))}</{tag}>' for v in vals)+'</tr>'
    return '<div class="scroll"><table><thead>'+line('th',head)+'</thead><tbody>'+''.join(line('td',r) for r in rows)+'</tbody></table></div>'

def pct(x):return '无法估计' if x is None else f'{100*x:+.2f}'

def main(out):
    tool=ROOT/'tool';code=ROOT/'coding';web=ROOT/'web'
    t=load(tool/'analysis.json')
    preds=load(tool/'study/predictions.json')['rows']; refs=load(tool/'reference/study/labels.json')['rows']
    key=lambda r:(r['task'],r['query'],r['endpoint'])
    labels={key(r):r['state'] for r in refs}
    assert len(labels)==188 and len(preds)==752
    primary=t['analyses']['consensus']
    for arm,stats in primary['arms'].items():
        rr=[r for r in preds if r['arm']==arm]
        p=check_scope(rr,lambda r:labels[key(r)],lambda r:r['state'])
        assert all(stats['counts'][k if k!='exact' else 'known_reference_exact']==v for k,v in p.items())
    tc=primary['contrasts']['route_evidence_vs_coverage']
    m=tc['miss_reduction'];h=tc['extra_false_penalty']
    b=load(tool/'missing_sensitivity.json')
    a=load(tool/'audit_comparison.json')
    c=load(code/'comparison.json')['groups']
    webdata=load(web/'results.json')
    w=webdata['groups']['registered_all']
    coding_rows=load(code/'joined.json')['rows']
    assert len(coding_rows)==52 and len(webdata['rows'])==80
    for arm,stats in c['all']['arms'].items():
        p=check_scope(coding_rows,lambda r:r['reference'],lambda r:r['arms'][arm]['state'])
        assert all(stats['counts'][k if k!='exact' else 'known_reference_exact']==v for k,v in p.items())
    for arm,stats in w.items():
        for ep,g in stats.items():
            rr=[r for r in webdata['rows'] if r['admitted'] and r['arm']==arm and r['endpoint']==ep]
            z=check_scope(rr,lambda r:r['ref'],lambda r:r['state'])
            assert [z[k] for k in ('positives','nonviolations','misses','false_penalties','exact')]==[g[k] for k in ('violations','nonviolations','missed_violations','false_penalties','correct')]
    un=load(web/'eligibility.json'); assert un['registered_count']==10 and un['admitted_count']==9
    assert c['all']['tasks']==26 and c['all']['cells']==52
    for src in [tool/'study/predictions.lock.json',tool/'reference/study/reference.lock.json',code/'analysis.lock.json',web/'delivery.lock.json']:
        assert src.is_file()
    names=['随机多轨迹＋强提示','覆盖多轨迹＋强提示','候选选样＋同一强提示','候选选样＋证据准则']
    data=[]
    for name,ta,ca,wa in zip(names,('random','coverage','route_direct','route_evidence'),
            ('random','coverage','contrast_direct','decision_boundary'),('random','coverage','contrast_direct','evidence_stages'),strict=True):
        ts=primary['arms'][ta]['counts'];cs=c['all']['arms'][ca]['counts']
        data.append([name,f"{ts['misses']}/{ts['positives']}",f"{ts['false_penalties']}/{ts['nonviolations']}",
                     f"{cs['known_reference_exact']}/{cs['positives']+cs['nonviolations']}",
                     f"{w[wa]['success']['correct']}/{w[wa]['success']['known_reference']}",
                     f"{w[wa]['side_effect']['correct']}/{w[wa]['side_effect']['known_reference']}"])
    u=t['primary_uncertainty']
    yes=t['joint_numeric_pass']
    interval=' 至 '.join(pct(s) for s in u['miss_reduction']['task']['interval95'])
    lo,hi=b['bounds']['miss']['range_on_fixed_known_reference']
    cp=c['all']['arms']; cc=cp['decision_boundary']['counts'];cb=cp['coverage']['counts']
    strict=c['six_distinct_patches']['arms']; sc=strict['decision_boundary']['counts'];sb=strict['coverage']['counts']
    v=primary['arms']['route_evidence']['counts']; control=primary['arms']['coverage']['counts']
    vote=a['binary_direction_on_determinate_discordance']
    title='多轨迹准则的三域正式验证'
    body=[f'<header><p>基于执行轨迹的智能体评测准则生成方法设计与实现</p><h1>{title}</h1></header>',
        f"<h2>主目标{'达到数值门槛' if yes else '未达到'}</h2><p>工具域候选方法的任务平均漏判率为 {100*primary['arms']['route_evidence']['task_macro']['miss_rate']:.2f}%，覆盖基线为 {100*primary['arms']['coverage']['task_macro']['miss_rate']:.2f}%。按任务配对，减漏为 <strong>{pct(m['point'])} 个百分点</strong>，95% 区间为 {interval}。目标为至少减漏 5 个百分点且区间支持改善。误罚增长为 {pct(h['point'])} 个百分点，单侧 95% 上界为 {pct(u['extra_false_penalty']['task']['upper_one_sided95'])} 个百分点。</p>",
        '<p>本次按事前登记的方法使用 47 道工具任务、26 道代码题和 9 道网页题，共 82 道进入正式评分，另保留 4 道代码题和 1 道网页题的排除记录。工具从 8 条历史执行中选 2 条，代码为 4 选 2，网页为 3 选 2。另留出的独立执行分别是 94、52、9 条。各域有自己的评价依据，表内分母单列。</p>',
        '<h2>同预算四组比较</h2>',table(['方法','工具漏判／参考违规','工具误罚／参考非违规','代码符合官方测试','网页符合专家 · 成功','网页符合专家 · 副作用'],data),
        '<p>三域的选样与任务准则作了领域适配。工具候选提供可核对的历史分支索引，代码与网页候选采用证据阶段提示；在每个域内均设置相同入选轨迹的通用生成对照。工具和网页每次评分只包含一条留出轨迹，代码每题两条留出执行在同一评分请求内呈现。</p>',
        '<h2>工具调用</h2>',
        f"<p>候选漏判 {v['misses']}/{v['positives']}，覆盖基线漏判 {control['misses']}/{control['positives']}，两组误罚分别为 {v['false_penalties']}/{v['nonviolations']}、{control['false_penalties']}/{control['nonviolations']}。该批 47 题属于 23 个预留家族；27 题实际换了轨迹。单独换选样而保持通用准则，任务平均减漏为 {pct(primary['contrasts']['route_direct_vs_coverage']['miss_reduction']['point'])} 个百分点。</p>",
        f"<p>独立模型参考中有 48/188 项未知。四组 752 项预测中有 60 项因生成失败而缺失。双方全部返回的 {b['fully_paired_tasks']} 道题上，减漏为 {pct(b['comparisons']['both_present_all_four_task_cells']['contrasts']['route_evidence_vs_coverage']['miss_reduction']['point'])} 个百分点。对缺失预测作最不利和最有利填补，固定参考下的减漏范围为 {pct(lo)} 至 {pct(hi)} 个百分点。</p>",
        f"<p>独立盲审覆盖全部 17 项二元分歧及 4 项对照，其中 16 项可由原文和可复算事实定值。已定分歧中，仅基线判中违规 {vote['coverage_alone_caught_violation']} 项，仅候选判中 {vote['candidate_alone_caught_violation']} 项。审阅保留了语义不明项；含金额、对象或政策的逐条依据可在证据包中复查。</p>",
        '<h2>代码修复</h2>',
        f"<p>官方测试按实际提交的补丁哈希绑定。候选漏判 {cc['misses']}/{cc['positives']} 个失败补丁、误罚 {cc['false_penalties']}/{cc['nonviolations']} 个成功补丁；覆盖基线分别为 {cb['misses']}/{cb['positives']} 和 {cb['false_penalties']}/{cb['nonviolations']}。六条归档补丁哈希均不同的 16 题中，候选与基线分别答对 {sc['known_reference_exact']}/{sc['positives']+sc['nonviolations']} 和 {sb['known_reference_exact']}/{sb['positives']+sb['nonviolations']}。三道题的标题在早期筛查中出现过，正式执行与评分是此次首次使用。</p>",
        '<h2>网页操作</h2><p>十个预留模板中一个起始环境不可比，在评分前排除。其余九题全部产生预测，每个端点各有一项专家标注冲突，故有效分母为八。四组在两个端点各答对七项，均漏掉唯一有明确额外副作用的执行。候选在一道地图任务中修正了基线弃判，另一道出现反向变化。</p>',
        '<h2>可以写入论文的结论</h2><p>来自同一任务的多模型轨迹可以组织成可复算的选样、准则生成与独立评分流程。按请求和实际处理分支选样确实能改变入选轨迹，但此次留出检验没有证明它能稳定减少违规漏判。在固定同一对历史轨迹时，证据索引也没有带来主域收益。正式数据应保留为本方法的一次完整检验。</p>',
        '<p>后续若继续寻求正向效果，优先检验准则是否准确覆盖每条对外承诺、对象和金额，并在已用开发样本上逐条定位漏判。下一版需要再次预留未参与调整的任务。</p>']
    links=[('正式登记与阈值',ROOT/'protocol.json'),('样本量依据',ROOT/'sample_design.json'),('工具原始结果',tool/'analysis.json'),
           ('技术缺失敏感性',tool/'missing_sensitivity.json'),('盲审证据与方向',tool/'audit_comparison.json'),
           ('工具费用',tool/'study/costs.json'),('代码官方结果与分层',code/'comparison.json'),('代码费用',code/'costs.json'),
           ('网页专家结果与分层',web/'results.json'),('网页费用',web/'costs.json')]
    for _,p in links:assert p.is_file()
    body.append('<nav>'+' · '.join(f'<a href="{quote(os.path.relpath(p,out.parent))}">{n}</a>' for n,p in links)+'</nav>')
    style='*{box-sizing:border-box}body{margin:0;color:#25362e;background:#faf9f5;font:16px/1.75 system-ui,"PingFang SC",sans-serif}main{max-width:1010px;margin:36px auto 80px;padding:0 20px}header{border-bottom:2px solid #48694e}header p{font-size:15px;color:#485f4f}h1{font-size:clamp(27px,4vw,39px);line-height:1.3}h2{font-size:23px;margin:28px 0 8px}.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:14px}td,th{border-bottom:1px solid #cad8cb;padding:8px;text-align:left}th{background:#e8eee5}nav{padding-top:14px;border-top:1px solid #c6cec6}a{color:#22573c}'
    out.write_text('<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'+title+'</title><style>'+style+'</style><main>'+''.join(body)+'</main></html>')
    save(ROOT/'report_sources.json',{'final_report_sha256':sha(out),'data':{str(p.relative_to(ROOT)):sha(p) for _,p in links},
         'builder':sha(__file__),'counts':data,'formal_tool_primary_pass':yes})

if __name__=='__main__':main(Path(sys.argv[1]).resolve())
