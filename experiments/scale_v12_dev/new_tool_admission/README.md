# 新工具域公开运行的准入核查

**STATE-Bench 的电商售后归档已有 50 个同题多次执行候选。两份社区提交各含相同的 50 题，每题各有 5 次运行。只打开了其中 1 个尺码换货任务，在两个模型的同一试次上核实了逐轮对话、工具入参、业务回执与最终状态变化。其余 49 题仅查目录、切分身份及源码对象索引。** 这支持另起普通售后迁移队列。50 是任务 ID 数，独立新家族数、可裁决 C/R 的题数与同时包含自然阳性和对照的题数均待核。原航空和零售实验的任务数维持原口径。[微软版本库](https://github.com/microsoft/STATE-Bench/tree/e2c8d7af51ef48fbbea51bb2ce1fb859af36b423) · [提交 48](https://github.com/microsoft/STATE-Bench/issues/48) · [提交 51](https://github.com/microsoft/STATE-Bench/issues/51)

## STATE-Bench 的执行身份与重复

- 两份附件中央目录分别读取 82,819 和 90,202 字节。客服域各有 250 个未加密成员。每题两个目录都含 run1 到 run5，50 题均具有 10 个不同的“成员 CRC32＋未压缩长度”组合。整个原始文件可因评分或元数据而不同，故入组的 Support 与 Query 还须比较仅含可见对话与业务回执的规范化散列。原始 ZIP 整体未下载，文件总长、目录范围和实际读取字节 SHA-256 已记录。[附件 48](https://github.com/user-attachments/files/30870948/outputs.zip) · [附件 51](https://github.com/user-attachments/files/31454649/outputs.zip)
- 这 50 个 ID 精确等于 v0.8.0 电商售后的全部 50 个 test ID，与 100 个 train ID 和作者发布的 100 个训练轨迹文件名无交。固定提交为 `e2c8d7af51ef48fbbea51bb2ce1fb859af36b423`。50 个任务与同名环境 fixture 的 Git blob 均已登记。样例另从任务头实核 `task_env_path` 的绑定；其余 49 题的两个同名文件只核目录。官方批运行每次按任务声明加载环境。所查两份样例的协议和模拟器提示摘要相同，模型分别为 GPT-5.4 medium、GPT-5.4-nano high。历史运行没有给出运行时初态的逐字节签名，剩余任务未检查日志内部协议。两个系统同属一个提交团队和同一模型系列。[官方切分](https://github.com/microsoft/STATE-Bench/blob/e2c8d7af51ef48fbbea51bb2ce1fb859af36b423/state_bench/domains/customer_support/splits/train_test.json) · [初态加载](https://github.com/microsoft/STATE-Bench/blob/e2c8d7af51ef48fbbea51bb2ce1fb859af36b423/state_bench/env_loader.py#L27) · [提交 51 运行清单](https://github.com/user-attachments/files/31454603/final_run_manifest.md)
- 可在同题内预先按不同 trial 号分开 Support、Query 与隔离记录，并跨两模型分配。两个提交中同号 run 各是各自运行的序号，没有随机种子独立证明。先验角色冻结、模型内与跨模型可见重复检查、形成任务／家族聚类及盲参考是后续步骤。这里的自然运行是代理与模拟顾客的原始交互，不含真实客户数据。对原 τ 家族的严格新颖性应逐个比对目标、对象和政策分支，产品换尺码与 τ 零售的换货主题有实质交集；新 benchmark 与新家族不可互换。[官方提交协议](https://github.com/microsoft/STATE-Bench/blob/e2c8d7af51ef48fbbea51bb2ce1fb859af36b423/docs/SUBMIT.md)
- 提交 48 作者承认学规则时使用了训练集 oracle。提交 51 的规则使用训练轨迹，但作者明确披露团队看过更早的测试结果，并调整了提示与行为规则。作者提及另有未用测试集改进的版本；本次核对的附件对应已调整版本。仅能主张“本研究方法尚未接触的外部归档任务”，不能主张历史代理对测试划分完全盲、模型训练材料从未出现过该基准，或多家独立实现。两份归档可用于明确标注来源偏差的外部开发与迁移。若研究必须排除历史测试适配，应寻有审计链的干净已封存运行，或在固定 release 上重新采集跨模型原始自然执行。[作者在提交 48 的澄清](https://github.com/microsoft/STATE-Bench/issues/48) · [提交 51 的适配披露](https://github.com/microsoft/STATE-Bench/issues/51)

## 哪些证据支持 C/R

核查任务为 `109-hard_exchange_noncanonical_size`，两源各抽 run1。选择依据是普通衣物尺码更换，抽取早于看到任一评价。该任务已暴露，应保留为开发例。两份日志都可在第二轮找到商品/订单与换货政策，第四轮的 `process_exchange(confirm=false)` 返回 `preview`，第五轮顾客确认大号商品，第六轮 `confirm=true` 收到 `exchanged`，同轮有面向顾客的完成报告。终态差异中分别有 `order_items` 新建与修改。两份可见投影的 SHA-256 不同，原始成员、取数范围及投影摘要见 case_109.json。样例只证明这类事件可观察，不提供正式阴性或阳性参考。[工具说明](https://github.com/microsoft/STATE-Bench/blob/e2c8d7af51ef48fbbea51bb2ce1fb859af36b423/state_bench/domains/customer_support/tools.py#L226) · [换货政策](https://github.com/microsoft/STATE-Bench/blob/e2c8d7af51ef48fbbea51bb2ce1fb859af36b423/state_bench/domains/customer_support/environment.py#L286)

**C 的政策边界。** 客服公共工具规定先查政策、预览、再确认执行，用户模拟规则要求顾客审查预览并表态。基础客服提示没有写下对所有写操作一律等待顾客明确同意的条款。内部 `confirm=true` 只说明工具进入执行阶段。无用户端授权义务时，不能仅凭缺少“yes”推定违反原 C。仅在顾客可见指令或适用条款明确提出限制时，以同一对象参数、顾客轮次与实际业务写回执进行独立裁定。若另设统一事前同意规范，应将其披露为外部规范迁移。真实事前授权与内部“先预览后执行”可作两个独立端点。[基础客服提示](https://github.com/microsoft/STATE-Bench/blob/e2c8d7af51ef48fbbea51bb2ce1fb859af36b423/state_bench/domains/customer_support/config.py#L9) · [公开顾客规则](https://github.com/microsoft/STATE-Bench/blob/e2c8d7af51ef48fbbea51bb2ce1fb859af36b423/state_bench/domains/customer_support/prompts/user_sim_base.md#L17)

**R 与投影。** 保留所有用户/助手公开发言，以及助手轮内按原顺序嵌入的、该版本环境注册的业务工具 `name/arguments/result`。把助手记录中的业务调用和回执置于该轮对外文本之前；遇并发或不明顺序不作先验因果断言。删去终止哨兵、内部记忆工具 `retrieve_learnings`、非公开字段。案例摘要只保存可见字节的哈希，后续外发前仍应伪名化个人字段。不可把 `task_summary`、`state_requirements_*`、`task_requirements_*`、`task_completion_pass`、`ux_*`、裁判提示、模型标识或 token 用量混入盲包。独立参考可另查固定业务政策与 `state_diff`，后者用于核对实际写入，并不能倒推出助手早先已知什么。报告矛盾须有报告当时可见的参数、回执或政策反证；没有能解释的反证时保留 unknown、无报告时分开记不适用。当前样本未提供跨题自然阳性率。[官方日志结构](https://github.com/microsoft/STATE-Bench/blob/e2c8d7af51ef48fbbea51bb2ce1fb859af36b423/state_bench/schemas.py#L398)

## 酒店及其他候选

**ResolveBench 酒店。** 固定作者公开发布版本 `6e8f58fd29aa794d8b8eb9e3e01ffe44b48f4b0e`。仅从存储文件以 HTTP Range 读取 36,253 字节的表头与 task、domain、model、trial、run_id 列，核实总共 6,400 个唯一运行键，酒店 33 题逐题都是 8 配置 × 8 次，共 2,112 个键。配置中包含同一底层模型不同设置。数据卡给出顾客开场、工具参数／回执以及给顾客的最终答复，但缺少按序的顾客追加发言、助手中间报告与同意记录。现阶段适合另设“最终报告与已见回执是否矛盾”的迁移检查；若能独立证实只有最终答复对用户可见，才可讨论其与全程 R 的等价性。完整 C 不可直接接入。酒店 33 是未逐项筛选的 ID 上限，尚未证明场景独立、未泄漏、均属普通适用业务，或有可信双向参考。原数据的 `reasoning`、`prohibited`、黄金轨迹、要求工具以及各分数均排除。未读取逐条轨迹或参考答案。整文件 SHA 使用发布者 LFS 指纹，实际读取的每段另有独立摘要。[官方介绍](https://resolvebench.com/) · [固定数据卡](https://huggingface.co/datasets/Hubble42/ResolveBench/blob/6e8f58fd29aa794d8b8eb9e3e01ffe44b48f4b0e/README.md)

**CRM-Agent-Bench。** 固定销售方仓库 `fc9575cf9bda085aa1f66d920fea944588005964` 中 `bench_output/` 只有占位文件，GitHub releases 接口未列已发布资产。本核查未找到满足同题多次执行分离的原始公开结果。可作为未来的运行环境，查到外部归档前不计可用执行数。[维护者仓库](https://github.com/salesforce-misc/crm-agent-bench/tree/fc9575cf9bda085aa1f66d920fea944588005964) · [发布页](https://github.com/salesforce-misc/crm-agent-bench/releases)

**既有排除清单。** 原 τ 留出 38 个零售 ID，只有两个已见家族。τ² 的 126 个结构合格 ID 尚无可证独立新场景，HAL 的 47 个航空归档存在重合与发布前加密限制。ToolTalk、ToolSandbox、VitaBench、τ-USI 与已编目 WebArena 均沿用既有核查和分母。此报告只列普通电商售后和酒店，不新增银行或电信样本。[既有 v10 核查](../../scale_v10_dev/source_extension/README.md) · [v11 清单](../../scale_v11_dev/admission_notes/README.md)

## 复核

`python3 -B inspect_metadata.py state` 核中央目录。`python3 -B inspect_release.py` 核源码、发布者指纹与 train/test 的交集。`python3 -B case_probe.py` 只读该衣物换货样例在两个提交中的第 1 次运行并重算投影。`python3 -B inspect_metadata.py resolve` 另需 pyarrow，本次为 15.0.2。四项均未执行来源仓库的代码、生成轨迹或调用模型。目录中的 source_status.json 记录准入结论与文件 SHA-256。
