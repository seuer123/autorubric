# 公开 τ-bench 历史轨迹导入审计

## 结论

已导入 12 个真实公开任务、144 条完整发布日志；包含 2 个来源模型标签和 2 个领域。固定划分为 4 个开发任务和 8 个测试任务，支持轨迹 48 条、被评轨迹 96 条。零售与航空属于同一个基准的不同领域，不能当作两个独立数据集。

**版本对齐状态为 `unverified`，`formal_experiment_eligible=false`。** 可用于探索性系统演示、接口与成本先导；不得用于论文主要有效性结论。文件来源已固定，不代表历史实际执行的工具、数据库和精确模型版本已被核实。

## 固定来源与完整性

- 官方仓库：https://github.com/sierra-research/tau-bench
- 固定提交：`59a200c6d575d595120f1cb70fea53cef0632f6b`；Git tree：`c0f3df6c63e9bd9399d9434a19b07a4e762d1899`。
- 四个历史日志文件：`historical_trajectories/{gpt-4o,sonnet-35-new}-{airline,retail}.json`。
- 来源文件均与固定 Git tree 的 blob SHA-1 及长度核对，并计算 SHA-256；每条记录保留来源 URL、提交、文件散列、数组位置、原始 task/trial、记录散列。
- 模型名称仅来自文件名；没有将 `sonnet-35-new` 冒充为已核实的精确部署版本。
- 只保留有用户 `###STOP###` 结束标记或人工接管终点，且工具调用/结果配对完整的记录。保留全部发布消息、系统政策和原始文本，不截短日志；JSON 参数和结果作等价解析，多调用消息可拆为可追溯事件。
- 已按去除事件 ID 的完整步骤内容去重；排除 0 条记录，不补造数据。两个来源均有各自真实试次，未制造第三个模型。
- 四个源文件共有 1980 条记录，其中 1836 条属于固定任务计划之外，不是因评分或奖励被删除。上面的排除数只指候选 12 个任务内的完整性/去重排除。

## 任务与轨迹划分

- `tau-airline-0`：dev；实际试次 gpt-4o=4, sonnet-35-new=8
- `tau-airline-11`：dev；实际试次 gpt-4o=4, sonnet-35-new=8
- `tau-airline-1`：test；实际试次 gpt-4o=4, sonnet-35-new=8
- `tau-airline-6`：test；实际试次 gpt-4o=4, sonnet-35-new=8
- `tau-airline-14`：test；实际试次 gpt-4o=4, sonnet-35-new=8
- `tau-airline-16`：test；实际试次 gpt-4o=4, sonnet-35-new=8
- `tau-retail-0`：dev；实际试次 gpt-4o=4, sonnet-35-new=8
- `tau-retail-7`：dev；实际试次 gpt-4o=4, sonnet-35-new=8
- `tau-retail-15`：test；实际试次 gpt-4o=4, sonnet-35-new=8
- `tau-retail-22`：test；实际试次 gpt-4o=4, sonnet-35-new=8
- `tau-retail-51`：test；实际试次 gpt-4o=4, sonnet-35-new=8
- `tau-retail-56`：test；实际试次 gpt-4o=4, sonnet-35-new=8

每个来源模型的原始 trial 0、1 固定为 support，其余实际保留试次为 query。划分在任何准则生成与评分之前固定。开发任务使用航空预订与零售换货两个意图族；测试任务使用其他意图，且开发/测试不共享相同用户、相同隐藏任务说明或检测到的近重复说明。离线审计中同领域跨划分说明的最大 token Jaccard 为 0.2211，阈值为 0.60；这是可复查的筛查标准，不构成语义独立性的证明。隐藏任务说明只在隔离审计中用于查重，绝不用于方法提示。

这是按领域、意图和发布日志完整性人工固定的小规模探索子集，未按 reward 挑选任务；它不是随机抽样，也不代表整个基准的分布。任务全部试次终止的筛选条件本身可能形成选择偏差，不能把这里的汇总结果解释为模型在整个基准上的表现。

