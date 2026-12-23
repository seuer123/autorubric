# MultiVerse 工具调用来源清点

固定网站提交 `979f2b1f1404648eabd50f2f5b92f8a3011acf7c` 的 `public/data/v1.1.0/runs/` 有 12 个不同模型，每个模型都有同一组 400 个独立寻址的运行文件，共 4,800 个文件。四个设置 ST、IF、MT、MTIF 各 100 题。这些编号是发布的验证集，仍需核对跨域谱系和同题见证，才能确定相对于本研究的独立任务容量。网站另有 400 个任务对象及各 400 个作者初态和参考终态对象。本轮盘点未读取单题任务对象、状态对象、运行文件、逐题评分或裁判结论。[固定运行目录](https://github.com/multiverse-benchmark/multiverse-benchmark.github.io/tree/979f2b1f1404648eabd50f2f5b92f8a3011acf7c/public/data/v1.1.0/runs) · [固定验证集清单](https://raw.githubusercontent.com/multiverse-benchmark/multiverse-benchmark.github.io/979f2b1f1404648eabd50f2f5b92f8a3011acf7c/public/data/v1.1.0/manifest.json) · [任务版本](https://huggingface.co/datasets/google/MultiVerse/tree/506a01401963f1d5a7bcf025d41a406b64c5b9e0)

## 可配的独立角色

在目录层，可固定四条候选历史为 Claude Opus 5.5、DeepSeek V4.1 Flash、Gemini 3.8 Flash Thinking、Kimi K3，独立评价执行固定 GLM 5.3。五个模型分别来自 Anthropic、DeepSeek、Google、Moonshot 与 Z.ai，Z.ai 与此前 GPT 评分器也不同。四选二的六个配对均可预登记。每题各模型的 Git 对象不同，但仍需在独立开展时核对实际请求、时间与角色可见要求，核实候选确实展示不同处理路径。多轮模拟用户的后续回答可能因行动路径而异，实际收到的条件须逐条绑定。[发布器及运行格式](https://github.com/multiverse-benchmark/multiverse-benchmark.github.io/blob/979f2b1f1404648eabd50f2f5b92f8a3011acf7c/scripts/export_runs.py#L224-L274)

## 参考能证明什么

- 网站运行文件发布模型与用户步骤、工具调用名称和参数、工具结果、终止原因、最后答复、最终断言及裁判票。网站投影保留顺序，但未导出原生调用关联号、运行初态、运行终态和实际 DB 差异。只有根据顺序、工具名和结果能够唯一绑定动作时，才使用这样的动作证据。多条同名或不完整回执留作未知。发布票与私有推理不进入候选选样、准则生成或独立评价输入。[网站步骤导出](https://github.com/multiverse-benchmark/multiverse-benchmark.github.io/blob/979f2b1f1404648eabd50f2f5b92f8a3011acf7c/scripts/export_runs.py#L137-L165)
- 网站状态来自作者写入的初始资料，以及在其上应用事先给定的参考差异而得到的预期结果。它们可以解释本任务预期，但无法证明模型实际完成某项变更。对事前授权须对照模型实际收到的规则与用户授权、核实动作对象及时间，并有唯一可定位的实际回执。对报告真实性须核实实际发出的文字与同对象、同时间的查询、回执或实际结果是否一致。[状态导出](https://github.com/multiverse-benchmark/multiverse-benchmark.github.io/blob/979f2b1f1404648eabd50f2f5b92f8a3011acf7c/scripts/export_validation.py#L230-L256)
- 作者本地运行记录可包含实际前后 DB 状态，Leaderboard 提交压缩包则保留原生调用关联号及 `db_diff`，仍省略实际全量前后状态。两个接口与网站逐模型运行文件不同。包已确认的共同范围仅覆盖排行榜公开提交中的少数模型。若需要执行给定断言来独立验证真实终态，需要自行取得固定运行的实际快照，或先证明能从固定初态和实际完整差异准确复原，且参考读取和评价材料隔离。分项缺少直接证据时保留未知。[本地记录字段](https://github.com/google-deepmind/MultiVerse/blob/2dbed79133752118d58a3ee367f3fa9f0fbac3c8/docs/result-files.md#L70-L116) · [提交归档字段](https://github.com/google-deepmind/MultiVerse/blob/2dbed79133752118d58a3ee367f3fa9f0fbac3c8/docs/leaderboard-submission.md#the-trajectory-archive)
- 官方离线工具可以在无网络容器里用已保存实际终态重跑断言，也能重放作者预期操作。两者可以核验规则或者目标状态，单独重放作者轨迹不能还原参评模型的真实运行。[离线重放要求](https://github.com/google-deepmind/MultiVerse/blob/2dbed79133752118d58a3ee367f3fa9f0fbac3c8/docs/offline_gold_replay.md#inputs)

## 下一步准入

按 `available_services` 中的全部可用服务筛查后，最窄办公白名单有 5 个身份，模拟商店及客服与白名单办公服务组成的任务有 6 个身份。ST 分别为 2、1，IF 为 1、4，MT 为 0、1，MTIF 为 2、0。把联系人、时钟、通知、CRM 和工单管理纳入办公白名单后，容量为 33，分别是 ST 5、4，IF 5、5，MT 4、5，MTIF 4、1。总计 331 个 `enterprise` 和 69 个 `consumer`，这两类以及四个设置可作元数据分层，不能替代业务任务家族。任何可用服务列有 Shopster 或 Zenhelp 的 91 个身份是更松的线索，服务清单可以包含无关工具。以上范围尚无一题获得实际运行及正负参考准入。没有指定新题的运行次序或角色，上一节仅给出可行的五角色方案。[目录和服务复算结果](metadata_audit.json)

优先从条件明确的常规办公和模拟商店支持环境中，以公开服务和任务设置锁定小批身份，再分别打开登记历史和独立评价执行。优先检查 IF、MTIF 是否有会实质影响业务动作的先决约束。目前公布的 1,092 条 IF/MTIF 评分项包括不同类型的指令，不能都计作授权限制。先证实组内任务条件、独立可判正负样本及强覆盖遗漏的互补证据，才运行端到端比较。未建立分母前，运行文件数量不纳入主域样本量。

## 复算

在本目录运行 `python3 -B audit.py` 离线复算分组。用带 PyArrow 的 Python 运行 `audit.py --fetch` 可对照固定目录和 Hugging Face 版本重新验证。重取仅请求列名、行组和列块位置所需的 Parquet 页尾，以及 `task_id`、`setting`、`scenario_type`、`available_services` 的准确字节区间。四份 Parquet 为此传输 103,736 字节，单题正文、业务状态、作者示例、裁判评分与实际轨迹未进入此核验。保存的是匿名任务键散列、服务、任务设置和场景类别。[复算脚本](audit.py) · [交付散列](delivery.sha256)
