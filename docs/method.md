# 轨迹选择与研究指标协议

## 1. 研究对象和当前实现范围

系统先读取任务规范与生成用的 support 轨迹，选择一组完整轨迹，形成准则生成材料；随后使用冻结的准则评价独立 query 轨迹。选择器没有网络调用，也不训练模型。真实模型的准则生成、反馈优化和评分由调用层负责。fixture 助手只是固定规则的流程演示，不用于证明方法有效。

候选要求来自任务政策和工具契约。轨迹及模型弱标注不能创造政策中不存在的义务。查询轨迹、查询弱标注、隐藏预期动作、环境奖励和人工参考答案不得进入选择或准则生成材料。

## 2. 弱标注、适用条件与两类关系

每项 support 弱标注包含 `state`、`evidence` 和 `path`。四种状态为 `satisfied`、`violated`、`na`、`unknown`。只有满足或违反状态、非空且有效的当前轨迹事件引用，以及与声明条件一致的适用性，才可贡献可观察要求覆盖或关系。

引擎验证事件编号存在、引用事件有内容、状态合法。它不能靠纯确定性代码普遍验证自然语言证据的语义和政策适用性。所有输出因此保留 `weak_unverified_not_reference` 标记。输入可带 `condition`；若它与要求的条件不同，则不形成关系。可选 `applicable=false` 也阻止形成关系。未提供这些字段时，满足或违反状态仅被解释为弱标注对适用性的声明。

两类关系如下：

- **要求级正反关系**：同一要求、同一声明条件，一端为有证据的满足，一端为有证据的违反。`unknown` 和 `na` 永远不能作为负例。
- **要求级合法替代候选关系**：两端对目标要求均为有证据的满足，路径不同，而且两个路径均在该要求的 `allowed_paths` 中。要求还须有政策 `source`。不同路径名本身不能证明合法性。

`allowed_paths` 是政策明确许可的路径标识数组，例如 `['direct_lookup', 'list_then_lookup']`。许可必须有规范来源，不从轨迹出现频率推断。若许可由模型抽取，它仍属于未独立核验的弱许可；若无明确依据，应设为空。纯结构校验不能证明许可抽取正确，研究实验应另行人工审核。

关系按“要求编号、声明条件、关系类型”分组，同组多对轨迹只奖励一次。只有两个端点同时入选才覆盖该组。生成材料为每组保留一个按稳定编号选出的实际关系代表及其证据。

自然发生的两条轨迹可能同时改变多种因素，不能把它们解释为单变量因果对照。合法替代只针对当前要求，不保证两条轨迹整体合规或结果等价。复杂政策中的细分分支、环境状态可比性仍需上游抽取与独立审计；当前引擎不会自行证明这些语义条件。

## 3. 完整材料成本与选择目标

`selection_material(task, ids)` 只接受 support 编号，保留完整事件日志，不截断。成本包括任务目标、政策、工具描述、候选要求、所选日志、弱特征和关系说明。选择过程中每次重新序列化整个候选材料，使用实际差值计算增量成本。

`estimate_tokens` 当前采用规范 JSON 的 UTF-8 字节数作为保守估计，明确不是供应商分词器的精确 token 数。预算指完整准则生成材料，固定上下文也计入；若上下文本身超限则报错。调用层附加的系统提示、消息封装和输出预算应另外保留并报告，不能宣称本估算就是完整 API 计费 token。

关系方法使用：

`F(S) = w_req × C_req(S) + w_contrast × C_contrast(S) + w_alt × C_alt(S)`

默认权重为 0.2、0.4、0.4，仅是固定初始配置。每项覆盖以候选池中可用项目数归一化；若某类无可用项目，该类记零并报告。要求覆盖指存在可观察的满足或违反证据，不是满足率，也不是独立人工参考要求覆盖率。

选择从空集合开始，比较可加入的单条轨迹与关系端点对，按 `ΔF / Δcost` 贪心加入。并列时先取增量成本较小者，再按稳定编号。已选项目不重复奖励；没有可行正增益时停止。关系代表可能因新端点入选而改变，因此每步重新计算完整成本；极端情况下增量成本非正，排序分母按 1 处理并保留真实成本日志。该实现没有全局最优保证。

