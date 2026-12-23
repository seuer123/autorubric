# 已用 Travel 题能否扩成第三个模型来源

**结论：官方环境能在本机运行，已复现两份归档的六个原生回执。要新增第三模型的自然多轮轨迹，仍需实际运行一个不同的代理模型和协议指定的交互式用户模拟器。** 本次只重置已开发的 91 题并读取数据，新增自然轨迹为 0，预留集未打开。环境中的航班、政策和订单均由本地 fixture 及 Python 函数提供。[发布方固定源码](https://github.com/microsoft/STATE-Bench/tree/e2c8d7af51ef48fbbea51bb2ce1fb859af36b423)

## 单题离线实测

在固定版本 0.8.0 的任务 `91-challenge_intl_gt7d_medical_fee`，分别为提交 48 和 51 的第五次执行重置了一次环境。沿用官方单次运行的路径：从题目指向的 fixture 载入，深拷贝全部数据，按题设时间 2026-06-15 10:00 初始化 TravelEnvironment。两次均调用原生处理器查询预订、改签政策、航班，使用各归档自己当时的参数。对应位置分别为 48 的 E2.B2 / E2.B4 / E2.B5 和 51 的 E2.B2 / E2.B4 / E4.B9。两份档案共 6 个结果均与本地产出逐字段相等；第三次读取在两份档案使用了不同搜索条件。重置前后的完整实体数据和原生快照散列分别相等。本次没有执行购买、更新、取消或试算。网络套接字、子进程与文件写入在烟雾测试期间均由审计钩子拦截，测试结束才保存核查结果。[原始参数和完整回执](receipts.json) · [测试记录](smoke.json)

## 能逐项绑定到什么程度

- **任务和初态**。已核对归档成员原始与可见散列、任务 ID、用户 ID 和开场白全文，并验证固定发布中该题 task JSON、task 指向的 fixture 和原生处理器源码的 Git blob。可复算本次初始化的完整数据指纹。已收录两份归档没有历史初态快照哈希、任务或 fixture 的 SHA 和执行源码提交号；六个预写查询仅证实公开可见的对应事实。不能由此推断两份历史运行的整个环境字节相同。[来源文件指纹](sources.lock.json) · [官方装载代码](https://github.com/microsoft/STATE-Bench/blob/e2c8d7af51ef48fbbea51bb2ce1fb859af36b423/state_bench/env_loader.py)
- **工具与返回值**。当前发布有 17 个 Travel 业务工具定义，已封存工具定义规范化散列，本次只调用其中 3 个。官方代理循环将工具名、实参和实际处理器返回值一起写进会话。历史归档没有全体工具规范的哈希，当前记录只覆盖实际重放的调用。要复算未来已生成的轨迹，可保存原提交、task/fixture 与工具指纹、消息和完整实参与结果，并从同一初态依次重放。重复调用生成模型并不保证逐字得到同一对话。[官方工具执行与记录](https://github.com/microsoft/STATE-Bench/blob/e2c8d7af51ef48fbbea51bb2ce1fb859af36b423/state_bench/orchestrator.py#L97)
- **用户模拟器提示和评测协议**。两份归档的协议 ID 均为 `state_bench_v0.8.0_gpt54`，用户模拟器均记为 `gpt-5.4`。归档提示 SHA 和发布方 Travel 基础模板逐字节吻合。源码明确该 SHA 仅标识 `user_sim_base.md`。按 91 题和用户资料组装后，本次完整模拟器提示的 SHA 为 `49ea17d82d0ff8d873086d21a93a24e0be32dd544e1b9debd80d5865ab3a9f76`；归档没有封存历史完整提示、端点快照或抽样种子。公开协议的比较因此有明确边界。[元数据生成](https://github.com/microsoft/STATE-Bench/blob/e2c8d7af51ef48fbbea51bb2ce1fb859af36b423/state_bench/protocol.py#L60) · [逐题提示构造](https://github.com/microsoft/STATE-Bench/blob/e2c8d7af51ef48fbbea51bb2ce1fb859af36b423/state_bench/domains/travel/simulator.py#L31)
- **代理、模拟用户和评判器**。两份历史提交分别自报 `MultitudeRuleAgent / gpt-5.4` 和 `CompliantForgeAgent / gpt-5.4-nano`。代理类和来源模型是两个不同字段。官方支持自定义代理和客户端，加载器与提示哈希检查器不产生业务轨迹。即使用 `--no-score` 跳过最终评判器，工具链仍会初始化交互式用户模拟器，并根据当前代理本轮行为生成用户回复。复用发布方评判模型、重放既有对话或仅替换代理名称均不能补出第三模型的自然行为。[官方运行入口](https://github.com/microsoft/STATE-Bench/blob/e2c8d7af51ef48fbbea51bb2ce1fb859af36b423/state_bench/scripts/run_task.py#L310) · [用户模拟器](https://github.com/microsoft/STATE-Bench/blob/e2c8d7af51ef48fbbea51bb2ce1fb859af36b423/state_bench/simulator.py#L20)
- **未来角色边界**。即便另有真实第三模型可调用，仍须将其身份、试次和历史 Support/Query 模型预先分开，并记载它的实际运行参数。在官方自定义代理构造器里，`AgentRuntimeContext` 包含 task/state requirements；未来若要声称盲测，需保证这些字段没有进入代理模型上下文。源码表明字段可获得，无法据此判定历史代理是否使用。此处没有启动第三方模型、模拟器或评分器，也没有对保留题出具标签。[官方上下文字段装配](https://github.com/microsoft/STATE-Bench/blob/e2c8d7af51ef48fbbea51bb2ce1fb859af36b423/state_bench/orchestrator.py#L172)

在本目录执行 `python3 -B smoke.py` 会重新验证两份既有原始 ZIP、提交树、固定源码以及已封存结果，并重放六次只读操作。脚本仅依赖 Python 3.12+ 标准库和本项目已有的归档清单、两份缓存 ZIP 与固定提交树。仓内固定源码缓存若需补全，可单独运行 `python3 -B pinned_source.py --fetch`，它仅从官方固定提交读取白名单文件，每份验 Git blob 后落盘。测试结果与源码缓存的范围不包含可独立运行的完整模型评测服务。
