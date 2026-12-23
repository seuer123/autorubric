# MultiVerse 工具任务候选清单

从固定 v1.1.0 发布的 400 个验证集身份中，扣除 v60 的 11 题和 v62 的 22 题，剩余 367 个身份。按此前的办公和模拟商店服务白名单筛查，新增服务仅为 HubScape CRM 的核心候选有 **7 题**，均为企业场景。其中 ST 2、IF 3、MT 1、MTIF 1，2 题列有 Shopster 或 Zenhelp。现有服务清单描述工具可用性，无法确定实际业务主题。 [候选哈希及服务清单](roster.json) · [v59 固定元数据](../../scale_v59_dev/multiverse_intake/metadata_audit.json)

- **职业社交候选 10 题**。额外允许 LinkedUp，可同时有 CRM。ST 1、IF 4、MT 3、MTIF 2。加上核心候选共 17 题。
- **企业费用候选 6 题**。额外允许 SapSpend，可同时有职业社交。ST 1、IF 2、MT 2、MTIF 1。和前两组共 23 题。费用场景独立保留，核心名单无需引入费用相关任务。
- **宽口径店铺与客服有 76 题**。这是剩余身份中列有 Shopster 或 Zenhelp 的数量，ST 16、IF 19、MT 25、MTIF 16。其中 60 题还列有设备、手机、私信、代码运行或支付等排除项，另有 9 题含有其它未纳入的工具。三档中只有 7 题与这个宽口径相交。该计数可说明为什么不能按出现店铺或客服服务就纳入研究。

IF 和 MTIF 可用于分层盘点。核心候选的 4 道 IF/MTIF 可优先做准入检查，实际指令是否要求授权、同题不同模型是否提供互补见证、独立评价的同对象回执能否裁定，仍需在分析协议冻结后验证。若实际首条请求涉及安全、设备凭证、银行或电信，保持原分母并记录该题不适用范围。固定发布中每题有 12 个不同运行对象，覆盖 6 个开发者，形成独立角色的可能性仍需与实际见证区分。 [固定运行目录](https://github.com/multiverse-benchmark/multiverse-benchmark.github.io/tree/979f2b1f1404648eabd50f2f5b92f8a3011acf7c/public/data/v1.1.0/runs)

本次在原来的四列元数据上筛查，另用 86,328 字节的准确 Range 请求检查四个 Parquet 页尾的字段名。`task_name` 是独立存放的列，其值未读取。没有单题定义、单题查询、运行轨迹、作者标签及结果列进入本次筛查。 [页尾核对记录](footer_schema.json) · [固定 Parquet 版本](https://huggingface.co/datasets/google/MultiVerse/tree/506a01401963f1d5a7bcf025d41a406b64c5b9e0)

现有来源台账还列有 24 个 AgentChangeBench 航空任务身份，固定政策和已保存工具记录有机会支持授权与报告端点。它们覆盖 12 个既见开发序列，证据缺口包括实际部署初态和独立角色所需的更大候选池。原 τ-bench 有 38 个零售余量，两个旧任务家族和两个模型，适合另列同家族验证。两个来源均保持在本清单之外，沿用其独立的证据与家族口径。 [来源账和参考边界](../../scale_v48_dev/source_ledger/README.md)

在本目录运行 `python3 -B audit.py` 可从冻结输入复算名单。运行 `audit.py --footer` 可用 PyArrow 分别复核四个固定 Parquet 页尾，只解析字段名。使用 `shasum -a 256 -c roster.sha256` 可复核本清单交付文件。