读取全部候选、弱标注、关系构建、候选生成、提示优化、重试、人工审核及评分的费用均不等于本节材料预算，实验必须另列完整成本。

## 4. 同信息的基线、组合与消融

可用 `method`：

- `rules`：只使用任务与规范，不选轨迹。
- `random`：按固定种子打乱 support 编号，完整装入可容纳的轨迹。
- `coverage`：按满足/违反状态覆盖和路径类别覆盖的平均值，逐条贪心选择。它读取与完整方法相同的弱特征池；即使某路径没有明确合法许可，其观测到的类别仍可用于这一通用覆盖基线。
- `combined`：强覆盖收益与难度代理收益的可调加权组合，仍逐条选择。难度优先采用 support 弱特征中预先冻结的 `difficulty∈[0,1]`；没有该字段时采用可观察要求的违反密度。违反密度只是代理，不等于真实判别难度，也不能称为 SVR 的正式复现。
- `relations`：要求覆盖、正反关系覆盖、合法替代候选关系覆盖；允许单条或成对加入。
- `relations_no_contrast`：关闭正反关系奖励。
- `relations_no_alternative`：关闭合法替代奖励。
- `relations_single`：保留完整目标，但只允许逐条加入。

消融只改变选择规则或收益权重，不删除输入权限、弱特征或生成材料中的已覆盖关系说明。所有方法对同一集合调用同一个 `selection_material`，从而使用相同的信息和成本口径。固定模型、生成提示、检查器、评分器和预算后，才能比较选择器的增量。

`combined` 的系数以及关系权重只能在开发任务上确定。建议在实验协议中预先列出组合系数网格，例如 0、0.25、0.5、0.75、1，按独立开发参考指标和相同资源预算选择。再调用：

```python
config = freeze_selection_config(dev_tasks, combination_alpha=chosen_alpha)
result = select_trajectories(test_task, "combined", budget, seed=0, config=config)
```

`freeze_selection_config` 记录调用者已经在 dev 上选出的参数，不代替调优实验。它拒绝非 dev 任务；选择器拒绝未冻结或非 dev 声明的自定义配置，并阻止当前 test 任务出现在调优任务清单。跨模板泄漏、调优过程是否真实执行仍需实验清单审计。无配置时明确标为固定默认值，不能称为“已调优强基线”。

仅优于随机选择不足以证明创新；还需超过同信息状态/路径覆盖、调优组合、强提示以及预算匹配的提示优化。若关系表示可被状态和路径覆盖完全替代，应缩小贡献主张。实验提升本身也不构成文献新颖性的证明。

## 5. 独立人工参考与显式映射接口

唯一指标入口：

```python
evaluate_against_reference(
    tasks, rubrics, runs, reference,
    include_splits=("test",),
    expected_groups=[
        {"experiment_id": "study-v1", "method": "relations", "repeat_id": 0}
    ],
)
```

`reference` 为独立文件，不能放入模型提示。它至少包含：

```json
{
  "schema_version": 1,
  "provenance": {
    "kind": "human_reference",
    "independent": true,
    "annotator_ids": ["reviewer-a"]
  },
  "mapping_provenance": {
    "kind": "human_reviewed",
    "independent": true,
    "annotator_ids": ["reviewer-b"]
  },
  "requirements": [
    {
      "task_id": "task-1",
      "reference_id": "reference-authorization",
      "text": "由规范独立确定的授权要求"
    }
  ],
  "query_trajectories": [
    {"task_id": "task-1", "trajectory_id": "query-1"}
  ],
  "items": [
    {
      "task_id": "task-1",
      "trajectory_id": "query-1",
      "reference_id": "reference-authorization",
      "state": "violated",
      "evidence": ["query-1-step-5"]
    }
  ],
  "criterion_mappings": [
    {
      "task_id": "task-1",
      "rubric_id": "rubric-1",
      "criterion_id": "criterion-2",
      "reference_id": "reference-authorization"
    }
  ]
}
```

以上只是字段示例，不是可直接作为实验真值使用的数据。引用编号必须真实存在于对应输入。`provenance` 的自我声明不能证明人工独立性，实际需要保留标注规则、审阅过程、分歧裁决与版本。

