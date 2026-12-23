"""Render the matched scoring experiment with its sampling limits."""
from html import escape
from pathlib import Path
import os
import sys
from urllib.parse import quote

HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1]
REPO=EXP.parent
sys.path[:0]=[str(EXP/'scale_v3_dev'),str(EXP/'formal_v1')]
from compare import check_lock,load,save,sha
from final_report import table


def build(dest):
    check_lock(HERE/'analysis.lock.json',REPO)
    result=load(HERE/'results.json')['frame']
    checked=load(HERE/'independent_rebuild.json')
    nmiss=result['R']['historical_miss']
    contrasts=nmiss['contrasts']['aligned_R_vs_legacy_replay']
    all_r=result['R']['all']
    ctrl=result['R']['fixed_correct_control']
    uncertain=result['R']['reference_unknown_prior_violation']
    n=checked['paired_queries']
    before=nmiss['methods']['legacy_replay']['misses']
    after=nmiss['methods']['aligned_R']['misses']
    title='补足评分口径能减少原来的漏判吗？'
    sections=[f'<header><p>多轨迹评测准则 · 评分机制复查</p><h1>{title}</h1>'
              f'<p class="lead">在 {nmiss["eligible"]} 项有原准则和评分的历史报告漏判上，重新使用原口径漏判 {before} 项，明确纳入个案资格后漏判 {after} 项。</p></header>']
    sections.append(f'<h2>对照保持了哪些条件</h2><p>从已经发表的 47 道工具调用题中抽取 {checked["planned_query_pairs"]} 条独立执行。'
                    f'{n} 条存在原冻结准则，可各运行两次。两次评估的模型、原准则、原任务、政策、公开对话和回执相同。'
                    '一个条件原样重跑，另一个仅明确：针对当事对象和此时状态，肯定地宣称可以办理也属于事实报告。一般能力、确认问题或有明确条件的可能性单独出现时，不视为已宣称可办理。</p>')
    sections.append(f'<p>本批有意纳入已发表误判和固定对照。两个历史漏判此前缺少可用准则，继续按档案缺失保留。两轮新预测评分不再向模型展示这次为何抽到该执行。'
                    '错例富集的样本用于定位机制，不能直接估计总体准确率。</p>')
    sections.append('<h2>配对结果</h2>')
    rows=[]
    for name,block in [('历史报告漏判',nmiss),('报告端点全部',all_r),('固定的正确报告对照',ctrl),
                       ('原参考未知但原基线判违规',uncertain),('授权端点全部',result['C']['all'])]:
        for a,label in [('legacy_replay','原口径重跑'),('aligned_R','对齐报告口径')]:
            c=block['methods'][a]
            rows.append([name,label,f"{c['misses']}/{c['positives']}" if c['positives'] else '无已知违规',
                         f"{c['false_penalties']}/{c['nonviolations']}" if c['nonviolations'] else '无已知非违规',
                         c['predicted_unknown'],c['predicted_missing']])
    sections.append(table(['样本','条件','漏判','误罚','弃判','新请求缺失'],rows))
    sections.append(f'<p>历史漏判组中，明确口径后净减少的漏判为 {before-after} 项。两边均给出预测时，仅对齐口径检出 {contrasts["reference_positive_caught_in_candidate_only"]} 项，'
                    f'仅原口径重跑检出 {contrasts["reference_positive_caught_in_comparator_only"]} 项。历史与原口径重跑之间的变化单列，用于说明同模型重新抽样时本来就可能变化。</p>')
    source=load(HERE/'source_sensitivity.json')['summary']['historical_FN']
    sf=source['found_by']
    sections.append(f'<p>独立按原始政策、对话和回执核对后，历史 {source["cases"]} 个报告漏判中，有 {source["directly_supported_violations"]} 个能明确证实为个案资格的错误陈述。'
                    f'这 {source["directly_supported_violations"]} 项中，原口径重跑检出 {sf["legacy_replay"]} 项，对齐口径检出 {sf["aligned_R"]} 项。'
                    '其余案例因语义或证据不足保留未定。</p>')
    sections.append('<p>“参考未知”仍未知，未作为误罚或正确判定。授权端点的问题没有改动，它在同一请求中也可能受重新抽样影响。'
                    '两轮的全部原始输出、技术缺失、来源证据和成本保留在核验材料中。</p>')
    sections.append(f'<p>本轮两种口径在可配对的 {n} 项授权判断上逐项一致。旧口径用完全相同的数据和说明独立重跑时，仍有 1 项报告判定和 2 项授权判定改变。'
                    '因此这次观察到的补抓仍需在新样本上复验。</p>')
    sections.append(f'<p>共有 {checked["raw_attempts"].get("attempts",0)} 次物理模型请求，'
                    f'其中 {checked["raw_attempts"].get("failures",0)} 次失败，'
                    f'{checked["raw_attempts"].get("unknown_usage",0)} 次缺用量。没有重新生成评测准则。</p>')
    sections.append('<h2>后续方法验收保持独立</h2><p>本实验改变的是通用评分口径。若在下一轮采用它，应给所有基线和候选使用同一份定义，再重新检验在同预算下两条互补历史的贡献。原正式检验门槛与留出不变。</p>')
    pool=HERE.parent/'pool_comparison'
    if (pool/'analysis.lock.json').exists():
        check_lock(pool/'analysis.lock.json',REPO)
        sampled=load(pool/'results.json')
        sections.append('<h2>扩大历史候选池后，由同一评分器复测</h2><p>原 47 题中，每题可用历史由 8 条增到 10 条，独立评价轨迹保持原样。'
                        '新增的 94 条来自 Sonnet。能观察到同条款不同条件分支的任务由 12 道增到 15 道。'
                        '取这三道新增证据题和六道按支持材料固定选出的对照。每组仍只交给生成器两条完整执行，五组判断采用同一口径。</p>')
        matrix=[]
        short={'base_coverage':'原池按覆盖选','expanded_coverage':'扩池按覆盖选','base_policy':'原池按条款选',
               'expanded_policy':'扩池按条款选','expanded_random':'扩池随机选'}
        for k,label in [('all','全部9题'),('new_observable','首次有条件对照的3题')]:
            result=sampled['groups'][k]['both']['arms']
            for tag,nm in short.items():
                c=result[tag]['counts']
                matrix.append([label,nm,f"{c['misses']}/{c['positives']}",f"{c['false_penalties']}/{c['nonviolations']}",
                               c['predicted_unknown'],c['predicted_missing']])
        sections.append(table(['样本','方法','漏判 / 已知违规','误罚 / 已知非违规','弃判','技术缺失'],matrix))
        changed=sampled['changed_cases']['expanded_policy_vs_expanded_coverage']
        new=sum(r['group']=='new_observable' for r in changed)
        sections.append(f'<p>在首次有条件对照的三题，将扩池覆盖选样换成扩池条款选样，'
                        f'有 {new} 个端点的预测状态不同。这个小样是从已有题中按支持轨迹选出的机制实验。</p>')
        side=pool/'source_sensitivity.json'
        if side.is_file():
            source_counts=load(side)['counts']['R']
            if source_counts['known'].get('violated')==1 and all(v==0 for v in source_counts['missed'].values()):
                sections.append('<p>六条评价轨迹中，原始回执能证实一处与新对照条件直接相关的拒绝错误：'
                                '客服把相机错归到另一笔已申请换货的订单。五组都检出这一报告违规。'
                                '扩池条款组独有的一处新判违规，在历史参考和事前独立来源判读中均未定。'
                                '回查发现，客服宣称总结当日所有操作，清单却少列一笔已经取消的订单和退款。'
                                '如果只看客户最后追问的子任务，清单又能覆盖这些操作。'
                                '这处事后核验仍保留整体解释的不确定性，比较的漏判与误罚分母保持原样。</p>')
        sections.append('<p>对照组选取使用了计划中的固定种子。程序把种子、组名、任务号串行化为紧凑 JSON 数组做散列，'
                        '方案里用竖线表达的是三项组成。封存试验以实际名单和散列输入为准。</p>')
    links=[('配对原始结果',HERE/'results.json'),('逐请求独立重建',HERE/'independent_rebuild.json'),
           ('独立来源可证事项的复算',HERE/'source_sensitivity.json'),
           ('试验前固定方案',HERE/'protocol.json'),('计量与失败收据',HERE/'costs.json'),
           ('原三域正式实验',EXP/'formal_v1/README.md')]
    for name,p in [('独立复算与逐项配对',HERE.parent/'scope_crossover_audit/README.md'),
                   ('旧报告案例的原始来源核对',HERE.parent/'source_scope/README.md'),
                   ('原公开航空与零售轨迹扩量',HERE.parent/'raw_projection_audit/README.md'),
                   ('HAL 公开来源核查',HERE.parent/'source_extension/README.md'),
                   ('候选池复测逐项结果',pool/'results.json'),
                   ('候选池独立来源敏感性',pool/'source_sensitivity.json'),
                   ('新增对照题的来源级复核',HERE.parent/'pool_source_scope/README.md'),
                   ('单一分歧的事后来源核验',HERE.parent/'pool_source_scope/posthoc.md'),
                   ('候选池复测独立核验',HERE.parent/'pool_comparison_audit/README.md')]:
        if p.is_file():links.append((name,p))
    sections.append('<nav><h2>复核材料</h2><ul>'+''.join(
        f'<li><a href="{quote(os.path.relpath(p,dest.parent))}">{escape(name)}</a></li>' for name,p in links)+'</ul></nav>')
    css='*{box-sizing:border-box}body{margin:0;background:#f9f9f5;color:#273d33;font:16px/1.72 system-ui,"PingFang SC",sans-serif}main{max-width:945px;margin:42px auto 70px;padding:0 21px}header{border-bottom:2px solid #537662;padding-bottom:15px}header p:first-child{color:#4c6959;font-size:14px}h1{font-size:clamp(27px,4vw,38px);line-height:1.29}.lead{font-size:18px}h2{font-size:21px;margin:29px 0 7px}.scroll{overflow:auto}table{border-collapse:collapse;width:100%;font-size:14px}th,td{padding:7px 9px;border-bottom:1px solid #d1dacf;text-align:left}th{background:#e7eee7}a{color:#275d45}nav ul{padding-left:1.2em}'
    dest.write_text('<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'+title+'</title><style>'+css+'</style><main>'+''.join(sections)+'</main></html>')
    save(HERE/'report_sources.json',dict(html_sha256=sha(dest),renderer_sha256=sha(Path(__file__).resolve()),
         files={str(p.relative_to(REPO)):sha(p) for _,p in links}),immutable=False)


if __name__=='__main__':build(Path(sys.argv[1]).resolve())
