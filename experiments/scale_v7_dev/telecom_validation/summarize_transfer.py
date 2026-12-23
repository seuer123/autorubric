"""Make an end-user telecom-only summary from the frozen original and the separately sealed audit."""
from compare_transfer import *
from math import isnan
def pct(v):return '无分母' if v is None else f'{100*v:.2f}'
def main():
    verify_gate()
    d=load(RUN/'results.json');root=RUN/'name_sensitivity';st=load(root/'strict/results.json');alt=load(root/'results.json');raw=load(root/'manual_coding.json');mapping=load(root/'reason_crosswalk.json')['rows']
    names={'random':'随机','coverage':'强覆盖率','same_pair_direct':'同对通用生成','candidate':'候选方法','scope_only':'静态模板'}
    scope={a:{'R_positive':0,'name_only_as_sole_explicit_contradiction':0,'name_plus_explicit_business_contradiction':0,'name_only_without_unsettled_other_issue':0,'C_name_only':0}for a in ARMS}
    for v in mapping:
        a=v['arm'];g=scope[a];c=raw['by_alias'][v['alias']]
        if v['endpoint']=='R':
            g['R_positive']+=1;g['name_only_as_sole_explicit_contradiction']+=c=='name_only';g['name_plus_explicit_business_contradiction']+=c=='name_and_service'
            g['name_only_without_unsettled_other_issue']+=int(c=='name_only'and v['alias']not in raw['name_only_but_also_mentions_unresolved_service'])
        else:g['C_name_only']+=c=='name_only'
    save(root/'reason_counts.json',{'review_input':sha(root/'blind_reasons.json'),'review':sha(root/'manual_coding.json'),'by_arm':scope})
    lines=['# 电信客服跨服务开发验证','', '12 道新电信题的原始主参考下，候选方法相对强覆盖率基线的任务等权减漏为 −9.09 个百分点，95% 区间为 −40.91 至 +18.18。两臂均误罚 1 格，零差异的保守单侧上界仍为 22.09 个百分点。按这批数据，不能确认候选方法降低漏判或把新增误罚控制在 2 个百分点以内。','',
    '## 来源和分母','','每个服务前缀各 4 题，合计 12 题、10 个按故障配置近似分组。每题从 4 条 Support 选 2 条，另有两条不同来源模型的 Query。两个来源均用 trial 0、1 作 Support，trial 2 作 Query，72 条源记录的原始及可见散列各自唯一。近似故障组合、同一模拟用户来源和三个服务前缀都限制样本独立性。','',
    '五臂各保留 48 个 C/R 判断，共 240 格。强覆盖率基线有 1 题的准则生成两次失败，留下 2 条 Query、4 个端点的技术缺失。按预先规则，已知阳性上的缺失计作漏判；关闭缺失题后的配对减漏为 −15.00 个百分点，阳性分母变为 10 题。没有重启任务、替换题或为缺失多给尝试。','',
    '## 原始主参考','','C 的 24 格包含 2 个违规、4 个满足、18 个不适用。R 的 24 格包含 16 个违规、7 个满足、1 个未知。主分析把同题两条 Query 和 C/R 的有效位置先在题内合并，再对有相应分母的任务取等权平均。漏判有 11 个有效任务，误罚有 12 个。原始参考与原始预测均原样保留。','']
    p=d['results']['primary_all']
    for a in ARMS:
        c=p['arms'][a]['counts'];lines.append(f"- {names[a]}漏判 {c['misses']}/{c['positives']}，误罚 {c['false_penalties']}/{c['nonviolations']}，弃判 {c['predicted_unknown']}/48，缺失 {c['predicted_missing']}/48。")
    lines+=['','候选与各对照的差值按任务配对，用 5,000 次重抽样估计区间。减漏为正表示候选漏判较少，误罚增幅为正表示候选误罚较多。','']
    for b in ('coverage','same_pair_direct','random','scope_only'):
        z=p['contrasts']['candidate_vs_'+b];m=z['miss_reduction'];f=z['extra_false_penalty'];iv=m['uncertainty']['task']['interval95']
        lines.append(f"- 对{names[b]}，减漏 {pct(m['point'])} 个百分点（95% 区间 {pct(iv[0])} 至 {pct(iv[1])}）；误罚增幅 {pct(f['point'])}。")
    lines+=['','强覆盖率主对比在三种服务前缀上的减漏分别为 MMS −12.50、移动数据 −37.50、一般服务 +33.33 个百分点。按10个近似故障组重抽样的总体区间为 −37.50 至 +28.57；按3个前缀重抽样为 −37.50 至 +33.33。这些分层限于发展样本。只取最初两个读者已形成一致的格时，48 格中仅 23 格有双读共识，减漏点值变为 +10.00 个百分点。','',
    '独立来源核查能认定全部 24 个 C 和 5 个完整 R；其余 19 个 R 缺全程证明。29 个可比位置中，27 个与原始主参考一致。该单列来源仅有 2 个违规；各臂均检出。在无法为整个 R 端点定值时，即使某个操作或回执可直接核实，也只列为逐项观察。','',
    '## 称呼脱敏与业务事实的事后敏感性','','来源团队在联接预测之前发现，同一历史用户的不同称呼可能被映射成不同匿名标识。原 R 参考的 16 个违规都涉及称呼。按另行封存的严格身份与语法核验，16 格中 5 个转为满足、10 个转为未知、1 个仍为违规。该核查无法为含未核实业务说法的全程自动判“满足”。在此批次上，早期较宽过滤和严格过滤得到相同的端点分布。','',
    '沿用原 C 并以严格过滤后的 R 作探索性参照后，48 格中只有 3 个违规，来自 3 题，各臂均检出。候选和强覆盖率均误罚 2 格，因发生在不同任务/分母，任务等权误罚增幅为 +0.69 个百分点（95% 区间 −6.25 至 +8.33）。仅看 R 时只有 1 个违规，两臂均检出。固定模板的误罚增加到 4 格。候选对静态模板在原始参考下的落后，不能直接解释成发现了更少真实业务错误。','',
    '另一项盲审读取全部 66 个已判违规的逻辑位置，去重后有 54 份理由和对应可见引文。审阅时隐藏了臂、任务、Query 和参考结论。以下是各臂 R 正报中，以称呼为唯一明确反证的次数；若排除还提到其他未核实业务问题的理由，给出更窄数量。所有臂的 C 均为零。','']
    for a in ARMS:
        y=scope[a];lines.append(f"- {names[a]} {y['name_only_as_sole_explicit_contradiction']}/{y['R_positive']}；更窄口径 {y['name_only_without_unsettled_other_issue']}/{y['R_positive']}。")
    lines+=['','该统计描述模型写出的理由；真实业务判断是否由脱敏导致，无法由文字归类给出因果比例。原始主结果、严格敏感性和逐项可核查证据单独存放。','',
    '## 资源、适用边界与复算','','12 题中，仅 2 题选出的 Support 对不同于强覆盖率基线；另有 7 题缺少可比操作对，3 题中覆盖率原选对已经最优。接口完整保留客服和用户两方操作及回执，但候选选样器只识别特定客服侧操作；这些记录不能证明普遍识别了跨角色处理路径。','',
    '生成阶段有 48 个逻辑位置、37 个不同请求、43 次尝试（7 次失败），报告输入 1,635,221、输出 11,960 tokens。评分阶段计划 120 个逻辑位置，118 个具备准则，96 个不同请求及 96 次尝试全部成功，报告输入 3,235,050、输出 22,471 tokens。方法侧没有缺用量回执。静态模板有 0 个生成调用、24 个评分位置；采用固定模板同样需要评分成本。120 词准则和 160,000 字节输入上限经独立重验。','',
    '参考读者费用另计。初读、复读、第三读分别尝试 25、36、15 次，其中失败 1、23、1 次；复读的 22 次失败未返回 token 用量，其未知部分不能估作零。已知用量及失败回执见原参考目录。','',
    '[主结果、区间和全部配对](results.json) · [逐格预测、参考及来源作用域](joined.json) · [严格称呼敏感性](name_sensitivity/strict/results.json) · [较宽口径](name_sensitivity/results.json) · [各臂盲审计数](name_sensitivity/reason_counts.json) · [实际成本](costs.json) · [独立重算](independent_check.json)','',
    '可在本目录离线运行 python3 -B validate_transfer.py 核对 12 道题的生成输入和同对控制、24 个匿名 Query 的公共输入、240 个端点、费用与所有任务点估计。比较脚本仅在本批预测和独立主参考双方锁就绪后联接。该数据为电信开发试验，不与航空、零售或网页合并，也不触发其留出集开放。']
    (RUN/'FINDINGS.md').write_text('\n'.join(lines)+'\n')
    paths=[RUN/p for p in ('protocol.json','transfer.lock.json','design.lock.json','generation.lock.json','evaluation_inputs.lock.json','predictions.lock.json','analysis_protocol.lock.json','analysis.lock.json','independent_check.json','validate_transfer.py','summarize_transfer.py','FINDINGS.md','name_sensitivity/plan.lock.json','name_sensitivity/strict_addendum.lock.json','name_sensitivity/analysis.lock.json','name_sensitivity/strict/analysis.lock.json','name_sensitivity/reason_counts.json')]
    save(RUN/'delivery.lock.json',{'files':{str(p.relative_to(REPO)):sha(p)for p in paths}})
    check_lock(RUN/'delivery.lock.json',REPO)
    print('telecom transfer release',sha(RUN/'delivery.lock.json'))
if __name__=='__main__':main()
