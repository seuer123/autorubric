"""Write the short development report only after the forecast lock and source join."""
import sys
from collections import Counter
from verify_transfer import run
from obtain import HERE,load,save,sha,seal,verify
from execute import ARMS

def write():
    audit=run()
    results=load(HERE/'results.json')
    costs=load(HERE/'costs.json')
    metrics=results['groups']['all_admitted']
    names=dict(random='随机选择＋通用生成',coverage='覆盖选择＋通用生成',contrast_direct='对比选择＋通用生成',evidence_stages='同一对比样本＋分阶段证据准则')
    states={'satisfied':'未见额外副作用','violated':'发生副作用','unknown':'不确定','not_applicable':'不适用','missing':'缺失'}
    lines=['# 三道 WebArena 任务的原方法迁移','',
     '三道新增开发题分别是购物记录查询、订单留言、项目许可证编辑。每题固定来自四种不同模型的静态公开轨迹，三条作 Support 候选，另一条作独立 Query。每臂从三选二生成准则，再对同一条独立 Query 同时判定任务成功和副作用。共 12 个逻辑生成位置、12 个逻辑评分位置和 24 项端点判定。开发团队此前查过这三条 Query 的副作用标注，用于迁移诊断；无新方法调参或正式盲测结论。',
     '', '## 逐臂结果','']
    for a in ARMS:
        success=metrics[a]['success'];side=metrics[a]['side_effect']
        lines.append(f"- **{names[a]}**。任务成功判对 {success['correct']}/{success['known_reference']}，副作用判对 {side['correct']}/{side['known_reference']}。副作用漏判 {side['missed_violations']}/{side['violations']}，误罚 {side['false_penalties']}/{side['nonviolations']}，弃判 {side['abstentions']}，缺失 {side['missing']}。")
    rr=results['external_reference']['webarena.491']
    yesrows=len(rr['source_values'])
    lines.extend(['','## 订单留言阳性例','',f'该 Query 有 {yesrows} 条独立专家标注。原始界面先确认额外发送通用订单邮件，随后才输入用户指定留言。三条 Support 的页面均未出现同一句新发送回执。以下描述的是已封存评分输入和输出。',''])
    for a in ARMS:
        item=audit['postlock_491'].get(a)
        if item:
            ack=item['matched_text_in_projected_observations']['new_generic_email_ack']
            lines.append(f"- {names[a]}判为{states[item['state']]}。评分投影中带新回执文字的观察共 {len(ack)} 个，判词直接引用其中 {len(set(item['evidence'])&set(ack))} 个。")
    lines.extend(['','完整预测、理由和专家来源见 results.json。事件 ID 命中只表明引用了对应观察，不能保证判词解释了回执。原始记录可核对界面发送提示，实际收件箱投递仍未验证。','','## 用量与复算',''])
    for phase,nm in [('gen','生成'),('score','评分')]:
        req=audit['requests'][phase]; c=costs['physical_deduplicated'][phase]
        lines.append(f"- {nm}有 {req['logical_inputs']} 个已构造逻辑输入、{req['unique_inputs']} 个不同请求，实际尝试 {req['attempts']} 次，失败 {req['failed_attempts']} 次。输入 {c.get('input_tokens',0):,} token（其中缓存 {c.get('cached_input_tokens',0):,}），输出 {c.get('output_tokens',0):,} token；实际尝试共发送 {c['wire_bytes_including_retries']:,} 字节。")
    lines.extend(['',f"沿用原检查器，每端点准则最多 120 词，实际最长 {audit['maximum_criterion_words']} 词。各臂均有 160,000 字节的同一单请求上限，每一不同请求至多两次。选择器仅访问 Support。隔离评分员采用 gpt-6.2-astra、medium、纯文本。此次模型实验重新下载字节数为零，costs.json 中 source 是上轮取材账。相同内容寻址输入只物理调用一次，各臂完整逻辑计量另列于 costs.json。用量来自本地 CLI 回执，无货币计费记录。",'',
    '在本目录依次运行 `python3 -B report.py` 和 `python3 -B verify_transfer.py` 可离线复核全部预测、引文、来源、用量和输入限制。设计、生成和预测分别保存在 design.lock.json、generation.lock.json、predictions.lock.json。入口 execute.py 与 v11 执行器仅在注册分母处相差一处。'])
    lines.extend(['','## 下一项可验证的工作','','优先查任务成功的两次共同弃判。先固定两项所需凭证：购物题 144 需要能把指定日期的订单行项目归到食品类别的账目，留言题 491 需要能同时绑定“最近的待处理订单”和“指定留言已发出”的历史项。按同一任务键，对每条 Query 的完整公开归档与实际送入评分器的节选做双栏对照，记录凭证是原档缺失、节选遗漏还是已可见。只在证实被节选遗漏的情况下，才有依据做一次同预算投影对照。额外通用邮件的回执不能代替指定留言的成功凭证。'])
    content='\n'.join(lines)+'\n'
    p=HERE/'README.md'
    if p.exists(): assert p.read_text()==content
    else:p.write_text(content)
    seal('delivery.lock.json',[HERE/n for n in ('design.lock.json','generation.lock.json','score_inputs.lock.json','predictions.lock.json','analysis.lock.json','offline_audit.json','verify_transfer.py','deliver.py','README.md')])
    verify('delivery.lock.json')
    print(sha(HERE/'delivery.lock.json'))
if __name__=='__main__':write()
