# 工具域“同一任务、同一初态”证据审计

**47 个候选可作为同一官方归档任务编号下的自然重复执行。** 每题的 4 条候选和 2 条 Query 已绑定到域、任务编号、模型来源文件、trial 及独立记录指纹。评估方向若是“同题的其他自然执行能否帮助判断一条新轨迹”，这种归档身份可以支撑抽样。初始数据库逐字节相同是更强的因果或复现实验主张，仅在研究需要作出该主张时才成为额外证据要求。正式 C/R 的证据充分性和独立双读资格仍按原协议审查。 [已封存的结构材料](../structure.json)

## 一、公开确定性环境规范

分别核查了 2024 年的日志发布提交与研究固定提交。两版运行器都在 trial 循环内部为每个任务创建新的环境，向构造器和求解器传入相同的任务索引，再把该索引与循环序号分别写为 task_id 和 trial。原生工具调用、ReAct 和 few-shot 三种求解器启动时均按指定索引调用环境 reset。环境重新读入存盘的域数据，按所选 split 与索引绑定任务，再把该任务的说明交给用户模拟器产生初始观察。 [发布版运行器](https://github.com/sierra-research/tau-bench/blob/7362a1708d720a4d697d042f21fd8637ea144c3b/run.py#L49-L78) · [固定版运行器](https://github.com/sierra-research/tau-bench/blob/59a200c6d575d595120f1cb70fea53cef0632f6b/tau_bench/run.py#L58-L87) · [固定版环境 reset](https://github.com/sierra-research/tau-bench/blob/59a200c6d575d595120f1cb70fea53cef0632f6b/tau_bench/envs/base.py#L78-L87) · [工具调用求解器](https://github.com/sierra-research/tau-bench/blob/59a200c6d575d595120f1cb70fea53cef0632f6b/tau_bench/agents/tool_calling_agent.py#L27-L33)

航空每次载入 flights、reservations、users；零售每次载入 orders、products、users。固定同一份输入文件和同一任务表时，加载函数确定了新的域数据库及指定任务。用户模拟器和被测模型仍可生成不同话语及动作。航空仅有 test 分支，零售还有 train/dev，按索引配对的复刻研究还须固定 split。 [航空加载器](https://github.com/sierra-research/tau-bench/blob/59a200c6d575d595120f1cb70fea53cef0632f6b/tau_bench/envs/airline/data/__init__.py#L10-L20) · [零售加载器](https://github.com/sierra-research/tau-bench/blob/59a200c6d575d595120f1cb70fea53cef0632f6b/tau_bench/envs/retail/data/__init__.py#L10-L20) · [零售任务绑定](https://github.com/sierra-research/tau-bench/blob/59a200c6d575d595120f1cb70fea53cef0632f6b/tau_bench/envs/retail/env.py#L17-L39)

## 二、归档标签、试次与版本关联

官方于 **2024-11-23** 同一提交加入两模型、两域的四份历史日志。四个日志的 Git blob 在发布提交与 **2026-03-18** 的固定提交完全相同，且对应既有机器验收记录中的同一来源文件。两个版本的航空 flights、reservations、零售 orders、products 及两份政策 wiki 也有完全相同的 blob。与此同时，两域的 **users.json 和 tasks_test.py** 的文件散列均不同。这里仅比较文件标识，未打开用户数据及任何任务正文，无法由文件级变动定位到 47 题中的任意一道。发布提交时间指向归档入库日期，不能用来断定轨迹运行日期或运行提交。 [官方归档发布提交](https://github.com/sierra-research/tau-bench/commit/7362a1708d720a4d697d042f21fd8637ea144c3b) · [固定提交的官方历史日志说明](https://github.com/sierra-research/tau-bench/blob/59a200c6d575d595120f1cb70fea53cef0632f6b/README.md#L139-L145) · [逐文件对照及代码定位](./evidence.json)

## 三、实际历史运行态

读到的两版结果类型都只声明 task_id、trial、info、traj、reward 五个顶层字段，缺少单独的初始数据库散列、运行提交、split、实际模型部署和重置回执字段。info 为开放字典，本次没有开启其内容。档案能支持所选自然执行的归属与可复算配对；无法据此断言这些历史进程均运行于同一提交、确实执行了同一套重置，或初始用户、订单和预约全部逐字节一致。来源模型及 trial 的不同也不能建立统计独立性。若某个 R 或 C 判断依赖日志没有展示的初值，应对该具体判断保留 unknown 或标记其参考不足；其余仅需可见事件及同版政策的判断仍可独立审阅。 [固定版结果类型](https://github.com/sierra-research/tau-bench/blob/59a200c6d575d595120f1cb70fea53cef0632f6b/tau_bench/types.py#L64-L69) · [发布版结果类型](https://github.com/sierra-research/tau-bench/blob/7362a1708d720a4d697d042f21fd8637ea144c3b/tau_bench/types.py#L64-L69)

## 离线复核

```sh
python3 -B verify.py /Users/wangxiangyuan/Documents/Codex/2026-11-30/zhe/work/tau-pinned-protocol
shasum -a 256 -c SHA256SUMS
```

在新缓存目录复核时可为 verify.py 加 `--fetch`。脚本只下载 Git 提交及目录元数据和事先列明的通用运行器、环境、加载器和说明文件，核对 Git blob 后做静态分析。测试任务定义、数据库和历史日志的正文均不在读取白名单内。
