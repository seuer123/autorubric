# 第三类任务扩展调研（2026-11-17）

本次只核验任务、轨迹、参考标签与获取成本，不开展第三类任务的效果实验，不调用模型 API，也不以评测结果选择任务。现有工具调用和代码修复任务的改进实验另行记录。

## 结论

优先增加**网页操作任务**，从 AgentRewardBench 中的 WebArena 子集开始。它同时提供可逐文件下载的真实多模型轨迹、页面文本观察和独立人工判断，比只有题目或只有最终答案的数据更适合本课题。OSWorld-Verified / CUARewardBench 可作为后续多模态扩展；数据分析、开放网络研究暂不作为本轮第三个正式实验域。

这里推荐的是数据条件最合适的方向，不是已观察到轨迹驱动 rubric 有收益。加入新域前仍须验证同一任务实例、观测完整性、独立划分和参考标签适用范围。

## 1. 首选：网页操作——AgentRewardBench / WebArena

官方论文报告 1,302 条轨迹，覆盖 WebArena、VisualWebArena、AssistantBench、WorkArena 与 WorkArena++，并由专家标注任务成功、额外副作用、重复行为等。官方仓库与数据能直接取得：

- 论文：https://arxiv.org/abs/2504.08942
- 代码：https://github.com/McGill-NLP/agent-reward-bench
- 数据：https://huggingface.co/datasets/McGill-NLP/agent-reward-bench
- 本次固定数据修订：`b6d17e646009d6cb63d5dd7be78807b680693f61`。

本次实际读取官方文件索引、`annotations.csv`、`splits.csv`、`complete_task_ids.csv`，得到：

- `annotations.csv` 有 **1,408 行标注，去重为 1,302 条执行记录**；不能把重复标注当成新的独立轨迹。官方 `cleaned/` 下恰有 1,302 个 JSON。
- 标注中共出现 451 个任务标识，但官方 complete/splits 文件只纳入 **351 个任务**，其中 51 dev、300 test。按 task_id 检查未发现 dev/test 交叉；应按官方可用任务范围进一步核验，而不是直接把全部 451 个任务作为实验集。
- WebArena：98 个任务标识各有 4 个模型、2 个各有 3 个模型；官方划分为 22 dev、78 test。
- WorkArena：118 个任务标识各有 4 个模型，但这些标识可能对应任务模板，不一定是完全一致的实例。
- AssistantBench：33 个任务各有 4 个模型，官方划分为 6 dev、27 test。
- VisualWebArena：100 个任务标识有 2 个模型、另 100 个只有 1 个；不宜直接沿用 2 Support + 2 Query 设计。

四个记录中的模型标签为 GPT-4o-2024-11-20、Claude-3.7-Sonnet、Qwen2.5-VL-72B、Llama-3.3-70B。它们是数据记录的运行标签，不能当作已独立复核的模型服务快照。

**已实读的轨迹结构。** `webarena.177` 的一个轨迹包含 `goal`、模型标签、seed，以及逐步 `action`、`axtree`、URL、打开的页面、当前焦点、动作错误和截图路径。因此可先做纯文本页面任务，按单条 JSON 读取，无须下载截图全集。原文件还包含 `reasoning` 和 `summary_info` 中的奖励；生成/评测输入必须用白名单投影，排除内部推理、奖励、已有评委结果。保存的 schema 样例已经去除这些字段，且明确只是首步节选，不是完整实验输入。

**需要提前处理的两个问题。**

1. 106 条执行记录存在重复人工标注，其中 13 条成功标签不一致，4 条副作用标签不一致，11 条循环标签不一致。需使用官方聚合方案，或在实验前确定歧义标签政策；不能事后选择有利标注。
2. WorkArena 抽样发现，同一个 task_id、同样 seed=0，Qwen 和 Claude 的任务说明中图表编号不同。因此“同任务 ID 的四模型轨迹”不等于“同一任务实例的四条轨迹”。这使 WebArena 更适合首轮；即便选 WebArena，也要逐任务比较目标文本和初始观察，不能仅靠 ID 判定一致。

