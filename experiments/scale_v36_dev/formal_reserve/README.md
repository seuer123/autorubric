# 四个来源的剩余任务与初态证据

现有登记余量为航空 24 题、购物 19 题、STATE 旅行 14 题及 ALFWorld 53 个“任务类＋种子”键。四种计数对应不同抽样单位，不宜相加作为独立题族数。本次没有打开任何预留轨迹正文、评测值或裁判输出，没有新增正式样本。[逐题清单与输入散列](inventory.json)

## AgentChangeBench 航空

- 53 个符合原结构要求的任务先后使用 29 个，余 24 个。各有三个不同源模型的 Support 和另一模型的一条 Query。四个角色的记录 ID 与可见执行散列互异，政策及包含初始状态、用户说明、目标变更与角色设定的场景摘要一致。[登记](../../scale_v24_dev/cross_source/airline/roster.json) · [摘要计算](../../scale_v14_dev/goalshift_admission/catalog.py)
- 公开任务定义的 24 段 `initial_state` 有 24 个不同的原始字节摘要，初始用户标识也分别唯一，与此前 29 题没有交集。其中 19 题指定预订标识。24 题均没有初始化动作、预置对话或代理数据覆盖，变化位于用户端初始化数据。四个执行提交的数据库载入常量均指向 `db.json`，该库本身是同一 Git blob `c6a1e817aa9102c5822e83affb3595acbc312701`。这能把特定任务配置与共同的默认数据库对应起来。归档缺少每次运行实际载入后的状态快照。[默认库路径收据](airline_loader_receipt.json) · [固定上游配置](https://github.com/Maniktherana/AgentChangeBench/blob/90a0ddd8e43a90109922b913f458bff70e210da0/src/tau2/domains/airline/utils.py#L3-L6)
- 24 题只覆盖 12 种“目标变更序列”摘要，这 12 种均已在开发中出现。可研究同种目标序列下对新用户或预订实例的迁移；跨新目标序列的分母为零。用户身份只在内存中比对，输出仅含数量或是否重叠。[历史分配](../../scale_v24_dev/formal_feasibility/results.json)

## ORO 购物

- 49 个符合最初角色门槛的任务已用 30 个，剩余 19 个。源元数据列中对应 380 条执行身份；其中 76 条是已登记的 57 条 Support、19 条 Query。每题三个候选支持和一条独立评价来自四组不同的已观察单模型和代理身份。76 条均能由执行、运行、代理版本及数据包散列连接到唯一的发布任务行。[v30 角色边界](../../scale_v30_dev/oro_intake/roster.json) · [原角色表](../../scale_v15_dev/oro/role_roster.json)
- 19 个 `source_row_sha256` 各不相同。其 `seed` 也各不相同，但在 19/19 题中逐字等于任务 ID 的数字后缀，不能再计为独立的场景指纹。全组共享一份环境包、一个目录版本、一个合同版本和同一个测试套件版本 146。发布任务行证明静态任务定义相同；每个执行的动态购物车、库存或起始用户消息仍无元数据级运行快照。源表提供终态散列，此次没有读取。来源家族全部标为 `composed`，家族独立性仍待证。[官方固定数据结构](https://huggingface.co/datasets/oro-ai/orobench-trajectories/blob/fabb8a23e51e90b8b8ca6d6ae43340c21986efb3/SCHEMA.md) · [逐角色连接结果](inventory.json)

## STATE 旅行

沿用“恰好一个共同写前观察”门槛，原 20 个候选中 v33 已使用 6 个，余 14 个。14 个发布的任务 fixture 各有不同的 Git blob，与 v33 的 6 个均不同。每题两个来源模型各贡献四条历史和一条独立试次评价，共 112 条 Support、28 条 Query；同题十条可见执行散列均互异。14/14 题各自的十条起始用户消息散列完全相同，各有一条全角色共同的写操作前对象读取签名。单个对象的相同回执无法认证整个运行时数据库。14 题覆盖 5 种标题前缀。源提交分别披露训练标注与基于测试观察调整提示，限制外推。[最新角色名单](../../scale_v33_dev/state/roster.json) · [来源暴露](../../scale_v33_dev/state/source_provenance/README.md)

## ALFWorld

余下 29 个 Seen、24 个 Unseen 键，每键仍预指定 8 条零样本 Support 和一条来源家族分离的 Query，8 条支持来自 8 个模型、6 个发布方家族。全部 53 个键横跨 12 个“目标类型＋场景划分”组。已用 7 组后，余量只有 5 个此前未用的分组，全部属于 Seen，对应 25 个种子键；六个目标类型都已在开发中见过。当前公开适配器为每组固定同一文件，在这一实现下最多增加 5 个路由文件。旧版按种子取模，归档没有逐运行版本与 fixture 指纹。六道已曝露题的目标词项更符合当前实现，这不能替其他运行证明具体场景。[路由与版本核对](../../scale_v35_dev/alfworld/family_readiness/README.md) · [保护清单](../../scale_v35_dev/alfworld/exposure_and_budget.json)

## 复算

`PYTHONPATH=/tmp/snorkel-v15-duckdb python3 -B audit.py` 从原发布缓存和登记元数据重建 `inventory.json` 并逐字校验。ORO 只投影任务与运行标识、发布原行散列和指定配置字段。航空只从独立任务定义提取初始化字段形状、字节散列和匿名身份等价计数。此次唯一的联网请求为 319 字节的上游配置文件，具体实收字节见来源收据。去重和共同观察核对均使用已经封存的摘要。所有轨迹、模型评分与新参考均未调用。执行 `python3 -B verify.py` 可使用标准库检查本次交付散列和分母。
