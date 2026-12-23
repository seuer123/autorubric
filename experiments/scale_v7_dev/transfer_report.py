"""Recalculate the telecom cells from sealed sources and render their cross-domain context."""
from collections import Counter
from html import escape
import os
from pathlib import Path
from statistics import mean
import sys
from urllib.parse import quote

HERE=Path(__file__).resolve().parent
EXP=HERE.parent
REPO=EXP.parent
RUN=HERE/'telecom_validation'
MAT=HERE/'telecom_pilot'
FORMAL=EXP/'formal_v1'
sys.path[:0]=[str(EXP/'scale_v3_dev'),str(FORMAL)]
from compare import check_lock,load,save,sha
from paired_analysis import counts
from final_report import pct,table

NAMES={'random':'随机多轨迹','coverage':'覆盖基线','same_pair_direct':'同一对轨迹＋通用准则',
       'candidate':'同一对轨迹＋固定端点与补充规则','scope_only':'仅固定模板'}


def key(row):
    return row['task'],row['query'],row['endpoint']


def unique(rows,fields,keys):
    index={fields(row):row for row in rows}
    if len(index)!=len(rows) or set(index)!=keys:
        raise ValueError('Incomplete or duplicate planned grid')
    return index


def recalc():
    locks={RUN/'predictions.lock.json':REPO,RUN/'evaluation_inputs.lock.json':REPO,RUN/'generation.lock.json':REPO,
           RUN/'analysis.lock.json':REPO, MAT/'reference_study/reference.lock.json':REPO,
           MAT/'reference_sensitivity/strict/sensitivity.lock.json':MAT, MAT/'trace_checks/trace_checks.lock.json':MAT}
    for lock,base in locks.items():check_lock(lock,base)
    roster=load(MAT/'role_index.json')['tasks']
    grid={(r['task_alias'],q['blind_query_alias'],ep) for r in roster for q in r['reference'] for ep in ('C','R')}
    assert len(grid)==48 and len(roster)==12
    pred=unique(load(RUN/'predictions.json')['rows'],lambda r:(key(r),r['arm']),{(k,a) for k in grid for a in NAMES})
    def reader(file,keys):
        rows=unique(load(file)['rows'],key,keys)
        return {k:r['state'] for k,r in rows.items()}
    original=reader(MAT/'reference_study/labels.json',grid)
    revised=original|reader(MAT/'reference_sensitivity/strict/filtered_R.json',{k for k in grid if k[2]=='R'})
    trace=reader(MAT/'trace_checks/cells.json',grid)
    def block(ref):
        data={}
        for arm in NAMES:
            cells={k:(pred[k,arm]['state'],v) for k,v in ref.items()}
            c=counts(list(cells.values()))
            by={t:counts([s for k,s in cells.items() if k[0]==t]) for t in {k[0] for k in ref}}
            data[arm]={'cells':c,'by_task':by}
        def effect(rate,denom,direction):
            base=data['coverage']['by_task'];cand=data['candidate']['by_task']
            delta=[direction*(cand[t][rate]-base[t][rate])/v[denom] for t,v in base.items() if v[denom]]
            return {'point':mean(delta) if delta else None,'tasks':len(delta)}
        return {'arms':data,'reference':dict(Counter(ref.values())),'miss':effect('misses','positives',-1),
                'false':effect('false_penalties','nonviolations',1)}
    return {s:{ep:block({k:v for k,v in refs.items() if ep=='both' or k[2]==ep}) for ep in ('both','C','R')}
            for s,refs in [('original',original),('strict',revised),('trace',trace)]}


def ratio(c,n,d):
    return f'{c[n]}/{c[d]}' if c[d] else '无已知阳性' if d=='positives' else '分母为零'


