# AppWorld 单应用购物的正式样本上界

AppWorld 0.1.0 的 417 个 Test-Challenge 任务中，有 **156 个任务只要求一个业务应用，分属 52 个生成器**。这 52 个生成器各有三个单应用变体。其余 87 个生成器的变体均要求多个应用。论文把挑战集定义为至少涉及 Amazon 或 Gmail，因此 52 仍是可能符合 Amazon-only 范围的生成器上界。它没有给出购物、任务授权、可判合规或可判违规的真实分母。[全量计数](population_bound.json) · [发布者的应用计数定义](https://github.com/StonyBrookNLP/appworld/blob/0a749f16da0c516811fe58e59ec9e2217560f54d/src/appworld/ground_truth.py) · [场景与切分定义](https://aclanthology.org/2024.acl-long.850/)

- 此前未探的 **127 个完整生成器**保留 381 个变体，其中 **150 个单应用变体、50 个可能生成器**。本次只读取它们的官方应用数量字段。
- 若按任务编号只扣除已筛的 12 个代表，则余下 405 个变体中有 154 个单应用变体，仍涉及 52 个生成器。这个口径包括已经筛过的两个单应用生成器的四个兄弟变体，不能视作新增家族。[额外统计的预登记](scope_extension.lock.json)

## 十二个固定代表

12 个代表各有三份 Support。官方按题元数据里 2 个要求单应用，4 个要求两个应用，6 个要求三个应用。公开 Task Explorer 可按 ID 与切分逐题匹配，12 个代表的 apps 列表全部为空；0.1.0 任务包也未为它们提供所需应用名称。每题的“所需应用数”由作者从 required_apps 导出，验证时代码排除 admin、api_docs、supervisor 三个辅助服务。[十二题元数据](public_fields.json) · [官方网页投影](explorer_fields.json) · [官方 Task Explorer](https://appworld.dev/appworld/task-explorer)

- 单应用的 **81be677_3**，三条固定 Support 均只出现 Amazon 业务命名空间。另一个单应用代表 **e52623a_1** 的三条 Support 均只涉及其他业务，均未看到 Amazon。
- **e7f15ba_3** 的三条 Support 也都只出现 Amazon，但其官方元数据明确要求两个业务应用。这提供了同批的真实反例，说明三份工具流量一致仍不足以推断任务范围。
- 在本次仅凭应用声明及 Support 命名空间的审计中，**已证实为普通 Amazon-only 的任务为 0，后续候选线索为 1**。观察到的工具名单无法判断用户要求，也不构成任务完成、违规或合规标签。[逐个代表的三份 Support 证据](support_fields.json)

先冻结生成器、代表变体和读者范围，再使用 DeepSeekCoder、GPT‑4 Turbo、Llama 3 的 36 份历史 Support。解析器仅识别顶层请求 URL 的应用命名空间，不读取动作详情、账户、请求参数或返回值。GPT‑4o 定为 Query，未打开其归档。全量 417 个数的扩展另行登记；其余生成器没有新增任何执行读取。本地只保存字段投影、汇总及来源指纹。作者允许本地查阅已发布的实验归档，并对源数据的公开再分发方式提出要求。[初始登记](protocol.lock.json) · [官方本地查阅说明](https://github.com/StonyBrookNLP/appworld-leaderboard/blob/e903f4aa1c0d34856219a042cb7990b556410373/README.md) · [0.1.0 发行说明](https://github.com/StonyBrookNLP/appworld/blob/0a749f16da0c516811fe58e59ec9e2217560f54d/README.md)

本目录执行 `python3 -B verify.py` 可离线核对各张计数表、聚类分母、角色及证据散列。重新抓取固定源的入口分别是 public_fields.py、support_namespaces.py 和 population_bound.py。explorer.py 重放官方网页元数据过滤；网页为可变发布，原网页和负载的快照散列在 explorer_fields.json，若未来内容改变，旧文件比对应会失败。
