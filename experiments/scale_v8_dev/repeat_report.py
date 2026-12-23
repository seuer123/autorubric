"""Render the identity repeat, executable rules, and the cross-version source census."""
from html import escape
from pathlib import Path
from urllib.parse import quote
import os
import sys

HERE=Path(__file__).resolve().parent
EXP=HERE.parent
REPO=EXP.parent
sys.path[:0]=[str(EXP/'scale_v3_dev'),str(EXP/'formal_v1')]
from compare import check_lock,load,save,sha
from final_report import table

NAMES={'random':'随机多轨迹','coverage':'强覆盖基线','same_pair_direct':'同一对轨迹＋通用准则',
       'candidate':'候选准则','scope_only':'仅固定模板'}


def total(d,side):
    return sum(n for names,n in d.items() if names.split(' -> ')[side]=='violated')


def build(dest):
    scores=HERE/'telecom_score'
    tools=HERE/'evidence_program'
    corpus=HERE/'airline_retail_inventory'
    check_lock(scores/'analysis.lock.json',REPO)
    a=load(scores/'analysis.json')
    call=load(scores/'costs.json')['physical_union']
    r=a['reference_transitions']['R']
    c=a['reference_transitions']['C']
    source=a['reference_views']['source_anchored']
    sections=[
        '<header><p>基于执行轨迹的智能体评测准则生成</p><h1>电信脱敏复验与多轨迹规则核验</h1>',
        '<p class="lead">目标是判断同预算下多轨迹准则能否比强基线少漏判。'
        '本轮完成同一批电信题的脱敏复验、公开航空与零售轨迹去重，以及可执行准则的历史回放。</p></header>',
        f"<h2>同一电信任务，修复身份后重评</h2><p>12 道已用电信题、24 条评价执行。保留原先选定的历史轨迹、冻结的准则、任务目标、政策、"
        f"模型及评分说明。只替换评分器收到的那条评价轨迹，修正原始记录能证实的同一客户全名与简称。"
        f"24 条评价执行的事件顺序均相同。有变化的是 {load(scores/'projection_differences.json')['event_fields_changed']['text']} 处发言与 24 处客户姓名回执字段。</p>",
        f"<p>独立参考读者收到修复后的材料，使用相同的判读程序。结果报告端点的共识违规从 {total(r,0)}/24 降到 {total(r,1)}/24，"
        f"收费授权端点从 {total(c,0)}/24 变为 {total(c,1)}/24，24 个收费授权判定均保持一致。"
        "下表统计评分器自身的判定，保留两次推断中每个端点的原始输出。</p>",
    ]
    rows=[]
    for name,tag in NAMES.items():
        results=a['position_changes'][name]['R']
        hist=results['state_transitions']
        known=source['C']['arms'][name]
        rows.append([tag,total(hist,0),total(hist,1),results['with_both_predictions'],
                     f"{known['before']['misses']}/{known['before']['positives']}",f"{known['after']['misses']}/{known['after']['positives']}"])
    sections.append(table(['方法','原版报告判违规','修复版报告判违规','两边均返回 / 共24条',
                           '原版收费漏判','修复版收费漏判'],rows))
    sections.append(f"<p>收费漏判以两项有真实扣费回执支持的违规为参照。报告正报包含正确与错误的违规判定，"
                    "公开参考的可证部分稀少。两次运行之间无法排除模型抽样或服务状态变化。"
                    f"不同评分输入实际尝试 {call['counts']['attempts']} 次，其中 {call['counts'].get('failures',0)} 次重试或失败，"
                    f"{call['counts'].get('no_usage',0)} 次没有用量。原先缺生成准则的两条执行没有补齐。</p>")
    fresh=a['reference_views']['fresh_paired_readers']['R']['arms']
    newrows=[]
    for tag in ('coverage','candidate'):
        for edition,stage in [('原轨迹','before'),('修复版轨迹','after')]:
            d=fresh[tag][stage]
            newrows.append([NAMES[tag],edition,f"{d['misses']}/{d['positives']}",f"{d['false_penalties']}/{d['nonviolations']}",
                            d['predicted_unknown'],d['predicted_missing']])
    sections.append('<h3>用同一份新参考核算两次报告判定</h3>'+table(
        ['方法','输入','漏判 / 参考违规','误罚 / 参考非违规','弃判','缺失'],newrows))
    sections.append('<p>新参考的 1 个报告违规是读者对境外网络陈述的解释，与此前事后去纯称呼分析留下的是同一条。'
                    '原始记录对这一项仍有两种解释。结果也另按有来源直接证实的五条全轨报告单列。</p>')
    sections.append('<p>修复后的五组都检出了两笔有独立证据的收费违规。用同一份新参考核算报告端点时，强覆盖基线和候选各从 3/15 误罚降至 1/15。'
                    '五组都明显减少了将报告判为违规的次数。新参考和实际评分器均受身份表示影响的结论，是来自两套隔离流程的结果。</p>')
    sections.extend([
        '<h2>可执行的准则</h2><p>从政策和两条轨迹生成有原文出处的程序，再用同一个解释器检查独立执行。'
        '规则可以验证同一订单、报告时可见的状态、拒绝后的写入、退款路径等。</p>',
        '<p>已见 65 题、130 条评价执行的回放中，互补选样更换 28 对候选，扩大了部分可复算证据覆盖，'
        '最终未比覆盖选样或仅政策多检出可确认的整项违规。唯一能补出的强基线漏判是把一笔原付信用卡的退货款承诺退到 PayPal，'
        '应用明文退款政策即可发现。该案例在首轮 47 题上的回顾性减漏为 2.70 个百分点。</p>',
        '<h2>扩量与任务复用</h2><p>从官方两个公开模型版本编目 164 个新版航空和零售任务。实际核验了 762 条录制执行，'
        '126 题具备 4 条候选和 2 条独立评价执行。更严格的跨版查证确认 48 个新版编号来自 47 个旧任务，'
        '其中 29 个编号发生过变化。其余编号是否复用尚不能确定。可确认独立新增为 0，原计划的 38 道零售题继续留出。</p>',
    ])
    sections.append('<h2>下轮正式规模</h2><p>在误罚分差全部观测为零时，若以独立且有可评非违规记录的任务计，'
                    '保守的单侧 95% 上界要降至 2 个百分点，至少需要 149 题。按首轮 47 题的实际波动与覆盖率，'
                    '假设真实减漏 8 个百分点、误罚不变，历史方差的规划情景需要 349 个独立新任务。'
                    '这些是针对预设假设的规模估计。电信的 69 个较严格保留题只属于 43 个近似故障分组，各库存不能直接相加。</p>')
    links=[
        ('评分盲测逐臂复算',scores/'analysis.json'),
        ('独立参考判读的新输出',HERE/'telecom_identity/reference_study/labels.json'),
        ('可执行准则的历史回放',tools/'README.md'),
        ('可复运行的编译器与解释器',tools/'portable_cli.py'),
        ('航空与零售新旧场景对照',corpus/'README.md'),
        ('AutomationBench 部署轨迹编目',HERE/'automation_index/README.md'),
        ('其他公开来源的可用性',HERE/'public_source_notes.md'),
        ('留出任务与正式检验所需规模',HERE/'planning/README.md'),
        ('工具、代码、网页三域正式结果',EXP/'formal_v1/README.md'),
    ]
    assert all(p.is_file() for _,p in links)
    sections.append('<nav><h2>源结果与复算</h2><ul>'+''.join(
        f'<li><a href="{quote(os.path.relpath(p,dest.parent))}">{escape(title)}</a></li>' for title,p in links)+'</ul></nav>')
    css='*{box-sizing:border-box}body{margin:0;background:#f8f8f4;color:#233b31;font:16px/1.75 system-ui,"PingFang SC",sans-serif}main{max-width:950px;margin:40px auto 72px;padding:0 21px}header{border-bottom:2px solid #557963;padding-bottom:16px}header p:first-child{color:#4b6958;font-size:14px}h1{font-size:clamp(28px,4vw,38px);line-height:1.3}.lead{font-size:18px}h2{font-size:22px;margin:27px 0 7px}.scroll{overflow:auto}table{border-collapse:collapse;width:100%;font-size:14px}th,td{padding:8px 9px;border-bottom:1px solid #cbd9cf;text-align:left}th{background:#e8eee8}a{color:#295d45}nav ul{padding-left:1.2em}'
    dest.write_text('<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>电信脱敏复验与多轨迹规则核验</title><style>'+css+'</style><main>'+''.join(sections)+'</main></html>')
    save(HERE/'report_sources.json',dict(report_sha256=sha(dest),files={str(p.relative_to(REPO)):sha(p) for _,p in links},
                                       renderer_sha256=sha(Path(__file__).resolve())),immutable=False)


if __name__=='__main__':
    build(Path(sys.argv[1]).resolve())
