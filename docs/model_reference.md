# 强模型银标准：独立要求、固定 Query 与盲映射

本轮使用指定的 `gpt-6-astra`、`high` 推理配置，建立 **强模型参考（model reference / 银标准）**。它替代本轮人工复核的执行步骤，不替代独立人工真值。输出指标始终叫“与模型参考的一致性”，不得改称人工准确率、金标准准确率或已验证的方法有效性。

实现位于 [strong_reference.py](../scripts/strong_reference.py) 和 [silver_metrics.py](../lab/silver_metrics.py)。银标准不进入现有人工指标模块，也不写回 Lab 的 task、annotation、rubric 或 run 对象。

## 事先固定的范围

正式测试计划包含全部 **8 个 test 任务**。每项任务按轨迹编号排序，固定选第一条 GPT 来源 Query 和第一条 Sonnet 来源 Query，共 **16 条 Query**。选定编号先落盘，再运行或查看主流水线的生成及评分结果。它是固定的来源分层子集，不是随机样本；不能代表所有模型或全部 64 条测试 Query。

每任务先从可见目标、原始政策及工具说明生成 **5 项关键原子要求 H1–H5**，共 40 个要求。主指标范围为 **5 项 × 16 条 Query = 80 格**，并按任务等权汇总。这里只评价这五项关键要求，范围外生成准则不会被自动判错，也不参与这个分母。因此结果不衡量整个任务的所有义务或完整 rubric 的覆盖率。

计划必须引用已有的主流水线冻结文件，并在这些 test 任务出现任何准则生成或评分尝试之前建立。主冻结的 Query 清单必须覆盖选中的一条 GPT 与一条 Sonnet；主流水线仍可评价全部 Query。`--split dev --task ...` 用于先做单任务流程试跑，其记录明确属于开发探索，不具有测试预注册地位。

## 五个隔离阶段

### 1. plan：只登记范围，不调用模型

计划文件保存任务与 Query 编号、可见材料、匿名事件映射、输入版本摘要、主冻结摘要及固定的参考重复规则。测试任务要求完整八项；不能只保留已经表现较好的任务。

Support、支持弱标注、候选要求、隐藏目标、奖励和参考答案不进入参考提示。原始任务摘要只用于版本检查。任务标题、来源模型及原始轨迹编号不发送给参考模型；完整 Query 中的自然语言仍可能保留文风或偶然身份线索，不能宣称实现了绝对盲法。

### 2. create-requirements：独立抽取并冻结五项要求

模型只看到可见目标、政策、工具和规范引文索引，尚未看到任何 Query、Support、候选 rubric 或评分结果。每项要求必须包含 `source_id`、适用条件与所需证据，系统将 `source_id` 还原为原文和位置。已有可见目标可能只是首轮请求，要求应保留条件，不能把某条 Support 后续才出现的信息提前套到所有 Query。

五项结构、引文存在性及文本重复检查通过后保存；全部任务完成后建立 `requirements_frozen.json`。源编号存在只能证明引文可定位，不能证明模型对规则的解释必然正确。

### 3. label：完整匿名 Query 的两次独立调用

每条 Query 的事件编号改为 E0001 等，保留完整可见文本、工具参数与结果，不截断或摘要。模型根据已冻结要求逐项输出满足、违反、不适用或证据不足，并给事件引用与理由。

两次调用输入完全相同，分别使用 `repeat_id=0` 和 `repeat_id=1`；第二次不接收第一次答案。**主参考永远使用 repeat 0**，repeat 1 只测稳定性。两次有分歧时不投票替换主参考、不删除难例，也不挑更有利的一次。第二次失败会降低覆盖调整后的一致性，并单列失败范围。

两次独立调用不是双人标注。相同模型具有相关错误，两次一致也不能证明判断正确；不同调用编号只能验证执行来源不同，不能证明统计独立。若第二次复用了第一次实际调用来源，指标会标记回放，不当作独立重复。

### 4. map：主流水线结束后，盲审语义对应

映射前，主参考标签须完成，稳定性复核须结束其预定尝试；主流水线所有预定组也须到达终态，包括失败的组。模型只看可见任务依据、冻结参考要求及匿名候选准则，**看不到方法、生成模型、Support、主评分结果或参考标签结论**。

