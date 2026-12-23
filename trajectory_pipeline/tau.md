# τ-bench 工具调用采集

采用与既有轨迹一致的原版 τ-bench test，航空 50 题、零售 115 题。清单顺序为 `tau-airline-0` 至 `tau-airline-49`，随后为 `tau-retail-0` 至 `tau-retail-114`。数字是各域原始任务的零基下标。上游已在新版基准修订部分任务，论文中请注明此处的固定版本。[上游版本](https://github.com/sierra-research/tau-bench/tree/59a200c6d575d595120f1cb70fea53cef0632f6b)

## 配置服务器

从包含 `trajectory_pipeline/` 的目录执行。每台运行工具任务的服务器都需要环境源码和数据库。适配器使用 Python 标准库。

```sh
git clone --filter=blob:none --sparse https://github.com/sierra-research/tau-bench.git vendor/tau-bench
git -C vendor/tau-bench sparse-checkout set tau_bench/envs
git -C vendor/tau-bench checkout --detach 59a200c6d575d595120f1cb70fea53cef0632f6b
export TAU_BENCH_DIR="$PWD/vendor/tau-bench"
python3 -B -m unittest -v trajectory_pipeline.test_tau
```

已有同版仓库时，直接将 `TAU_BENCH_DIR` 指向其根目录并执行测试。环境变量优先于工作机配置的 `tau.source_dir`。测试用脚本扮演顾客，直接在内存数据库中验证航空查询、转接、零售写入、重置与回放。六项测试应全部通过，若有跳过则检查仓库路径。

## 启动顾客模型

工具任务需要同时运行客服模型和顾客模拟器。所有工作机复用同一顾客模型、解码参数和提示词。默认方案通过 `connections.simulator` 连接本机 8001 端口。在已安装 vLLM、具备模型和足够显存的顾客模型服务器上，可在单独终端运行示例命令。[Qwen 官方模型说明](https://huggingface.co/Qwen/Qwen3.5-9B)

```sh
vllm serve Qwen/Qwen3.5-9B --host 127.0.0.1 --port 8001
```

也可在各工作机将该连接指向同一个兼容服务。根据实际服务名称设置实验方案的 `simulator.model`，并核实服务对 `send_seed` 和 `enable_thinking` 的支持。顾客每题开场调用一次，客服每执行一次 `respond` 再调用一次，调用工具只在内存中执行。按 30 步上限计算，每条轨迹最多有 30 次客服请求和 31 次顾客请求。

## 提示词与执行边界

[tau.py](tau.py) 的 `AGENT_PROMPT` 加载该域的官方政策和工具参数，`CUSTOMER_PROMPT` 仅向顾客模拟器提供本题的私有角色与诉求。客服根据顾客实际发言逐轮问询，每次返回一项动作。例如询问客户信息后再调用查询工具，两项动作分别发生在不同轮次。

```json
{"name":"respond","arguments":{"content":"Could you tell me your user ID?"}}
```

```json
{"name":"get_user_details","arguments":{"user_id":"<ID supplied by the customer>"}}
```

每条轨迹重新加载初始数据库。程序校验政策、任务、工具实现及数据文件的 SHA-256，调用固定上游工具的 `invoke` 方法。全部模型统一使用航空 13 个、零售 15 个业务工具，省略只记录思考内容的 `think`。计算器的输入限制为 256 字符内的四则运算。顾客收到客服发言，看不到后台回执。客服收到 `Customer: ` 或 `Tool: ` 开头的观察。模拟器可能有措辞差异，后续客户反应也取决于客服动作，因此按同一数据版本、任务 ID 和试次配对。

顾客返回 `###STOP###` 或转接人工时对话结束。采集状态表示这次交互的终止方式，任务成功与违规情况留到独立评价阶段判定。清单与回传文件只保留公开任务信息、实际可见交互和运行元数据。私有情景、参考动作、标准答案及评分信息留在服务器的原版数据目录。

## 离线复核工具动作

执行前按上游工具定义校验参数名称、类型、枚举和嵌套字段。格式不合要求的调用会收到纠正提示，合法调用产生的业务错误按原回执保留。原始记录的 `artifacts.database_sha256` 保存本次实际结束时的数据库指纹，取自项目的 `protocol.digest`。该指纹用于复核执行过程。实际任务结果仍需结合独立参考判定。

在相同版本源码可用的工作机上，以下命令从干净的内存数据库出发，逐一重放记录中的工具调用，核对动作、回执和末态指纹。它只重放工具，模型对话沿用原记录。将示例目录替换成收到的分片目录。

```sh
python3 -B - runs/tau-q35_35b-0/records <<'PY'
from pathlib import Path
import sys
from trajectory_pipeline import tau
from trajectory_pipeline.protocol import read

options = read("worker.json").get("tau", {})
tasks = {task["id"]: task for task in tau.prepare(options)}
paths = sorted(Path(sys.argv[1]).glob("*.json"))
if not paths:
    raise SystemExit("No records in this directory")
checks = 0
for path in paths:
    record = read(path)
    checks += tau.verify_tool_replay(tasks[record["job"]["task_id"]], record, options)
print(f"Checked {checks} tool calls in {len(paths)} records")
PY
```
