# 航空与零售公开归档的增量资格

对照 v8、v15、v23、v31、v36、v42 的来源记录后，核验三个额外渠道。本轮确证可新增的同题多模型独立任务为 **0**，新家族为 **0**。只读取发布方文档、Git 文件对象清单、数据集字段元信息和发行附件清单。没有打开任务、仿真日志或评分值。

- **Exgentic 提供新的运行档案线索。** 作者固定版本的表中，τ² 航空有957个会话，零售1848个会话，每域覆盖5个命名模型。两者共2805个运行会话。压缩发布与其上游完整版公开顶层身份列均含 `run_id`、`session_id`、`config_path`、`benchmark_subset`、`models`，没有显式 `task_id`、`scenario_id` 或 `instance_id`。同作者的 `results` 是运行汇总。尚未核实 `config_path` 或其它映射能否回连原始任务、版本与试次；这项缺口不能通过会话总数填补。两域明确沿用此前已审计的 τ²，语言模型数也不能证明每题有五个不同候选。[固定版说明与模型表](https://huggingface.co/datasets/Exgentic/agent-llm-traces-v2/blob/ccd4c607cb708b4bb9e043bdc63a9013df35a9bc/README.md#L123-L134) · [官方来源项目](https://github.com/Exgentic/exgentic)
- **J-tau 新任务文件与历史运行档案的版本不同。** 作者说明日语本地化还修改了一部分任务。固定提交的归档中，航空/零售共8个标称四试次的运行文件逐个与原 Sierra 仓库已有 Git blob 一致；新日语域在运行目录内署名的文件为0。三次公开发布均未附加文件。可复用的语言版本定义没有带来可按相同日语任务分配的多模型执行证据。[固定日语版说明](https://github.com/sbintuitions/j-tau-bench/blob/699dfb85d7d29ffbcadfa1bbee160443d98d078b/README_EN.md) · [Sierra 固定上游](https://github.com/sierra-research/tau2-bench/tree/eb922f20204e3ed2e639699c87c6844f294d48e2)
- **Retail-3I 发布了新测试定义。** 固定 HF 文件索引中，`test/` 内4个文件都是任务定义。仅 `train/trajectories/` 提供4个轨迹文件，不能替代同一测试任务上分别运行的候选与查询。论文报告不同模型的评测表现，本文核查的发布目录内没有逐测试执行归档。[固定数据目录](https://huggingface.co/datasets/Ziyiii0-0/Retail-3I/tree/bf4b5aa533144bd535edf3de7d53cadd003fe9b2) · [作者论文](https://aclanthology.org/2026.acl-long.2037/)

若将来要使用2,805会话，最小增量证据是作者公布与固定原始任务和试次对应的 `run_id/session_id → task_id/revision/trial` 清单，然后只按身份列复核同题多模型容量和对旧开发/正式集的家族重合。当前这些会话只计为候选来源，产品化数据读取及新正式试验均未启动。

`python3 -B audit.py` 对本地的去内容元数据进行离线核验；`python3 -B audit.py --fetch` 可重新检查官方索引。后端 `info` 和发布资产列表是查询时点状态，固定版本卡片、Git树和训练/测试文件列表都绑定提交号。`metadata.json` 同时给出原始元信息响应摘要和访问地址。