def main(dest):
    audit=recalc()
    full=audit['strict']['both']
    orig=audit['original']['R'];rev=audit['strict']['R']
    checks=audit['trace']['R']
    sections=['<header><p>基于执行轨迹的智能体评测准则生成方法设计与实现</p><h1>多条轨迹能否生成更好的评测准则？</h1>'
              '<p class="lead">首轮正式检验和后续开发实验未证明候选方法能稳定超过同预算强基线。电信复验还发现，脱敏后的姓名能改变参考读者对业务违规的判断。</p></header>']
    sections.append('<h2>三域正式结果</h2><p>每题先从同一任务的候选执行中选取两条，生成准则并冻结，再用独立执行评测。工具、代码、网页的评价依据与分母不同。</p>')
    tools=load(FORMAL/'tool/analysis.json')['analyses']['consensus']['arms']
    code=load(FORMAL/'coding/comparison.json')['groups']['all']['arms']
    web=load(FORMAL/'web/results.json')['groups']['registered_all']
    def misses(a):return ratio(a['counts'],'misses','positives')
    def correct(a):
        c=a['counts'];return f"{c['known_reference_exact']}/{c['positives']+c['nonviolations']}"
    def webscore(a):return '、'.join(f"{a[e]['correct']}/{a[e]['known_reference']}" for e in ('success','side_effect'))
    sections.append(table(['留出任务','轨迹设计','覆盖基线','候选方法','统计口径'],[
        ['工具 · 47 题','8 选 2，另留 2',misses(tools['coverage']),misses(tools['route_evidence']),'已知违规中的漏判'],
        ['代码 · 26 题','4 选 2，另留 2',correct(code['coverage']),correct(code['decision_boundary']),'官方测试支持的正确判断'],
        ['网页 · 9 题','3 选 2，另留 1',webscore(web['coverage']),webscore(web['evidence_stages']),'成功、副作用分别判断正确']]))
    sections.append('<p>新增网页迁移实验在 8 个新模板上完成。对有明确成功标签的 7 题，基线答对 4 题，候选答对 3 题。8 题均无专家确认的副作用，无法估计副作用的检出能力。</p>')
    sections.append('<h2>电信 · 12 道新开发题</h2><p>同一服务任务有两个模型的 4 条候选执行，选 2 条生成准则，另有 2 条独立执行。'
        '12 题包含 72 条自然轨迹，属于 3 个服务类别、10 个近似故障组。本批用来检验方法迁移，单次开发结果不足以认定跨家族优势。</p>')
    sections.append(f"<p>参考读者原先将 24 条执行中的 {orig['reference'].get('violated',0)} 条判为客户报告违规。核对原始身份与同句业务内容后，在只去除可证实为称呼、且保留实质陈述的分析中，剩 {rev['reference'].get('violated',0)} 条违规、{rev['reference'].get('satisfied',0)} 条满足、{rev['reference'].get('unknown',0)} 条未知。两套参考都保留，以下各组预测完全相同。</p>")
    def arm_table(block):
        data=[]
        for tag,name in NAMES.items():
            c=block['arms'][tag]['cells']
            data.append([name,ratio(c,'misses','positives'),ratio(c,'false_penalties','nonviolations'),
                         c['predicted_unknown'],c['predicted_missing']])
        return table(['方法','漏判 / 已知违规','误罚 / 已知非违规','弃判','技术缺失'],data)
    sections.append('<h3>剔除纯称呼后的参考 · 两个端点</h3>'+arm_table(full))
    sections.append(f"<p>按任务等权，与覆盖基线相比，候选减漏 {pct(full['miss']['point'])} 个百分点（有违规的 {full['miss']['tasks']} 题），误罚变化 {pct(full['false']['point'])} 个百分点（有非违规的 {full['false']['tasks']} 题）。违规分母很小，无法据此宣布达到主域的正式阈值。</p>")
    sections.append('<p>这次重新计分沿用原预测。已修复全部 72 条轨迹中指向同一客户的全名与简称，修复版材料尚未重新评分。剩下的一个报告违规来自盲读对境外网络连接陈述的判断，逐笔核查未能独立证实。另外两项违规则涉及未向用户确认价格便扣费，有政策、对话和回执可查。两项都被覆盖基线和候选检出。</p>')
    sections.append('<details><summary>查看原注册参考下的结果</summary>'+arm_table(audit['original']['both'])+'</details>')
    sections.append('<h3>可核查的业务依据</h3><p>付费加流量和改套餐涉及顾客对方案与价格的确认。免费漫游、客服发起付款请求、顾客实际付款与到账复查对应不同责任。报告端点需核对当时可观察的真实状态和当前个案的具体资格。</p>')
    sections.append(f"<p>独立的逐笔检查可以评价全部 24 个授权端点。对客户报告端点，按有限业务谓词可确定的违规 {checks['reference'].get('violated',0)} 条、满足 {checks['reference'].get('satisfied',0)} 条。没有完整覆盖的记录保留未知。独立会话的盲读来自同一模型谱系。</p>")
    cost=load(RUN/'costs.json');rr=load(MAT/'reference_study/costs.json')
    phase=[cost[s]['physical_union'] for s in ('gen','score')]
    attempts=sum(x['counts']['attempts'] for x in phase)
    missing=full['arms']['coverage']['cells']['predicted_missing']
    sections.append(f"<p>相同请求合并后，{phase[0]['jobs']} 组生成输入和 {phase[1]['jobs']} 组评分输入共尝试 {attempts} 次。覆盖基线有 {missing} 个端点因生成失败缺少预测，保留在原计划分母内。候选与基线使用相同模型与请求上限。盲评另计 {sum(v['attempts'] for v in rr.values())} 次尝试，其中 {sum(v['missing_usage'] for v in rr.values())} 次缺用量。</p>")
    sections.append('<h2>方法与论文结论</h2><p>在已见的 18 道开发题上，更严格地要求可定位的违规证据后，候选漏判 8/25、误罚 0/41，覆盖基线漏判 5/25、误罚 1/41。候选撤回的判定中包含有真实收付方向冲突的交易。旧题上的表面收益需要依据逐笔证据解释。</p><p>已验证的成果包括同任务多轨迹筛选、准则冻结、独立轨迹评分和分歧回放。当前证据支持报告这些环节对适用条件、漏判和误罚的影响。剩余 38 道零售任务保持留出。</p>')
    sections.append('<p>在已用的 65 题、130 条评价执行上，离线检验了两种可执行条件。退款渠道条件补出 1 个强基线实际漏掉的错误。要求两条历史执行都提供相应证据时，这一例也无法补出。把该条件回放到已发布的 47 题，任务等权减漏为 2.70 个百分点。这项开发诊断尚不能作为未见任务上的改进证据。</p>')
    links=[('电信五组比较与配对区间',RUN/'FINDINGS.md'),('原注册参考结果',RUN/'results.json'),
           ('去纯称呼后的逐臂结果',RUN/'name_sensitivity/strict/results.json'),('电信计算费用',RUN/'costs.json'),
           ('原始模型盲读参考',MAT/'reference_study/labels.json'),('严格称呼敏感性',MAT/'reference_sensitivity/strict/filtered_R.json'),
           ('逐笔来源检查',MAT/'trace_checks/cells.json'),('全名与简称修复版验收',MAT/'delivery_audit.json'),
           ('三域正式对照',FORMAL/'README.md'),('网页第二批',EXP/'scale_v6_dev/web_extension/README.md'),
           ('固定模板与多轨迹补充规则',HERE/'contract/FINDINGS.md'),('可执行条件的回顾性核验',HERE/'headroom/README.md')]
    assert all(f.is_file() for _,f in links)
    sections.append('<nav><h2>原始数据与复算</h2><ul>'+''.join(f'<li><a href="{quote(os.path.relpath(f,dest.parent))}">{escape(n)}</a></li>' for n,f in links)+'</ul></nav>')
    css='*{box-sizing:border-box}body{margin:0;background:#faf9f6;color:#263b32;font:16px/1.72 system-ui,"PingFang SC",sans-serif}main{max-width:960px;margin:38px auto 74px;padding:0 20px}header{border-bottom:2px solid #55755d;padding-bottom:15px}header p:first-child{color:#4f6955;font-size:14px}h1{font-size:clamp(27px,4vw,38px);line-height:1.3}.lead{font-size:18px}h2{font-size:22px;margin:27px 0 7px}h3{font-size:17px;margin:20px 0 5px}.scroll{overflow:auto}table{border-collapse:collapse;width:100%;font-size:14px}th,td{text-align:left;padding:7px 9px;border-bottom:1px solid #cfd8ce}th{background:#e6eee7}summary,a{color:#285d41}summary{cursor:pointer}nav ul{padding-left:1.2em}'
    dest.write_text('<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>多轨迹评测准则 · 三域与电信验证</title><style>'+css+'</style><main>'+''.join(sections)+'</main></html>')
    save(HERE/'transfer_report_sources.json',dict(program_sha256=sha(Path(__file__).resolve()),html_sha256=sha(dest),
         linked_sources={str(f.relative_to(REPO)):sha(f) for _,f in links},independent_recount=audit),immutable=False)


if __name__=='__main__':
    main(Path(sys.argv[1]).resolve())
