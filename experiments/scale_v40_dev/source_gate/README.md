# MCPMark Verified 工具归档准入核查

**找到一个新来源，可启动小批盲法迁移核查。** 发布方归档中，126 道不同任务各有四个不同提供商的独立消息文件。按普通工作目录做第一轮筛查得到 59 道，分别属于 17 个“服务＋项目目录”组。若只保留旅行规划、购物及商店管理，则为 18 道、3 个目录组。本次读取限于目录元数据与发布说明，新增正式准入为 0。[分母](audit.json) · [四角色目录](candidate_index.json) · [发布方固定版归档](https://github.com/eval-sys/mcpmark-experiments/tree/b8a62a98cc3b596c9d2e8a7879478df37a582c46/verified)

## 角色、版本与抽样

- 同一批次共 127 个服务＋任务键，6 个模型配置，759 个非空消息文件。固定 S1 为 Anthropic Claude Fable 5 Max，S2 为 DeepSeek V4 Pro Max，S3 为 Moonshot Kimi K2.7 Code，Q1 为 OpenAI GPT-5.5 xhigh。前三家与第四家不同。一项 GitHub 任务缺所定的 S3，保留缺失。另两种 GPT/Kimi 配置不补位。四角色齐全的 126 道题各自的四份 Git 对象互不相同。完整度、终止和可见动作的区别仍需逐条验证。
- 固定发布批是 Verified 单次运行。发布方说明 Kimi K2.7 的文件系统数据将原第二次试验发布为 run-1，应作为来源的非同试次限制单列。其他任务采用其首轮。固定表中已记录所有服务、项目、任务与模型名称、文件路径、字节数和 Git 对象号。预排序为 SHA-256(`mcpmark-v40-metadata-only-order-v1|服务/任务`) 升序，未来揭盲不能用于调整顺序。[发布方批次注释](https://github.com/eval-sys/mcpmark-experiments/blob/b8a62a98cc3b596c9d2e8a7879478df37a582c46/verified/README.md#L85-L89)
- 59 道日常候选由既定目录白名单产生，包括 18 个 Notion 工作任务、18 个本地文档整理任务、14 个购物或商店管理网页任务及 9 个常规业务数据库任务。59 道均可按键匹配官方任务说明、任务元数据、验证程序三个文件。当前工程版本与历史运行的精确提交关系、每次任务实际使用的初始实体、验证所需终态以及模型可见的工具回执均未证明。部分 Playwright 目录复用 WebArena 商店，应另查与已用网页材料的谱系重叠。[官方任务实现目录](https://github.com/eval-sys/mcpmark/tree/cd45b7f57923b9b3985467f5139927575f83141c/tasks)
- 17 个项目目录仅支持分组抽样和按组做敏感性分析。是否真正独立仍待核实。任务文件不同本身不能提供 50 个独立场景。同理，若要外推到航空或零售通用政策，日常办公类的任务特定验收规则并不自动对应同一测量目标。

## 最小下一步

已按日常范围预选 `notion/japan_travel_planner__packing_progress_summary` 作为一个开发见证。建议在独立登记它的四份精确档案后，仅检验四个角色是否收到同一原始要求、工具读回能否与调用 ID 绑定、预期的页面或数据库是否一致，以及客观目标能从归档中读到哪一部分。对应公开验证器应单独固定来源。历史归档只有消息时，不足以证明人工或程序验证器当时能够看到的完整工作区终态。未覆盖部分应保留未知。其余身份继续封存。在盲法小样中若发现可复算的合规和违规，才有依据据实确定新批分母及精度。

此前已查过 Toolathlon、AppWorld、τ 系列、ORO、WebMall 和 WorkArena。MCPMark 的 Verified 发布批与上述来源分开登记，搜索中出现的同期 τ 航空/零售同题复用没有纳入。若需要沿用原客服政策端点，可考虑既有航空 24 题（12 种目标变更序列在开发中均见过）或者 STATE 旅行 14 个 fixture（同模型跨试次隔离）；这两条来源都不能按已有证据单独满足“至少 50 个新独立场景”。ORO 原19个留用身份已在 v39 全部登记。[既有来源审核](../../scale_v26_dev/formal_supply/README.md) · [四来源剩余分母](../../scale_v36_dev/formal_reserve/README.md) · [v39 登记](../../scale_v39_dev/roster.json)

离线复算运行 `python3 -B inventory.py --local-trees results_tree_metadata.json.gz benchmark_tree_metadata.json.gz`。两个压缩文件只有官方 Git 目录，程序核对目录完整性并重建逐角色索引。没有运行模型、执行工具轨迹、读取评分或打开任何任务正文。