对每个 H1–H5，选择一个义务、适用条件及判定含义完整对应的候选条目，或明确返回 `null`。部分对应、无依据或缺失不能强行映射。当前采用一对一完整映射，不把一个宽泛的合取条目复制成多个原子要求的正确判断。

完全相同的语义条目集合会规范化排序，并在相同任务与参考要求下只请求一次映射；原编号与方法名不进入缓存键的语义内容。多个方法复用这一结果时保留同一个原始调用编号。相同内容在不同任务或不同参考要求下不能任意复用。

映射阶段冻结参考标签文件摘要与候选集合，恢复同一映射阶段时要求这些内容保持一致。失败生成的组仍保留空候选位置，不能因没有可映射 rubric 而从指标中消失。

当前实现仍有两项完整性限制：计划摘要没有自动锁定参考脚本和银指标模块的代码；候选范围锁定评分编号，报告阶段却未自动核对同编号评分内容是否发生变化。本轮保持核心代码不再修改，已完成外围审计：参考代码与真实参考调用前的提交 `17816fe` 一致，63 个准则和 504 个评分共 567 个完整产物在快照与核验之间未变化。见[真实核验结果](../experiments/reference_audits/20261103T120935479455Z-verification-8d4999084c71012e.json)。强参考因服务错误未补全，盲映射没有启动，因此这不是映射完成后的核验。外围核验不能追认为最初调用前已有程序锁定，也不证明模型判断正确；未强制防护本身不等于已经发生实际污染。

独立辅助工具 `scripts/audit_reference_boundary.py` 将上述外围核对变为可重复执行的只读审计，不修改已经冻结的主流程和参考实现。主实验到达终态后、执行 map 之前取一次快照；report 完成后再核验。快照保存 master/已登记 shard manifest、主 freeze、reference plan，以及 manifest 绑定的完整 rubric/run payload，能发现“编号不变、内容被改”的情况。参考脚本与银指标代码按原始字节与 `17816fe` 比较；主 freeze 的代码摘要仍按 `run_pilot.fingerprints` 的 JSON 字符串口径核对，不与裸字节 SHA-256 混比。

```sh
python3 scripts/audit_reference_boundary.py snapshot \
  --manifest experiments/pilot_2919c38695cad628/manifest.json \
  --freeze-file experiments/development_freeze_v1.json \
  --reference-plan var/model_reference/test-astra-v1/plan.json
# map 和 report 完成后，替换为上一步返回的实际快照路径：
python3 scripts/audit_reference_boundary.py verify \
  --snapshot-file experiments/reference_audits/实际快照文件.json
```

非终态主任务、尚未尝试完的评测位置、未解决的 shard 执行异常会阻止正式快照；失败但已到终态的组仍保留固定位置。快照和每次 verify 摘要都使用新文件名且拒绝覆盖，位于 `experiments/reference_audits/`。这些命令不调用 API、不加载 `.env`、不写数据库。verify 不一致时退出码为 2；输入无效时为 1，不应继续把该次结果描述为“通过完整性核验”。

这补充了此前的外围校验，并未把补充记录伪装成事前自动锁定。`reference_integrity_v1.json` 是首批参考调用开始后的补充记录；它核对的是首批调用前已有的提交，二者时间必须分别说明。候选快照保留实际创建时间，只覆盖取快照至核验之间的变化；不能证明更早从未发生过修改，也不能证明模型标签正确。本轮真实快照和 verify 已完成并通过，时间位于主实验结束后、未启动映射的停止阶段；后续若恢复流程，仍需对新阶段重新核验。

### 5. report：离线计算银标准指标

报告不调用模型。主标签缺失或非法时，一致性指标不可用，不能回退到 repeat 1，也不能把空值补成 `unknown`。主参考完整后，候选缺失、映射缺失或不完整、运行失败、条目遗漏及非法证据均保留在固定分母中计错。

输出包括：

- 每任务四态一致率，再对任务等权平均；另列按所有格合并的比率，避免混淆权重。
- 人工未介入的参考“满足 / 违反”子集上，先计算任务内有参考支持的类别宏 F1，再对任务等权；不适用与证据不足仍保留在四态一致性中。
- repeat 0 与 repeat 1 的实际可比较范围、观察到的一致率、缺失计不一致的覆盖调整值、不同执行来源数量与复用提示。
- 逐任务、逐要求、逐 Query 的参考状态、模型预测和失败原因，以及唯一参考调用费用。