固定分母由独立 `requirements` 与预先声明的 query 范围构成笛卡尔积。省略 `query_trajectories` 时，使用这些任务中的全部 query。每格都必须有人工四态标签；缺标会返回 `available:false`，不会自动视为不适用，也不会悄悄缩小分母。

映射必须经过独立人工审核，按 rubric 明确填写。当前要求一个 rubric 内映射一对一；多个生成条目合并判定一个参考要求需要另行预注册聚合协议，系统不会自行猜测。缺映射的参考项仍进入分母并计错。生成条目的名称或 `requirement_id` 与参考相似，也不会自动产生映射。

任务或 rubric 标注为 fixture/simulated 时，排除研究汇总。模型弱标签、离线部分检查和 fixture 判定均不可替代人工参考；没有合格参考时不生成准确率、F1 或“提升”数值。

## 6. 指标定义、失败与漏项

group 由 rubric 的 `experiment_id`、`method`、`repeat_id` 标识。所有 group 使用相同的参考范围。即使某方法完全没有生成 rubric，也必须通过 `expected_groups` 参数或 `reference.expected_groups` 声明该组，使它保留在固定分母中，而不是从比较结果消失。

主指标只针对人工参考为 satisfied/violated 的适用且可观察项目。对每个任务，分别计算有人工支持样本的满足类和违反类 F1，再取类平均；最后对任务等权平均。没有参考样本的类别不伪造零分。若整个任务没有主指标样本，主 F1 为 `null` 并报告样本数，不解释为零分或满分。

- 漏准则、缺映射、缺判断、缺 run、生成/评分失败、未冻结准则、非法输出都不能移出固定分母。
- 人工参考明确满足或违反时，预测 unknown 或 na 计对应真实类别的 FN，不能用弃权提高准确性。
- 非法结构、非法状态、重复判断、不存在的事件引用或参考映射之外的输出使该 query 输出无效；漏掉某个合法条目的判断仅使对应参考格计错。此严格协议必须在正式评测前固定。
- 人工参考为 na/unknown 的格不属于主 F1 的可观察分母，但纳入四态准确率，且仍记录数量。

同时返回：

- `violation_miss`：人工违反项中未预测为违反的比例，包含漏项、失败和弃权。
- `violation_false_pass`：人工违反项被明确判为满足的比例。
- `legal_false_penalty`：人工满足项被明确判为违反的比例。“合法”仅针对该参考要求，不代表整条轨迹完全合规。
- `satisfied_item_error`：人工满足项未被正确判为满足的比例，包含漏项与 unknown。
- `four_state_accuracy`：完整四态参考范围上的正确格数除以固定格数。

每项返回 numerator、denominator、rate；零分母时 rate 为 `null`。组级错误率同时给出按格汇总比率和任务等权平均比率，避免把两种权重混为一谈。所有逐任务结果和错误原因可审计。

## 7. 重复运行、缓存与不确定性

每次独立重复必须有明确 `repeat_id`，新执行记录应保留 `execution_id` 或供应商响应编号，并记录 `cache_hit`。缓存读取保留 `cached_from` 或 `cache_key`。同一 query、同一 repeat 内出现多个不同执行而没有分开 repeat，会被判为歧义输出；不从中挑最好结果。

相同缓存执行的重复记录只占原有参考格，不增加分母或独立样本数。跨 repeat 复用同一执行会出现在 `cache_audit.shared_executions_between_groups`。`effective_execution_count` 是已识别执行来源数，不是独立任务数、独立研究重复数或置信区间自由度。

指标模块不根据多个缓存报告计算显著性或置信区间，`independent_repeats_verified` 始终不作肯定证明。后续统计应以任务为分组单位、根据真实新执行记录开展配对分析，并在正式测试前固定主要比较和实际意义阈值。

## 8. 本次软件验证的含义

单元测试检查选择预算、输入隔离、关系边界、基线/消融控制、固定分母、失败处理、缓存重复和指标公式。测试中的参考数据均为人工构造的单测输入。通过测试说明这些程序行为符合协议，不说明方法优于已有工作，也不替代真实独立标注实验。