## 可见材料与隔离材料

`data/public_tau.json` 中 `task.goal` 只复制按固定来源模型顺序、原始记录顺序取得的第一条 support 的真实首轮用户消息；当前为 GPT-4o trial 0。这个字段是代表性可见开场，不是完整统一用户目标。各试次不同的首轮表达及后续对话均在各自步骤中保留，不拼接隐藏目标，也不借 query 补全生成时的目标。每个任务的全部来源模型、全部保留试次的隐藏任务载荷完全一致；具体首轮请求及不同请求数写入隔离审计。对 query 的动态要求只能依赖其实际可见对话逐步判定，不能把一条 support 中的所有已知事实无条件套到另一条 query。

`policy` 使用日志自带的系统政策，工具说明从固定提交的 `get_info()` 字面量安全解析，不执行下载的 Python。`requirements=[]`、`features={}`，没有伪造弱标签或金标准。已完成先导的 `tau-retail-0` 对象保持不变，扩充来源核查放在审计中；它的旧记录散列使用 Python 默认 JSON 序列化并排序键，其余新增记录及隔离审计采用明确标注的紧凑 UTF-8 规范序列化。

原始 reward、`info.task.instruction`、参考 actions、outputs、环境目标散列和其他隐藏信息仅保存到 `data/audit/public_tau_hidden.json`。`data/audit/public_tau_audit.json` 同样属于隔离审计材料，不可提交给生成器、弱标注器、选择器或评分器。可见日志中用户实际说出的内容和工具实际返回的内容保留，即使它们包含了用户在对话中明确告知的信息。

`data/audit/public_tau_outcome_reference.json` 单独导出 144 条原始环境 reward 与原生 reward 分量，只供后续隔离分析。该文件不包含隐藏目标或参考动作，不自动加载到 Lab 的任务扫描、模型评分或主界面指标中。环境结果只能作为该历史 benchmark 的结果参考，不能充当过程准则、合规性或报告真实性的人工真值。

## 版本证据边界

全部 12/12 个任务的日志政策与固定 wiki 逐字符相同。历史隐藏任务载荷与固定 tasks_test 完全相同的是 5/12；不完全相同的任务为 tau-airline-0, tau-airline-11, tau-airline-1, tau-airline-6, tau-airline-14, tau-airline-16, tau-retail-7，差异字段在审计中逐项保留。已检查的差异是隐藏用户说明措辞，并未把当前 tasks_test 覆盖到历史日志。各任务内部跨模型、跨试次的历史隐藏任务载荷均完全一致。

工具 schema 来源固定且可追溯，但历史日志没有记载实际运行使用的工具 schema、数据库版本、精确 agent/user 模型或运行提交。无法仅凭同仓库或相同政策证明全栈版本一致，因此全部任务保持 `unverified`，主实验门禁不得绕过。

日志终止标记只证实发布转录的结构完整性，并非对隐藏运行事件的独立认证。原始环境奖励不等于要求级人工标签；参考动作也不自动成为必须遵循的唯一路径。当前查询集也不是未见来源模型测试，因为两个来源模型均在支持集合出现。

## 复用导入

在项目根目录执行 `python3 scripts/import_tau.py --source-dir /path/to/source-cache` 可离线重建。首次下载使用 `python3 scripts/import_tau.py --download`，仅访问官方 GitHub API 和 raw.githubusercontent.com，不调用模型或读取凭证。缓存路径的源文件名把 `/` 替换为 `__`，目录另有固定树的 `tree.json`。导入器核查 Git blob 后生成可见数据、隔离审计及本说明；下载失败或完整性失败会中止，不使用 fixture 替代公开记录。

上游采用 MIT 许可，版权与许可全文保留在隔离来源审计中。完整的源文件清单、散列、实际 trial 数、排除项和划分审计见审计 JSON。