字段始终包含 `kind=model_reference` 和 `human_accuracy=null`。同一调用一次给出五个标签，只计一个执行来源。没有把缓存、五个条目或同任务多条轨迹当作独立任务样本，也不自动输出显著性或置信区间。

## 使用方式

以下命令在项目目录执行。只有 `plan` 和 `report` 不调用模型；其余命令可能消耗共享的 API 预算。

先在开发任务验证实际接口，使用一个新的包目录：

```sh
python3 scripts/strong_reference.py plan --split dev --task tau-retail-0 \
  --packet var/model_reference/dev-astra-v1
python3 scripts/strong_reference.py create-requirements --packet var/model_reference/dev-astra-v1
python3 scripts/strong_reference.py label --packet var/model_reference/dev-astra-v1
```

测试阶段先完成主流水线冻结，再在主测试调用前登记银标准范围：

```sh
python3 scripts/strong_reference.py plan --split test \
  --packet var/model_reference/test-astra-v1 \
  --freeze-file experiments/development_freeze.json
python3 scripts/strong_reference.py create-requirements --packet var/model_reference/test-astra-v1
python3 scripts/strong_reference.py label --packet var/model_reference/test-astra-v1
```

主流水线完成后，用实际 master manifest 路径执行映射。下面的 `主实验编号` 需要替换，不能直接作为真实结果路径：

```sh
python3 scripts/strong_reference.py map --packet var/model_reference/test-astra-v1 \
  --manifest experiments/主实验编号/manifest.json
python3 scripts/strong_reference.py report --packet var/model_reference/test-astra-v1
```

存在多个预注册主重复时，可重复传 `--manifest`；测试映射要求完整覆盖冻结的所有方法与重复组。测试报告只使用与本包相同的主冻结、源版本和 Query 范围。

## 恢复、费用与文件边界

所有包文件都位于被版本控制忽略的 `var/model_reference/`；脚本拒绝在应用数据目录创建参考包。已有完整阶段直接读取保存结果。失败或中断不会自动重试；检查原因后，可显式添加 `--retry-failed`，这可能产生新费用。计划、冻结要求、已经用于映射的标签与候选范围不能原地更换。测试已经看过结果后，不能重新建包并声称又做了一次事前预注册；必要修改应另行记录为探索性修订。

真实调用使用主程序的 `ModelClient` 和同一费用账本，累计上限仍为 **40 美元**。参考调用的账本任务编号为 `reference:原任务编号`，避免与并发主流水线的同任务费用增量混合。输入、输出、失败与缓存原调用费用按账本记录；映射复用不会重复计实际付费。中断且来源尚未确定的费用仍需对照项目账本，不把缺少记录解释为零。

模型客户端会在共享账本中保存参考请求、响应和完成缓存，以便审计；不会把它们写成主任务的 annotation、rubric 或 run。这些缓存与本地参考包都不得成为主方法的调参、生成或评分输入。银标准应在正式比较后单独分析，不用于挑选有利准则或事后调节测试权重。

## 局限与当前验证

强模型与主评分模型可能共享训练偏好和错误；同一家族、同一提示习惯、任务政策歧义及映射错误都可能提高或降低一致性。五项关键要求的选择本身也由模型完成，不能保证全面或无偏。固定的一条 GPT 与一条 Sonnet Query 有来源偏置，两个同源领域也不提供跨数据集泛化证明。

因此这套流程提供的是透明、可追踪的模型参考诊断。它可以帮助定位准则漏项、评价分歧和失败类型，但不能用来取消后续独立人工抽查，也不能独自证明论文创新。

```sh
python3 -m unittest discover -s tests -p test_silver_reference.py -v
```

当前测试使用合成材料与 mock 模型，覆盖冻结、匿名化、独立重复、映射去重、失败费用、固定分母及模型参考标识。测试通过证明程序行为，不证明真实模型标注已经完成或标签正确。实际完成情况以包目录中的阶段状态和 `report.json` 为准。
