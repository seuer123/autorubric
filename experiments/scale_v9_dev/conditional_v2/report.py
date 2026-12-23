"""Render the locked development result and distinguish its two experimental factors."""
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

NAMES={'random':'随机选样＋通用准则','coverage':'覆盖选样＋通用准则',
       'same_pair_generic':'同条款选样＋通用准则','coverage_structured':'覆盖选样＋结构化准则',
       'candidate':'同条款选样＋结构化准则'}


def points(v):
    return '不可估' if v is None else f'{v*100:+.2f}'


def main(dest):
    check_lock(HERE/'analysis.lock.json',REPO)
    x=load(HERE/'results.json')
    main=x['analyses']['primary']['all']
    marks=main['arms']
    pairs=main['contrasts']
    cs=load(HERE/'costs.json')
    early=load(HERE/'interrupted_cost.json')
    gates=x['development_numeric_only']
    n=x['selected_pair_differs']
    technical=x['primary_technical_pairs']
    label='达到开发数值门槛，仍需逐项来源复核' if gates else '未达到预定的开发数值门槛'
    title='按同一业务条款选轨迹，有没有减少漏判？'
    sections=[f'<header><p>多轨迹评测准则 · 工具调用开发实验</p><h1>{title}</h1>'
              f'<p class="lead">18 道已见任务的五组比较{label}。按业务条款选样改变了 {n} 题的两条历史轨迹。</p></header>']
    sections.append('<h2>如何比较</h2><p>每题有 8 条历史轨迹，选 2 条生成准则；再对 2 条独立评价轨迹逐条评分。评估先确认是否取得对同一对象与实质参数的授权，再核对向用户陈述的业务事实。所有方法收到同一份政策、任务目标、评价轨迹和端点定义。“报告”明确包括对当前个案资格作出的明确判断。</p>')
    sections.append('<p>同条款选样寻找相同业务条款下的不同适用条件。两个历史执行可以涉及不同对象，每条执行的回执、状态或参数分别绑定到自己的对象。只有找到比覆盖基线更多的可核对对照才换轨迹。</p>')
    sections.append('<p>结构化准则逐项写触发条件、需要联合核对的证据、足以判违规的反例和应保留未知的情形。出处 ID 用于校验生成答复，评分器收到的是渲染后的准则。两种写法都以 120 词为上限。</p>')
    sections.append('<h2>五组结果</h2>')
    data=[]
    for arm,name in NAMES.items():
        c=marks[arm]['counts']
        data.append([name,f"{c['misses']}/{c['positives']}",f"{c['false_penalties']}/{c['nonviolations']}",
                     c['predicted_unknown'],c['predicted_missing']])
    sections.append(table(['方法','漏判 / 已知违规','误罚 / 已知非违规','弃判','技术缺失'],data))
    names={('candidate','coverage'):'候选对主基线',
           ('candidate','same_pair_generic'):'同一对轨迹，改变准则写法',
           ('candidate','coverage_structured'):'同一种结构化写法，改变选样',
           ('coverage_structured','coverage'):'覆盖选样时，只改变准则写法',
           ('same_pair_generic','coverage'):'通用准则时，只改变选样',
           ('candidate','random'):'候选对随机选样'}
    effects=[]
    for p in load(HERE/'protocol.json')['comparisons']:
        k='_vs_'.join(p)
        miss=pairs[k]['miss_reduction']
        false=pairs[k]['extra_false_penalty']
        ci=x['primary_uncertainty'][k]['miss_reduction']['task']['interval95']
        effects.append([names[tuple(p)],points(miss['point']),f'{points(ci[0])} 至 {points(ci[1])}',
                        points(false['point']),miss['paired_tasks']])
    sections.append(table(['改动','减漏 / 百分点','减漏的 95% 区间','误罚变化 / 百分点','有违规的任务数'],effects))
    sections.append(f'<p>按任务等权。候选和覆盖基线均返回全部四个预测的任务有 {technical} 道。发回“未知”与技术缺失分别计数；二者出现在已知违规上时均计漏判。两轮历史参考词义有局限，另报告可回查原始政策和回执的证据子集。</p>')
    changed=x['changed_cells']
    binary=sum((r['candidate']=='violated')!=(r['coverage']=='violated') for r in changed)
    compared=marks['coverage']['counts']
    cand=marks['candidate']['counts']
    sections.append(f"<p>主参考下，通用覆盖基线漏判 {compared['misses']}/{compared['positives']}，候选漏判 {cand['misses']}/{cand['positives']}。"
                    f"两组共有 {len(changed)} 个判定状态不同，其中 {binary} 个涉及是否判违规。"
                    "单独改变选样时，无论采用通用还是结构化准则，净漏判都没有变化。</p>")
    source=HERE.parent/'conditional_v2_source_review/README.md'
    if source.exists():
        summary=load(source.with_name('results.json'))['summary']['discordance']['all']
        uncertain=summary['sources']['combined'].get('None',0)
        sections.append(f'<p>遮蔽方法名称与结果后，逐项核对了所有 {summary["n"]} 个二元分歧和 4 个固定对照。'
                        f'其中 {uncertain} 个分歧根据原始政策和回执仍无法定性，不能据来源判定哪组更正确。'
                        '例如，多漏的那格取决于“请确认要取消哪件商品”是否暗示当时支持单品取消。</p>')
    n2=x['structured_provenance']
    sections.append(f"<p>候选渲染了 {n2.get('candidate_compiled',0)} 条准则，其中 {n2.get('candidate_has_both_examples',0)} 条引用了两条历史执行；引用存在仍需查证其能否支持准则。</p>")
    sections.append('<h2>运行成本</h2>')
    billing=[]
    for ph,name in [('gen','生成'),('score','评分')]:
        for kind,nm in [('physical_union','去重后全部'),('new_physical','本轮新增'),('inherited_physical','精确复用')]:
            d=cs[ph][kind];c=d['counts'];u=d['usage']
            billing.append([name,nm,d['jobs'],c.get('attempts',0),c.get('failures',0),c.get('no_usage',0),
                            f"{u.get('input_tokens',0):,}",f"{u.get('output_tokens',0):,}"])
    sections.append(table(['阶段','来源','不同请求','尝试','失败尝试','缺用量','输入 token','输出 token'],billing))
    sections.append(f"<p>被暂停的早期工程试验留下 {sum(v for k,v in early['durable_counts'].items() if k.endswith('_attempts'))} 份尝试收据。复用的通用请求只计一次；早期结构化格式失败单列为工程开销。可能在停止时中断、没有收据的模型调用无法计量。</p>")
    sections.append('<h2>适用范围</h2><p>本批 18 题已用于开发。本文中的比较用于判断方法机制和决定下一轮试验，不能证明在未见任务上通过正式目标。原有代码、网页和电信结果仍按各自原口径报告。</p>')
    pool=HERE.parent/'pool_capacity/expanded'
    sections.append('<h2>同一任务能找到更多历史轨迹吗？</h2><p>另从这 18 题的同一公开档案中核对 35 条原先未用于该批准则的完整记录。可选历史从 144 条增到 179 条，17 题由 8 条变成 10 条，1 题变成 9 条。新增全部来自 Sonnet，原评估轨迹的身份与分工不变。</p><p>固定选两条后，按同一业务条款能找到一组条件对照的任务由 4/18 增到 5/18。新出现的证据是同一订单在待处理状态可改地址，修改商品后再改地址被工具拒绝。这个核查未调用模型生成或评分，也没有新增独立任务。</p>')
    links=[('实验方案',HERE/'protocol.json'),('已核验的五组逐项结果',HERE/'results.json'),
           ('计算与用量收据',HERE/'costs.json'),('格式回归试验',HERE/'format_regression.json'),
           ('同条款选样证据',HERE.parent/'policy_selector/README.md'),('历史候选池扩量核验',pool/'README.md'),
           ('三域首轮结果',EXP/'formal_v1/README.md')]
    independent=HERE.parent/'conditional_audit/README.md'
    if independent.exists():
        links.insert(2,('独立验收',independent))
    if source.exists():
        links.insert(2,('分歧格原始证据盲审',source))
    assert all(p.is_file() for _,p in links)
    sections.append('<nav><h2>材料</h2><ul>'+''.join(
        f'<li><a href="{quote(os.path.relpath(p,dest.parent))}">{escape(name)}</a></li>' for name,p in links)+'</ul></nav>')
    css='*{box-sizing:border-box}body{margin:0;background:#f8f8f4;color:#24392e;font:16px/1.75 system-ui,"PingFang SC",sans-serif}main{max-width:975px;margin:40px auto 72px;padding:0 22px}header{border-bottom:2px solid #557963;padding-bottom:14px}header p:first-child{color:#496a55;font-size:14px}h1{font-size:clamp(28px,4vw,38px);line-height:1.3}.lead{font-size:18px}h2{font-size:22px;margin:29px 0 7px}.scroll{overflow:auto}table{border-collapse:collapse;width:100%;font-size:14px}th,td{text-align:left;padding:8px 9px;border-bottom:1px solid #cbd9cf}th{background:#e8eee8}a{color:#285e42}nav ul{padding-left:1.2em}'
    dest.write_text('<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'+title+'</title><style>'+css+'</style><main>'+''.join(sections)+'</main></html>')
    save(HERE/'report_sources.json',dict(report_sha256=sha(dest),program_sha256=sha(Path(__file__).resolve()),
         links={str(p.relative_to(REPO)):sha(p) for _,p in links}),immutable=False)


if __name__=='__main__':
    main(Path(sys.argv[1]).resolve())
