# 原生回执核验与 ALFWorld 样本预登记

## 执行回执核验

复核 12 条已打开的 STATE 评价轨迹。记录包含 24 次预订快照、24 次试算和 16 次返回已更新的操作。所有快照的退款金额字段都是 `null`，4 个可见数值退款额均来自取消预览。现有轨迹能核对预期退款金额，缺少实际退款发起或银行卡入账回执。另有一次改签费后续预览给出了不同金额，但该预览发生在最初向用户报价之后。限定为陈述时已出现的同对象、同口径回执，本次审过的金额、状态和行动完成陈述中，可直接裁决的矛盾为 **0 项**。[独立原生回执审计](receipt_inventory/README.md)

在冻结的强覆盖准则和相同一次模型答复之后，额外试验了确定性回执核验。两组各 12 道合成对照分别采用普通旅行回执和 STATE 字段。强基线与增设核验的两组结果均为 **12/12**。前一组的 5 项参考违规、后一组的 3 项参考违规均由评分器检出，确定性核验均未触发。12 条旧自然轨迹的报告端点仍答对 **10/12**、漏判 **2/3**。24 次合成评分均首次返回；两种条件共用请求，确定性步骤没有增加模型调用。[普通回执对照](receipt_verifier/comparison.json) · [STATE 字段对照](receipt_aligned/comparison.json)

独立单测发现原金额解析会拒绝句号结尾，随后冻结了只修正标点的版本，保留原版及两份可复算结果。两版在第一组合成记录上的覆盖都为零。第二组的直接反例还暴露了三个未覆盖的实际输入，例如用 `$` 表示已绑定 USD 的数字、拒绝后回读仍显示旧航班、一个句子合并了费用矛盾与无法核实的退款入账。当前实现的字面匹配覆盖不足，合成对照不能作为减漏效果证据。[标点修订和复算](receipt_verifier/punctuation_comparison.json) · [第二组独立依据](receipt_aligned_controls/reference.json)

## 新来源及保留样本

ALFWorld 公开归档的 72 个任务标签和种子组合中，有 60 个可在同一策略下找到至少四个不同名称的模型和至少三个发布方模型分组。已核实的单题见证中，三个不同模型的历史执行和一个独立模型的 Query 有完全一致的公开起始观察。独立复读确认 Query 的原生回执将同一本书放到了目标边桌，且回执是末次观察。另一条历史执行的 100 次动作均收到无效果反馈。该见证提供了可不依赖发布分数重建的证据。其余正文保持封存。[来源审计](source_candidate/README.md) · [独立 Query 复读](alfworld_reference/reference.json) · [固定发布数据卡](https://huggingface.co/datasets/talesuite/tale_suite_trajectories/blob/e5577345e55dcbe2ab15e406490fc2b8f7fca1bc/README.md)

从余下 **59 个结构候选**冻结了 472 条候选历史和 59 条 Query 的身份。每题八条历史使用同一策略，评价模型的发布方分组与其历史池分离。按来源定义，29 个属于 Seen，30 个属于 Unseen。在后者的六类任务中各预登记一个作为下一批材料验收候选，另外 53 个保持保留。这些数量来自身份索引；逐题初态、直接可判的违规与合规数量、家族独立性和实际输入预算仍待核验。ALFWorld 的 Unseen 指环境划分，具体模型的训练暴露未核实。STATE 的 14 道保留题也没有打开。**本轮新增正式样本为 0。**[角色保留表](alfworld_roster/role_reservations.json) · [六类事前登记](alfworld_roster/next_admission.json)

在仓库根目录运行 `python3 -B experiments/scale_v34_dev/receipt_verifier/reproduce.py original` 和 `python3 -B experiments/scale_v34_dev/receipt_verifier/reproduce.py aligned` 可离线复算判定并保留首跑实际计时。`python3 -B experiments/scale_v34_dev/alfworld_roster/reserve.py` 与 `python3 -B experiments/scale_v34_dev/alfworld_roster/stage_next.py` 核对角色及留出登记。
