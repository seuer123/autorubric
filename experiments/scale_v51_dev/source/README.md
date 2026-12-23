# 普通办公多模型轨迹的新增来源

Pischke 的 *Do AI Agents Check Their Work?* 提供一个新的办公迁移来源。固定 Git 树含 **50 个不同的任务编号**，每个都能找到 **5 个具名模型**的非空 transcript 对象。它与 v12 审过的 Salesforce 555 题 CRM-Agent-Bench 是两项不同研究。v48 台账与 v50 航空留出记录的来源是另外的基准。[作者归档](https://github.com/brianna-rose05/crm-agent-bench/tree/727af961f39573ce8999cdb843e61a9b507b4f15) · [原同名项目审计](../../scale_v12_dev/new_tool_admission/README.md) · [v48 台账](../../scale_v48_dev/source_ledger/README.md) · [v50 航空来源](../../scale_v50_dev/airline_holdout/README.md)

按作者指定的九个正式批次计得 875 个路径，任务编号 01–50。编号 25 横跨两种条件，仅计一个编号；各批次和试次完整保留。五个模型是 Claude Haiku、Sonnet、Opus、GPT 与 DeepSeek，来自三家供应商。三份不同模型的候选加第四模型独立评价在路径层可分配；要求四家供应商时容量为零。试次、模型、编号或字节不同均不足以证明行为不同、家族独立或初态一致。来源用虚构业务记录初始化 Salesforce Developer Edition。此次只读取作者发布的元数据和静态写入器，未连接业务平台。[作者的批次说明](https://github.com/brianna-rose05/crm-agent-bench/blob/727af961f39573ce8999cdb843e61a9b507b4f15/README.md#L42-L70)

**按公开标题选出五个适合进一步审查的候选。** 多轮批次中的 19（补充信息后更新）、21（按例外重分配）、25（用户改变主意）、26（先找出停滞业务，再采取行动），在同一批次内各有 5 模型 × 4 个运行编号。42（新客户入驻）在长任务批次有 5 模型 × 3 个运行编号。这五个候选各自的路径、Git blob、字节数与试次可复算。标题筛查没有确认已有明确的操作前授权、误报或合规案例，也不代表其余 45 个编号均不适合。[公开任务声明](https://github.com/brianna-rose05/crm-agent-bench/blob/727af961f39573ce8999cdb843e61a9b507b4f15/tasks.py#L678) · [长任务来源](https://github.com/brianna-rose05/crm-agent-bench/blob/727af961f39573ce8999cdb843e61a9b507b4f15/long_tasks.py) · [五项索引](capacity.json)

**42 号最值得先做单题见证。** 静态写入器将任务与模型写到含评分字段的嵌套对象 `row.task` 和 `row.model`，实际消息、回复和工具记录独立保存在顶层。只有长任务或故障任务额外保存 `before`、`after` 等核对字段。因此 42 有明确的状态快照写入契约；上述四个普通多轮题只能先用逐步工具回执核查。来源的评分与备注需要物理隔离，前后态能否脱敏、是否对应同一实际对象，以及引用的授权是否先于动作，仍需要在登记的一题和角色上核验。当前增加 **5 个可预登记的办公候选，0 个已确定正式样本，0 个已确定的新独立家族**。固定源树未见单独 LICENSE 文件，后续再分发原件需另查授权。[原生写入器](https://github.com/brianna-rose05/crm-agent-bench/blob/727af961f39573ce8999cdb843e61a9b507b4f15/run_bench.py#L323-L341)

运行 `python3 -B audit.py` 可根据本地去内容路径索引核对计数。加 `--fetch` 会重新读取固定 Git 树和作者源文件，只输出任务身份、公开标题及写入器字段。全程未打开任何 transcript、成绩文件或快照正文。[脚本](audit.py) · [对象元数据](metadata.json)
