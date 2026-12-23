# AutoRubric 同题轨迹选择与准则修订实验

本目录对应《基于执行轨迹的智能体评测准则生成方法设计与实现》第三至第六章。每题九条历史、一条独立待评执行。客服 105 题，网页文字终答 136 题，Django 80 题。整题判断总分母为 321。不同条件使用相同待评记录，复测不增加样本量。

## 主要结果

| 比较 | 前者判对 | 后者判对 | 改对与改错 | 准确率差与逐题配对 95% 区间，单位为百分点 |
|---|---:|---:|---:|---|
| 预定主比较 Dg 与 J | 231 | 228 | 16 / 13 | +0.93，−2.18 至 +4.36 |
| 原定换批复测 Grep 与 Jrep | 231 | 231 | 14 / 14 | 0.00，−3.12 至 +3.12 |
| 有条件修订 Dg 与分歧初稿 D | 231 | 224 | 7 / 0 | +2.18，+0.62 至 +4.05。四项校正后 p 为 0.0625 |
| 首轮直接采用分歧修订稿 Dx 与 J，探索性 | 241 | 228 | 22 / 9 | +4.05，+0.62 至 +7.48 |
| 复用原分歧修订稿 FX 与 Jrep，探索性 | 241 | 231 | 18 / 8 | +3.12，0.00 至 +6.23 |
| 重新修订有反馈 FT 与隐藏反馈 FM，探索性 | 241 | 226 | 19 / 4 | +4.67，+1.87 至 +7.79 |

单模型五次与五模型各一次分别有 106 和 170 道题同时含有成功和失败样例，差值为 19.94 个百分点。按题保留全部已观察分歧及状态，写作材料由 1,605 条变为 856 条，摘要字符数减少 40.82%。选样阶段仍读取九条历史。四条内部核对记录只支持选择版本，独立执行上的分数才用于与评委基线比较。上述差异未证明保守版本稳定优于强评委。

补充实验在原有 321 道题上使用相同评委、复测分批与五条写作样例。重新修订的两组只改变五条历史验收反馈是否可见。有反馈组比隐藏反馈组在客服、网页和代码分别净增 2、9、4 题，合计净增 15 题。两组清单不同的 177 题中改对 16 道、改错 3 道，清单相同的 144 题中改对 3 道、改错 1 道。重复评分有波动，不能把全部差异归因于改稿内容。原分歧修订稿与原随机修订稿换批后分别判对 241 和 239 题。详见 follow_scores.csv、follow_pairs.csv 与 follow_changes.csv。补充比较没有使用新的独立测试集，未经多重校正。

## 只复算结果