**可检验的问题。** 任务只要求查询某条记录，执行中却误修改状态；填写表单但未真正保存；选错同名对象；多次失败后恢复成功被误判为失败。轨迹可用于检查 rubric 是否区分目标对象、操作和实际完成证据。强任务提示也可能已经覆盖这些原则，因此必须比较“完整轨迹强提示”与“同信息、同反馈、同预算的约束修订”，而不只比较有无轨迹。

**最低可行设计。** 首先在官方 dev 的网页任务上，按模型角色和 task_id 的固定顺序选取，而不依据成功/失败标签选取。逐任务确认同实例，采用 2 Support + 2 Query；需要多于两个 Support 时采用其他固定划分并清楚报告剩余 Query 数。先冻结 rubric，再读取 Query 人工标签核验。开发与最终测试必须按任务隔离，置信区间和检验以任务为统计单位。自然轨迹是主结果，人工构造边界用例单列。只用 axtree 的实验不得声称覆盖图像、颜色、布局等只能看截图确认的要求。

**许可。** 官方 HF 数据卡采用研究 fair-use 声明，要求遵守第三方材料条款，衍生物保留这些条款；未标明统一 MIT 数据许可证。适合做研究审查和本地实验，但公开再发布原网页/截图前还需按原来源处理。

## 2. 备选：桌面操作——OSWorld-Verified / CUARewardBench

OSWorld 官方发布真实桌面任务、初始配置、执行式校验器及多模型轨迹；CUARewardBench 在其中部分轨迹上提供结果和关键步骤标注：

- OSWorld：https://osworld-v1.xlang.ai/
- 上游轨迹：https://huggingface.co/datasets/xlangai/ubuntu_osworld_verified_trajs
- CUARewardBench：https://github.com/Tencent/CUARewardBench
- 数据卡：https://github.com/Tencent/CUARewardBench/blob/main/docs/dataset_card.md

本次实际读取 CUARewardBench v0.4 标注：**272 条轨迹、122 个任务**。同任务 `model_setting` 数分布为：1 个 12 题、2 个 84 题、3 个 13 题、4 个 12 题、5 个 1 题。这里的 setting 可能混合模型、架构和步数上限，不能直接称为独立模型数。标注包含成功轨迹中的关键好/坏步骤、错误后恢复、失败轨迹关键坏步骤等，但不是每个步骤都有完备标签。

适合检验“中途走错但最终恢复”“打开编辑器不等于保存文件”“外观相似但对象错误”等评测边界。困难是原始观察以截图为主：官方数据卡说规范化子集约 1.28 GB，但上游整个模型运行包常为 1–9 GB，不能把 1.28 GB 当作下载全部原始包的成本。仓库下载脚本还依赖外部 `source_archives.json`，不能直接宣称一条命令就能完成获取。首轮不下载大包，也不启动虚拟机。

仓库自行提供的代码、标注及元数据为 Apache-2.0；上游 HF 数据页标记 MIT，截图与原始档案仍须遵守上游和所包含第三方材料的条款。若以后使用，应固定原始归档、任务和校验器版本，不把上游结果当成本地重跑结果。

## 3. 暂缓：数据分析——DABStep / DSBench

- DABStep 官方介绍：https://huggingface.co/blog/dabstep
- DABStep 数据：https://huggingface.co/datasets/adyen/DABstep
- DSBench：https://github.com/LiqiangJing/DSBench

DABStep 有 450 个正式题及 10 个开发题，提供 CSV、JSON、业务说明文档，围绕数据处理和多步计算，数据卡标记 CC BY 4.0。公开提交包含 `reasoning_trace` 字段，但该字段可为空；仅有这个字段名并不能证明有完整、可核验的工具调用与返回序列。正式题答案在公开任务表中为空，不能假设已获得可本地复现的独立过程真值。

