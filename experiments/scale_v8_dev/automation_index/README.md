# AutomationBench Operations 公开目录核验

**固定发布版有 70 个任务标识、3,150 个求解档案位置，符合“两种不同求解模型、每种三个试次”条件的任务为 0。** 逐一核对九份评测配置，实际求解器均为 `gpt-5.6-luna`。这些档案适合留作单一模型在不同记忆条件下处理固定业务流程的来源。[发布版目录](https://huggingface.co/datasets/illuin/daedalus-traces/tree/516730acfcf416465d6b53328e04fa164570e887/inference/automationbench) · [统计与逐题清单](totals.json)

- **70 题都有至少六份同题归档。** 主结果的四种条件是无记忆、DAEDALUS、DAEDALUS-curated、PREPING，另有 ACE、AutoGuide、ERL、ExpeL、ReasoningBank 五种基线。每种条件均覆盖同一组 70 个 Operations 测试任务，档号均为 `run_0` 至 `run_4`。每题共有 45 个条件与档号组合，且其 45 个目录对象的内容标识均不同。元数据不能判定业务动作或最终状态是否也不同。[九份配置的字段和散列](configs.json) · [路径与 Git 对象指纹](tree_slots.json)
- **0 题能在单一条件下取得第六个试次，0 题有六个独立记录的环境种子。** 所有求解配置的 `automationbench.seed` 都为 42，`run.num_runs` 都为 5。跨条件复用的相同档号不能当作新的种子。配置没有披露每次模型采样的随机种子，因此独立采样性待证。主档之外的 `gpt-5.6-terra-judge` 是审阅验证目录，没有任何 `run_N` 求解档，其配置中的 `agent.model` 仍为 Luna。[求解配置](https://huggingface.co/datasets/illuin/daedalus-traces/blob/516730acfcf416465d6b53328e04fa164570e887/inference/automationbench/main-results/no-memory/config.yaml) · [审阅验证目录](https://huggingface.co/datasets/illuin/daedalus-traces/tree/516730acfcf416465d6b53328e04fa164570e887/inference/automationbench/judge-validation/gpt-5.6-terra-judge)
- **适用范围仍待逐案验证。** 本次只能证明同一测试任务标识下存在相应文件和配置。固定工作流可能直接授权一组工具操作，各题是否存在必须再次确认的动作、助手对已发生业务结果的陈述、可判定的回执，以及操作的安全范围，都未作正文级判断。没有将这 70 个任务计入双模型主实验或给 C/R 赋予任何标签。[独立离线复核](check.json)

自动采集器请求了 80 个固定版本的目录或配置 URL，共 631,250 字节；计入前置版本、目录和字段名探测为 664,962 字节。目录所列 3,150 份任务文件合计 334,522,787 字节，本次下载其中 0 字节，模型调用 0 次。最初打开 HF 数据集主页时，页面自动展示了少数示例的截断内容和结果；其传输量未知，未用于选取、计数或判定。后续直接从固定版本的目录 API 和配置文件读取，未打开原始轨迹、评价文件、收付或权限操作正文。[请求回执](receipts.json) · [预注册范围](protocol.json)

本目录中的 `python3 check.py` 可在离线环境复核逐题分母、去重、求解器、条件数与档号。使用 `python3 index.py` 可从公开目录重新投影相同字段。文件校验值见 [交付锁](delivery.lock.json)。
