# 独立人工参考标注流程

## 目的与边界

`scripts/reference_packet.py` 整理供人审阅的材料，不推断参考要求，不判断轨迹，也不自动把生成准则映射到参考项。它没有模型或网络客户端，不读取 `.env.local`，不访问应用数据库。先由人依据规范独立确定参考要求，再对完整 Query 逐项标注，最后单独审核生成准则与参考要求的关系。

这份参考用于离线研究指标，与 support 弱标注、模型生成的 rubric、模型评分、人工示例评分是不同数据。四种状态中的 `unknown` 表示人工确认可见证据不足；**未完成标注一律是 `null`，不能默认填写 `unknown` 或 `na`**。

输出强制位于项目的 `var/reference_packets/` 下。该目录已由项目 `.gitignore` 中的 `var/` 排除；脚本不写入 `data/`、应用存储或任何模型提示。所有文件默认禁止覆盖，重做研究版本应使用新目录。

## 一、准备与匿名化

在项目目录执行，命令中的路径均为本地文件：

```sh
python3 scripts/reference_packet.py create \
  --dataset data/public_tau.json \
  --packet var/reference_packets/study-v1 \
  --seed 20261103
```

可重复添加 `--task-id 任务编号` 明确限定任务范围。工具只接受标记为 `public` 且划分为 `dev` 或 `test` 的规范化数据；默认保留选定任务的全部 Query，不按模型分数筛除难例。正式任务、模板及支持/Query 划分仍由研究协议预先确定，工具的文件检查不等于验证任务独立性。

输出分为两处：

- `reviewer/requirements.json`：第一阶段给参考要求编写者的材料。只有可见目标、政策、工具说明及空 `requirements`，此时没有轨迹。
- `organizer/manifest.json`、`organizer/blind_material.json`：组织者保管的范围清单、匿名化映射与冻结日志，**不发给标注者**。清单记录数据摘要、打乱顺序的种子及原编号对应关系。

任务、Query 和事件分别使用 `T001`、`Q001`、`E0001` 等匿名编号。原始轨迹编号经常含模型名称，因此不能只删除 `model` 字段而保留原编号。支持轨迹、模型身份字段、弱特征、原候选要求、隐藏奖励、预期动作、生成准则和模型答案都不会复制进盲审包。

Query 阶段保留规范化事件的角色、完整消息文本、工具名、参数及返回值，事件不截断、不做摘要；仅事件编号改为匿名值。日志正文中的模型自述也可能泄露身份。工具若发现源 `model` 名称出现在可见正文，直接停止而不偷偷删除内容；组织者应检查并记录处理方式，必要时建立新数据版本。没有命中字符串检查也不能证明绝对盲法，文风与任务线索仍须在局限性中说明。

## 二、由人先确定参考要求

参考要求编写者只收到 `reviewer/requirements.json`。在每个任务的 `requirements` 中，根据可见政策和工具说明独立填写：

- `reference_id`：本任务内唯一的人工参考编号，例如 `H1`。
- `text`：原子化的检查内容，避免把多个可分别满足或违反的义务硬合并。
- `source`：可在本包目标、政策或工具说明中原样定位的规范引文。
- `condition`：何时适用，明确条件未发生时的处理。
- `evidence_needed`：需要查看哪些事件、参数、返回或顺序。

要求不能由多数模型的行为推导，也不能照抄系统 `requirements` 或自动生成 rubric。合法替代路径仅以规范许可为依据；任务不要求的流程习惯不增加为强制义务。可把完成稿另存为 `reviewer/requirements-completed.json`，保留最初空稿。

只有实际完成后，人工将文件 `provenance` 改为：

```json
{
  "kind": "human_reference",
  "independent": true,
  "annotator_ids": ["实际参与者的匿名编号"],
  "completed_at": "实际完成时间",
  "status": "completed"
}
```

这是字段填写说明，不是可直接当作已完成工作的声明。`independent` 指参考内容没有由本次待评方法、弱标签或输出决定。软件只校验声明与结构，无法证明实际独立性；需要组织者保留发放范围、访问权限和工作记录。

## 三、生成空标签表并独立标注

```sh
python3 scripts/reference_packet.py labels \
  --packet var/reference_packets/study-v1 \
  --requirements var/reference_packets/study-v1/reviewer/requirements-completed.json \
  --out var/reference_packets/study-v1/reviewer/labels-a.json
```

首次调用冻结独立参考要求。之后可以用相同要求再生成 `labels-b.json`，但不能修改参考项后继续沿用这个包的分母。标签包包含政策、工具、全部匿名 Query 日志，以及“任务 × Query × 参考要求”每一格的空表。

标注者逐格填写：

- `state`：`satisfied`、`violated`、`na` 或 `unknown`，必须主动选择。
- `evidence`：本条 Query 的匿名事件编号列表。满足或违反至少引用一条可见证据；涉及顺序、参数或结果时，应引用足够的相关事件。
- `reason`：解释规范适用性、证据和结论。不适用与证据不足也需要理由。
- `label_source`：实际人工判断完成后填 `human`。

不能把看不到确认记录直接等同于未确认：先核对日志完整性和该义务是否可观察。任务终态成功也不能自动推出每项过程要求满足。证据来自该 Query，不能引用另一个模型的 support 或其他 Query。