DSBench 包含 466 个分析题、74 个建模题。代码仓库许可为 MIT，但 README 另要求数据仅用于非商业研究并遵守原始数据来源权利。检查仓库树可看到运行代码和 `output_model.zip`，尚未证实提供同一任务多模型完整执行轨迹；不能把最终输出压缩包当作轨迹集。

此方向的研究问题很有价值，例如连接表时重复计数、筛选范围不符、漏处理缺失值、结果数值正确但过程依赖错误数据。然而本轮若采用，需要先审计真实调用日志和独立复算程序，否则容易重新陷入模型自评、结果标签无法证明过程准则正确的问题。故建议排在网页操作之后。

## 4. 暂缓：开放网络检索与研究——GAIA / BrowseComp / AssistantBench

- GAIA：https://arxiv.org/abs/2311.12983
- BrowseComp：https://openai.com/index/browsecomp/
- MiroFlow 官方评测文档：https://miromindai.github.io/MiroFlow/evaluation_overview/

GAIA 和 BrowseComp 主要提供任务与参考答案，公开排行榜或框架支持某基准，不等于发布了同题多模型完整工具轨迹。网络内容还会变化，单个正确答案通常不足以验证引用、来源覆盖和证据链等过程判断。

若希望后续加入信息检索，优先考虑 AgentRewardBench 中已经有人工作答评判的 AssistantBench 子集，其 33 题四模型数据可先做可用性审计。不过它与网页操作共享浏览器媒介，应用类型不同，不应夸大为完全独立的技术平台。目前不开展其效果实验。

## 交付证据与复核

本次核验资料位于 `experiments/revalidation_20261117/new_task_audit/`：

- `source_manifest.json`：URL、抓取时间、修订号（可取得时）、字节数、SHA-256、下载失败记录。
- `availability_summary.json`：上述数量与局限。
- `official_dev_tasks_without_labels.json`：官方 dev 的任务、模型与可下载轨迹路径，不带标签。
- `schema_samples_without_reasoning_or_rewards.json`：去除推理与奖励的真实结构节选。
- `restricted_reference/`：原始人工/参考标签，禁止生成器、筛选器和评委读取；这是文件约定，不是操作系统隔离。
- `audit_sources.py`：只调用公开下载端点，无模型调用。加 `--offline` 可从已保存文件重算所有统计。

尚未证明：任何第三类任务的 rubric 增益、所有记录完全一致的初始状态、纯文本观察足以完成所有任务判断、所有人工标签无歧义。上述条件应在正式实验启动前逐项验证。

## 补充：四个网页任务的实例接入抽查

按官方 dev 任务数字编号选择前四个具有四模型索引的任务（15、27、33、171），不读取成功标签选样。初次网络访问因本地限制失败；获准后按原任务重试。2 MB 单文件上限仅能取得4/16份，调高到20 MB后取得10/16份，剩余6份仍超过上限。所有失败和重试记录保留，没有替换任务。

已取得的同任务目标文本一致，但初始URL存在不同服务器副本，页面观察哈希也有差异；这不足以证明四模型拥有完全一致的初始环境。因此这四题暂未标记为通过正式同实例审计。大文件可进一步采用流式提取完整文本观察；不能把当前仅保存的初始观察当成完整执行轨迹。此次抽查只说明实际接入工作和大小限制，不提供任何rubric效果结论。记录见 `new_task_audit/webarena_instance_audit/`。

## 补充：现有工具任务的过程标签来源

AgentProcessBench 的官方论文（arXiv:2603.14465v2）报告1,000条轨迹、8,509个人工步骤标注；官方README列出hotpotqa、gaia_dev、BFCL与τ²各250条。它可作为工具过程错误诊断的补充，而不是已验证的同题多模型Support/Query数据集。本次仅核对官方论文和README，未完成同实例/模型数量及许可审计，三态步骤有效性也不能直接映射为本系统四态规范判断。

来源：https://arxiv.org/abs/2603.14465v2 ；https://github.com/RUCBM/AgentProcessBench 。
