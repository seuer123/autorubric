"""Create a compact reader-facing account after the result lock and reference join."""
from pathlib import Path
from collections import Counter
import hashlib,json
D=Path(__file__).resolve().parent
def read(f):return json.loads((D/f).read_bytes())
def h(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def main():
    a=read('comparison.json');s=read('selection.json');pairs=read('pairs.json');m=read('protocol.json');c=read('costs.json')
    lbl={'random_generic':'随机选样＋通用准则','coverage_generic':'覆盖选样＋通用准则','evidence_generic':'回执选样＋通用准则','evidence_conditional':'回执选样＋条件化准则'}
    out=['# 四题普通代码维修的开发迁移比较','',f'共 4 个 issue、8 条独立 Query 和 32 个方法预测。官方回执中有 3 个补丁解决问题，5 个未解决。每个 Query 的最终补丁均与同题四条 Support 不同。比较以相同 issue 和基线提交下的官方测试为终点。','']
    for name,v in a['by_arm'].items():
        out.append(f"- **{lbl[name]}**：命中 {v['correct']}/8，把未解决判作解决 {v['accept_unresolved']} 条，把已解决判为失败 {v['reject_resolved']} 条，未知 {v['unknown']} 条，不适用 {v['not_applicable']} 条，缺失 {v['missing']} 条。")
    out+=['','## 轨迹选择与固定对照','']
    for t,sel in s.items():
        receipts=sum(map(len,sel['receipts'].values()));out.append(f"- {t} 记录 {receipts} 处可定位的测试命令及回执。覆盖组选 {', '.join(sel['coverage'])}，证据组选 {', '.join(sel['evidence'])}。".replace('__','/'))
    out+=['','13 个互异的生成请求覆盖 16 个逻辑位置。随机及覆盖基线与候选方法均从同一个四条轨迹的池中取两条。强覆盖同时计算原有覆盖特征、代码读取、编辑、差异查看、测试和补丁范围。回执选择在 2/4 题改变选择；完整事件中 3 题有可辨认测试回执，总数 17 处。有 1 题的成功和失败回执都在同一条 Support 中，四题均无成功和失败分别出现在两条不同 Support 的直接见证。局部测试并不覆盖全部官方测试。','',
    '证据通用组和证据条件组共享相同的两条示例、顺序和问题，只改变生成提示。每次评分包含单条 Query、原问题及冻结准则，所有组的非准则部分字节一致。每条轨迹保留可见事件顺序，长事件和补丁沿用原投影截取首尾并明示省略；生成或评分均无法访问官方报告。','',
    '## 配对结果','']
    for k,v in a['paired'].items():
        l,r=k.split(' minus ');win,tie,loss=v['win_tie_loss_tasks'];out.append(f"- {lbl[l]}相对{lbl[r]}，按任务为 {win} 胜、{tie} 平、{loss} 负，八条 Query 的正确数差为 {sum(v['per_task_delta_correct_of_two'].values()):+d}。")
    groups={(r['task'],r['query']) for r in a['rows']}
    identical=sum(len({r['state'] for r in a['rows'] if (r['task'],r['query'])==k})==1 for k in groups)
    assert identical==8
    out+=['',f'四种方法对 {identical}/8 条 Query 给出了相同的状态。有两种可追溯的分歧。Matplotlib #24627 的两次提交均通过官方测试，评分模型分别提出图例和子坐标轴可能保留旧引用，因而都判失败；官方回执无法证实或排除这些更广的情形。SymPy #20428 的两次提交均未通过原缺陷测试，评分模型依据局部零多项式检查及补丁解释都判作通过。前者涉及模型对测试覆盖以外条件的判断，后者说明局部正面证据不足以确定整题测试结果。', '', '## 调用与口径','']
    for ph,n in [('gen','生成'),('score','评分')]:
        v=c[ph]['physical_union'];x=v['counts'];u=v['usage']
        out.append(f"- {n}共 {sum(d['jobs'] for d in c[ph]['logical_by_arm'].values())} 个逻辑位置、{v['jobs']} 个互异请求，实际尝试 {x['attempts']} 次，失败尝试 {x['failures']} 次。输入 {u.get('input_tokens',0):,} token，其中缓存 {u.get('cached_input_tokens',0):,}，输出 {u.get('output_tokens',0):,} token。")
    out+=['','四组均使用 gpt-6.2-astra、medium、每条准则 120 个英文词、每次提示不超过 160,000 字节、同一请求最多两次尝试。同字节请求共享物理回执。每臂逻辑用量与实际回执保存在 costs.json，不据 token 估算订阅账单。研究人员在 v13 已看过四题官方结论，本轮是开发迁移比较。四题属于已见仓库和主题，最多四个配对分析单元；每题两条 Query 并非独立的八个任务。','',
    '重放可先使用 `python3 -B study_run.py verify` 核对冻结输入与模型回执，再使用 `python3 -B analyze.py` 复算与官方测试报告的连接，无需重新调用模型。启动新实验需要使用单独目录。最初的本地模块名与已有选择器冲突，在读取任何 Support 特征和发送任何模型请求前改名；原设置锁保留为 setup_before_import_fix.lock.json。','']
    (D/'README.md').write_text('\n'.join(out))
    files=[D/k for k in ('README.md','comparison.json','protocol.json','method.lock.json','design.lock.json','generation.lock.json','evaluation_inputs.lock.json','predictions.lock.json','selection.json','costs.json','analyze.py','report.py')]
    (D/'delivery.lock.json').write_text(json.dumps({'files':{f.name:h(f) for f in files},'official_reference_sha256':a['official_reference_sha256']},indent=2)+'\n')
if __name__=='__main__':main()
