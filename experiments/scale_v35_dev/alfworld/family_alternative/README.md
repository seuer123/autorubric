# ALFWorld 多实例公开运行核查

**MATM 提供 355 个不同的公开任务变体 ID，但同一变体的跨模型对照有 0 个。** 固定版 ALFWorld 评估分区共有 2,130 条运行，横跨 34 个模型。按每个变体 ID 分组，355/355 均只出现一个模型。其六条记录分别来自同一模型的无检索基线和五种重排设置。按同题需三条候选、一条来自独立模型的 Query，当前分区可接入 0 题。[发布方固定版说明](https://huggingface.co/datasets/toeunkim/matm-trajectories/blob/d84d6454fc5fcc337e2527533f484b79cf6f0872/README.md) · [本地分组核验](status.json)

355 个 ID 横跨六类操作：取两件放置 81、单件放置 79、清洗后放置 65、冷却后放置 53、加热后放置 46、灯下观察 31。每个 ID 是发布方分配的变体标识；这些身份列不足以证明与 TaleSuite 的物理场景互不重叠，也不足以建立 355 个独立任务家族。确认同题没有第二个模型后，便可判定这一分区不满足角色条件，无须抽读任务、观察或评测结果。专家预填充分区包含按成功筛选的示范，未纳入候选运行。[固定评估原件](https://huggingface.co/datasets/toeunkim/matm-trajectories/resolve/d84d6454fc5fcc337e2527533f484b79cf6f0872/alfworld/population_runs.parquet) · [读取的身份列和分段散列](metadata.json)

**AgentBoard** 发布方在项目问题中说明，完整执行轨迹尚未作为数据集发布，W&B 面板展示部分案例。固定代码树共 877 个文件，唯一文件名命中 ALFWorld 的 JSON 是提示模板。该版 README 链接了 GPT-4、GPT-3.5、DeepSeek-67B 三个示例项目，未提供可按同一任务和至少四个模型对齐的固定逐条运行清单。其他未验证渠道容量未知；本轮能确证的合格任务仍为 0。[维护者说明](https://github.com/hkust-nlp/AgentBoard/issues/15#issuecomment-2183122131) · [固定仓库](https://github.com/hkust-nlp/AgentBoard/tree/bb7255e2daf1989069a186dad9e53f70680961db) · [项目链接清单](sources.json)

离线运行 `python3 -B verify.py` 可从身份投影重建所有计数。联网复取用装有 DuckDB 的 Python 运行 `audit.py`。审计仅读 MATM 固定 Parquet 页脚及指定身份列，并记录每个 HTTP Range 的字节散列。未接入模型或任何模拟器，未打开其他 MATM 分区及已封存的 TaleSuite 正文。