使用 Python 3.13.4 和 NumPy 2.5.5。已安装 NumPy 时，直接运行最后一行即可。复算本身不联网，不需要模型账号，在临时目录生成结果，逐字节核对 26 张报表。

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -B replay.py
```

仅检验选样和动态规划时，使用 `python3 -B enumerate_sets.py`、`python3 -B verify_dp.py --test` 及 `python3 -B verify_dp.py`，只依赖 Python 标准库。这三条命令直接在当前目录更新选择诊断表。不要使用 Python 的优化开关，它会关闭检查断言。

## 表格怎么读

| 文件 | 主要字段与含义 |
|---|---|
| `signals.csv` | 每行一题。votes 从左到右对应九条历史，用竖线分隔候选条件。1 为通过，0 为未通过，? 为证据不足。outcomes 是核对用的历史结果。nonempty 只在代码任务标记是否提交修改。lengths 为各摘要字符数。 |
| `selection2.csv` 至 `selection5.csv` | 同一题不同预算下各组选择。t13589 表示第 1、3、5、8、9 列。d 为区分的候选对数，c 为已见状态数，hist 为可核验成败共现，ne 忽略空补丁。nopt 只按分歧对数计同分，两个目标都相同的组合数另见 tie_details。 |
| `tie_summary.csv`、`history_pairs.csv` | 前者在同题全部最优组合内均匀平均，后者按实际选择比较。后者数值的单位为百分点，ignore_empty=1 表示空修改不提供历史反例。 |
| `adaptive_selection.csv`、`solver_checks.csv` | 按题保留两类完整信息的最小条数。shortest 是用动态规划得到的同条数、同覆盖最短字符数，模型评测沿用原选集。 |
| `certificates.csv` | 每道题保留全部已观察信息的下界证明，含权重、各列权重和、最小可行组合。任一行的证明可按 certificate_note.md 直接复查。 |
| `predictions.csv`、`references.csv` | 以 key 一一关联。预测 1 代表评委判通过，target=1 代表真实执行通过。两者相等表示评委判对。 |
| `decisions.csv`、`gate_counts.csv` | 每题分别对分歧组和随机组核对四条内部记录。accepted 是主规则，weighted 是补充权重，二者均在关联待评标签前计算。 |
| `scores.csv`、`comparisons.csv` | 正确数、误放、误拒及同题差值。a 相对 b 的 win 和 loss 分别为改对和改错。lo、hi 是按题重抽区间，family_lo、family_hi 是分领域整组重抽区间，报告 10,000 次重抽。仅四项预定次比较作 Holm 修正，分组情况只作描述。 |
| `rubric_audit.csv`、`rubric_scores.csv` | 由同型号模型在独立上下文拟定并匹配参考义务。macro 是逐题比例的平均，coverage 是合并要求后的比例。两者均不代表人工标注准确率。 |
| `evidence_audit.csv`、`delivery_effects.csv` | 检查原始步骤或最终交付物相同的同题执行。剔除任何交付物相同的题后重算主比较。 |
| `rule_ids.csv`、`propagation.csv` | 按清单文本和顺序计算校验值，逐题比较样例、清单与最终判断在哪一步出现不同。 |
| `partition_summary.csv` | 补充考察写作五条与剩余四条是否各有至少一次成功和失败。feasible 是可同时满足的题数上界，仅作历史诊断，不进入选样。 |
| `changed.csv`、`error_directions.csv`、`repeat_counts.csv` | 主比较不同判决的全部题目、误放和误拒的变化、两轮换批判断之间的交叉计数。 |
| `call_log.csv`、`usage.csv`、`costs.csv` | 按请求、阶段及环节汇总的实际开销。缓存输入是输入的一部分，推理词元是输出的一部分。同一调用可能列在多个组合中，不能重复相加。没有回报用量的失败尝试另行计数。 |
| `provenance.csv`、`provenance.json` | 各阶段每题来自哪个批次或哪份复用输出，包含原请求和响应的校验信息。 |

## 补充记录

* `FOLLOWUP.md` 与 `follow.lock` 记录看到首轮结果后固定的诊断。对应的预测、清单散列、原始调用索引和用量另存为 `follow_*.csv`。固定的原分歧初稿、原分歧修订稿和原随机修订稿完整复评分依次为 FD、FX、FR。用相同初稿和修订指令重新编写，两组只改变历史成败信息是否可见，FT 为有反馈，FM 为全部隐藏。复用同题同批的 Jrep 和 Grep。补充比较为探索性分析，不能独立验证对新题的泛化。
* `follow_scores.csv`、`follow_pairs.csv` 和 `follow_changes.csv` 分别统计补充实验准确率、配对改判及相同清单的评分变化。first 与 post 两组比较的直接评委是 J 与 Jrep。no_answer_hint 和 no_qa_flags 根据首轮分歧修订稿识别的潜在风险删题，不能解释为新增清单受过内容审查。
* `format_check.csv` 和 `format_scope.md` 记录网页文字格式检查。clean_text 和 clean_web 分别排除格式敏感项后的所有任务及网页任务。未改变任何一条验收记录。
* `case_evidence.csv` 是表 6-11 全部七道改判题的核对摘要。程序题对照测试日志，网页题回查参考关键词，客服题分别核对结果和业务制度。只提供必要的核对意见和来源校验值。原始日志留在本机。离线程序能核对案件对应、改判方向及汇总正确性，不能从校验值恢复原文。

## 首轮 22 个评测条件

| 代号 | 定义 |
|---|---|
| J、T | 强模型直接判断、仅公开题面生成清单 |
| S、M | 单模型五次、五种模型各一次 |
| R、C、D | 固定随机、最大状态覆盖、先最大分歧再最大状态覆盖，均选五条 |
| U | 全部九条无标签历史加一次反思。清单内容审查中 U 表示初稿、Ux 表示反思稿，评测表 U 对应 Ux |
| Rx、Dx | 采用一次带反馈的修订稿 |
| Rg、Dg | 经保守规则接纳或拒绝修订。Dg 相对 J 为预定主比较 |
| Rw、Dw | 按参考覆盖、误放、误拒和长度合成分数决定版本 |
| R2、C2、D2 | 两条预算，只评初稿 |
| Ra、Ca、Da | 按题确定可保留完整信息的条数，在相同条数下应用三种选法，只评初稿 |
| Jrep、Grep | 分别对 J 和 Dg 更换同批题目后再次评测 |

## 恢复完整模型流程

[公开轨迹集](https://github.com/adamscare/autorubric-local-experiments/releases/tag/trajectories-v1) 共有 14,770 条。压缩包校验值为 `e038769c1f74c5ceb5f3fd3188e1133c0088e567652e2714ef7d00f554664c5a`。本实验沿用相邻目录 trajectories_v1_20261214 的展开记录与验收表、paired_v2_20261214 的固定样本和待评证据、reference_contrast_20261214 的任务族及 codex_review_20261214 的既往接触标记。独立复算包未分发原始对话、补丁、网页或模型请求全文。

生成与评测脚本会调用已登录账号的指定模型并消耗用量。只检查已有数字请使用上方离线复算命令。完整重跑需先准备相邻目录及相应的私有输入，在独立目录保存新输出，避免覆盖本轮预测封存文件。新生成的矩阵或样例集合可能与归档清单的散列不同。归档校验命令会将这种差别报告为不一致。全新运行应将新生成的 adaptive_selection.csv、signals.csv、solver_checks.csv 分别登记到新一轮的 expanded.lock、audit.lock、dp.lock，保留原运行的锁文件和所有脚本散列。提示及输出约束见 `prompts.py`、`stages.py`、`quality.py`。示例为分阶段的串行顺序，实际实验同时处理了相互独立的批次。仅题面条件在网页生成结束前，用 ready_t.py 将已齐备且不含复用记录的航空、零售、代码批次提前送评。完整流程随后校验输入、结构及模型一致，再读取缓存。

```sh
export PYTHONDONTWRITEBYTECODE=1
export WORKERS=2
python3 materials.py
python3 labels.py
python3 batchio.py map,ref,direct,genT
python3 history_eval.py
python3 hist_release.py
python3 adaptive.py plan
python3 enumerate_sets.py
python3 coverage_equivalence.py
python3 verify_dp.py
sh run_primary.sh
python3 small.py
python3 adaptive.py run
python3 repeat.py
python3 quality.py
python3 certificates.py --test
python3 certificates.py
python3 feedback.py
python3 tracecheck.py
python3 sourcecheck.py
python3 rule_ids.py
python3 collect.py freeze
python3 feedback_check.py
python3 partitions.py
python3 collect.py score
python3 analysis.py
python3 extra_stats.py history
python3 extra_stats.py final
python3 delivery_stats.py
python3 propagation.py
python3 costs.py
python3 audit_results.py
```

整批请求按固定题号与领域分组。首轮同一阶段中逐题输入、提示、输出约束和模型一致时复用首份有效结果。只读脚本 `tracecheck.py` 会重建任务输入并核对本机原始响应，离线包中的 `audit_results.py` 则在无需原文的条件下交叉检查分母、判决、检验、版本选择和汇总。模型回包有随机性，重新调用可能得到与本轮不同的清单。重新运行不会改变原定主比较。方案和改动时点见 PLAN.md、protocol_extension.md、SCOPE.md、ADDITIONAL.md、ADAPTIVE.md、audit_scope.md、dp.md、evidence_scope.md、recovery.md 及 runtime_notes.md。

## 补充实验的运行顺序

归档目录的 `follow.lock` 对应首轮预测校验表和原有换批文件。原始记录齐备时，运行 `python3 follow.py check` 检查两种修订输入，再用 `python3 follow.py run` 完成重新修订与五种评分。这个运行命令调用指定模型。补充实验有自己的缓存，原主要比较保持不变。以下核对步骤只在本地执行。

```sh
python3 case_evidence.py
python3 format_check.py
python3 follow_freeze.py
python3 follow_stats.py
python3 independent_check.py
```

重新调用的结果可能发生变化。任何新实验应在独立目录另行记录所用的程序与输入版本，旧实验的封存文件只用于复核旧结果。独立压缩包的检验入口是 `python3 -B replay.py`。不提供个人账号、认证资料、原始执行全文、模型对话缓存或完整测试环境。
