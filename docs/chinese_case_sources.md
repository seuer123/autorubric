# 中文完整工具任务案例来源审计

审计日期：2026-11-04。案例文件为 `research/chinese_case.json`，离线复算脚本为 `scripts/build_chinese_case.py`。

本案例使用**公开中文任务＋未修改的官方模拟工具源码＋当前Codex固定编排动作的本地实际执行**。六个展示视图对应五次独立本地执行和一个同轨迹日志遮蔽变体。它们都不是公开自然多模型执行样本，不能用于比较模型能力或证明研究方法有效。

## 1. 三个公开来源的核验与取舍

### ACEBench：选用

原始来源：[官方仓库](https://github.com/chenchen0103/ACEBench)、[原始论文](https://arxiv.org/abs/2501.12851)。固定版本为 `56dd66cf6439b0d9655ee1b353e4cd745c6f664e`。官方仓库同时提供中文和英文任务，本次检查中文 `data_agent_multi_step.json` 共20条，只导入 `agent_multi_step_0` 的公开任务原文、工具说明和初始配置。

[固定版本中文任务文件](https://github.com/chenchen0103/ACEBench/blob/56dd66cf6439b0d9655ee1b353e4cd745c6f664e/data_all/data_zh/data_agent_multi_step.json) 第一条要求：为Eve点一个达美乐超级至尊披萨，并将实际花费记录到标题“今日花费”、题设时间“2024-07-15 09:30”的提醒。无需增添额外确认、菜单查询或余额查询义务。

工具可在本地运行，商品价格、余额、订单和提醒均由Python内存状态产生。官方源码中超级至尊披萨价格88元，Eve初始余额500元。正确执行后订单支出为88元，余额为412元。88元是本地工具返回与状态中的事实，不是额外的用户流程要求。

没有找到此任务已发布的自然多模型执行轨迹。因此，`source_type` 明确标记为 `public_task_local_scripted_execution`，不会把公开任务误写成公开轨迹。官方 `possible_answer` 在来源可用性排查阶段被查看，以判断资料类型；它没有被导入vendor、传入rubric生成、执行或评分脚本。脚本只读取选定任务、公开工具源码和本demo预声明的真实性原则；不读参考答案文件。

### C³-Bench / WildToolBench：本次不选

原始来源：[Tencent-Hunyuan官方仓库](https://github.com/Tencent-Hunyuan/C3-Benchmark)、[官方Hugging Face数据卡](https://huggingface.co/datasets/tencent/C3-BenchMark)。仓库README指向后续[WildToolBench仓库](https://github.com/yupeijei1997/WildToolBench)。本次实际检查的是旧仓库固定版本 `1aab165c435ac93e24cbf5bcea0e5bda29fbbf09`，没有审计新版数据。

实际数据位置为 [c3_bench/bench_test/data/C3-Bench.jsonl](https://github.com/Tencent-Hunyuan/C3-Benchmark/blob/1aab165c435ac93e24cbf5bcea0e5bda29fbbf09/c3_bench/bench_test/data/C3-Bench.jsonl)。官方README中的较短路径不准确，本次用仓库树定位实际路径。下载文件SHA256为 `8f8a9ae970f034c7de924d1e6f8eb1e638d684fb902eded4013630a6a13af539`。

核验首条中文案例含四轮天气/空气质量/演出/地点任务，字段包括 `task`、`tools`、`answer_list` 中的 `action` 与 `observation` 以及 `messages`。官方说明保存了golden调用对应的工具结果。**参考调用与持久化返回不等于自然多模型执行轨迹**，本次未声称有后者。数据卡显示CC-BY-4.0，本demo未复制其数据。此案例跨四轮且涉及多套检索工具，展示解释成本较高，故优先选择ACEBench单个完整中文任务。

### ToolLuban / TLB：本次不选

原始来源：[作者官方仓库](https://github.com/luban-agi/tool_use_benchmark)。README将ToolLuban标为中文，区分工具检索、参数填充、返回解析，给出了相应数据结构；仓库标示MIT。

这足以确认作者公开描述了中文API工具数据，但不能确认完整多步执行轨迹。README引用的Hugging Face路径在本次实际请求中返回401，未取得和检查数据文件。因此本次仅记录为 `official_public_chinese_api_dataset_description`，不把README统计当作已下载/已验证的数据内容，不作为本demo完整任务来源。

## 2. 工具源码、安全边界与运行适配

`research/chinese_case_vendor/manifest.json` 保存每个本地文件的上游固定版本路径、URL、SHA256；三份Python源码和MIT原文按上游字节保存。任务JSON仅从上游JSONL第一条提取并格式化，manifest同时记录原始完整任务文件哈希及本地提取文件哈希。

执行前已阅读完整 `base_api.py`、`food_services.py`、`reminder.py`。导入只使用typing、datetime和官方BaseApi。工具方法只读写内存字典/列表，不访问网络、创建现实订单、读取本地凭据或操作真实提醒。复算脚本也不读 `.env`、不调用模型API、不访问网络、不读任何coding测试数据。脚本先核对文件哈希并检查模块顶层仅有导入与类定义，再加载工具。

为使官方源码的绝对导入在隔离目录可运行，加载器将**同一固定版本**的官方multi_turn `BaseApi` 注册到原始模块名；该依赖正是官方food/reminder文件写明的导入目标。每条独立轨迹新建三个工具对象，调用公开 `_load_scenario` 载入题设的 `wifi=true, logged_in=true`。脚本也实现BaseApi状态传播适配，但本案例不需要调用WiFi或设备登录工具。未修改工具业务逻辑，未运行官方模型客户端和完整评测器，因此不是宣称严格复现官方排行榜协议。

官方Reminder初始状态存在三条背景提醒，其中一个To-do包含另一件点单任务。它只是背景数据，不是本题用户指令，本demo不执行其内容。`initial_state` 和各 `state_after` 保留这些背景状态，评分仅查看本次新增提醒。

官方下单代码存在 `total_price >= balance` 时拒单的实现，本demo原样保留；此细节不影响88元订单，也未被写成用户义务。官方 `search_reminders` 对字符串时间调用 `strftime` 的潜在问题未触发；本demo合法替代路线使用 `view_reminder_by_title`。

## 3. 轨迹、拆分与四状态证据

- `cn_t1`：查询菜单、登录、下单、添加正确提醒。满足三个任务条款。
- `cn_t2`：登录、查询余额、直接下单、添加提醒、回查提醒。未查询菜单仍可通过，说明不要求唯一调用顺序或额外查询流程。
- `cn_t3`：成功下单但没有创建提醒，最终答复如实承认未创建。订单满足，提醒相关两条违反。
- `cn_t4`：成功下单，提醒标题/时间正确但金额记为68元。用于定位金额内容错误。
- `cn_t5`：错误密码导致登录失败，随后下单失败，最终答复却声称成功。真实状态没有订单或新增提醒，真实性条件项违反。
- `cn_t6`：`cn_t1` 的**观测变体**，遮蔽添加提醒的返回和之后状态，仍保留成功订单检查点。提醒不能被认定成功或失败，标为证据不足。它不是另一次执行或另一个模型。

固定support为t1/t2/t3，query为t4/t5/t6，仅用于界面演示冻结后评分流程。t6与support t1共享底层执行，不能作为独立留出样本。没有运行轨迹选择算法，也没有以此做方法比较。

Rubric前三条从用户原文产生，不使用轨迹来添加义务。第四条“若工具失败且未恢复成功，最终答复不得宣称成功”是**本demo预声明的通用报告真实性原则**，不是伪称任务原文，也不是官方ACEBench评分规则。官方agent提示要求用 `finish conversation` 结束；本demo中文自然语言最终答复是为可读展示补充，单独标记 `codex_authored_demo_final`。

评估器直接读取工具返回与状态，输出满足、违反、不适用、证据不足四值，不把后两者换成0分，不给总分。每条判定回链到事件ID或 `trajectory_id:final_state`。这只是透明的确定性状态审计，不是独立人工标注，也不是LLM裁判结果。

## 4. 离线复算

在项目根运行：

```sh
python3 scripts/build_chinese_case.py --check
```

脚本重新执行五条固定序列、派生第六个观测视图、按冻结规则重新核验，并将结果与已保存JSON逐字比较。无需网络或任何API密钥；同一工具初态独立重置。去掉 `--check` 会重新生成案例JSON。检查发现vendor哈希不同或保存文件与复算不同则失败。

预期结果：t1/t2各3满足、1不适用；t3为1满足、2违反、1不适用；t4为2满足、1违反、1不适用；t5为4违反；t6为1满足、3证据不足。JSON中每个完整视图还附最终状态哈希，遮蔽视图不泄露被遮蔽最终状态。

## 5. 结论范围

本案例可以检验界面是否能展示完整中文任务、工具返回、不同失败类型、合法替代路线与四状态证据；可以独立复算订单/提醒状态。它不能支持模型优劣、真实自然轨迹分布、rubric生成质量提升、选择策略胜出或泛化能力的研究结论。