完成后将本标签包的 `provenance` 按上一节填写，并记录实际标注者。保留两份原始独立稿与后续裁决稿，例如 `labels-a-completed.json`、`labels-b-completed.json`、`labels-adjudicated.json`。工具不会自动填入标注者姓名、时间或“独立为真”。

## 四、双标注抽样与分歧处理

先导阶段建议对选定的小样本全部双标注，以检查定义是否可操作。正式实验可先按任务领域、政策复杂度和日志可观察性预定双标注范围，例如不少于 20% 的任务；具体比例、数量和抽样种子应在读取模型评分前写入协议。以任务或完整 Query 为抽样单位，不事后只挑出现错误的要求格。

两位标注者使用同一冻结要求和匿名材料，独立工作，不看到对方标签、模型评分、选样方法或生成准则。只有存在重复标注的固定范围才能报告标注一致性；记录四态混淆、原始一致率、分歧类型和样本量，不把裁决后的“一致”冒充独立一致性。

分歧先分为规范解释、适用性、证据定位、日志完整性和标注操作错误。第三位裁决者结合原规范及两份理由作出结论，并保留原标签、裁决理由、参与者与时间。无法确定事实时才可裁决为 `unknown`；无法消除规范歧义时应记录限制。

如果分歧揭示参考要求本身必须拆分或修改，应建立新包与新版本，并重新标注所有受影响格，不只修改对某方法不利的项目。此工具不自动执行双标注抽样或裁决；这些步骤必须由研究者真实组织并记录。当前只有一位实际标注者时，应如实写“单人参考”，不能称作双标注金标准。

## 五、冻结标签后独立审核 rubric 映射

输入可以是含 `rubrics` 列表的实验导出 JSON，也可以是 rubric 数组。这个阶段的审阅者需要看到生成准则，但不应看到生成方法、模型身份、评分结果或标签结论。

```sh
python3 scripts/reference_packet.py mapping \
  --packet var/reference_packets/study-v1 \
  --labels var/reference_packets/study-v1/reviewer/labels-adjudicated.json \
  --rubrics var/pilot/export.json \
  --out var/reference_packets/study-v1/reviewer/mapping.json \
  --seed 20261103
```

工具先校验每个标签已完成，再发放独立参考项及匿名 rubric 内容。原 rubric 编号、criterion 编号、生成方法、模型、弱要求编号和 support 列表不进入审阅包；组织者另存还原映射。模型评分与人工标签值也不进入映射包。

审阅者对每条生成准则明确填写：

- `decision="mapped"`：填写语义对应的一个独立 `reference_id`，并给理由。
- `decision="unmatched"`：`reference_id` 保持 `null`，说明为什么没有可靠对应，例如新增无依据限制。

不能仅凭编号、名称相似自动匹配。当前 `lab/metrics.py` 要求同一 rubric 内一对一映射；多对一、一对多或无法确定的条目需要另行制定聚合协议，不能强行匹配。重复条目、未覆盖的参考项及无依据新增项均应记录。

完成后人工把映射包的 `provenance.kind` 设为 `human_reviewed`，填写实际 `independent`、`annotator_ids`、`completed_at`。建议映射审核者与标签裁决者分开，或至少采用先冻结标签、再隔离方法与结果信息的顺序并如实记录。

## 六、转换为研究指标输入

```sh
python3 scripts/reference_packet.py assemble \
  --packet var/reference_packets/study-v1 \
  --labels var/reference_packets/study-v1/reviewer/labels-adjudicated.json \
  --mapping var/reference_packets/study-v1/reviewer/mapping-completed.json \
  --out var/reference_packets/study-v1/reference-final.json
```

此步骤只在已完成并校验的人工作业上转换编号，输出 `lab/metrics.py` 所需的 `provenance`、`mapping_provenance`、`requirements`、`query_trajectories`、`items` 和 `criterion_mappings`。它检查固定分母、四态标签、可见证据、原始版本和映射一对一；空值、缺标或待定映射直接拒绝，不生成假标签。

未匹配准则写入 `annotation_audit.unmatched_criteria`。**未匹配不等于可以跳过**：按照当前严格指标协议，参考漏项仍保留在分母中；存在映射外生成判断时，对应 Query 输出可能被判无效。需要改变聚合或新增条目处理规则时，应先修订研究协议与指标实现，不能只改标签以提高分数。

最终文件恢复原始任务、Query、事件及 rubric 编号，因此不再适合发给盲审者。只供离线 `evaluate_against_reference(...)` 计算使用，不上传到 `/api/import`，不放入生成、选择、弱标注或智能体评分提示。正式比较还应预先声明 `expected_groups`，使某个方法没有产出时依然计入固定范围。

参考内容、数据范围或 rubric 版本一旦变更，应重新生成对应映射并保留版本摘要。工具记录来源摘要和未匹配审计，但 `independence_verified_by_software` 始终为 `false`；可审计的数据流程不能替代真实人工独立性。

## 验证与当前状态

```sh
python3 -m unittest discover -s tests -p test_reference_packet.py -v
```

测试使用合成任务和明确标记的单测标签，检查盲化、完整日志、空值拒绝、证据编号、输出路径、冻结版本、人工声明和指标格式。它不读取真实密钥，不调用模型，也不证明参考标签已由人完成。准备好标注包后，下一步是安排实际标注，而不是直接报告准确率或方法提升。
