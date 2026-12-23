# AutoRubric 三类 Agent 轨迹采集手册

收到压缩包后，在解压出的 `autorubric-collection/` 下执行命令。项目负责人统一确定 [experiment.json](experiment.json) 里的模型、角色和采样参数。每台工作机只需搭好所分配的环境，配置本机的 `worker.json`，运行指定的 **任务类型、模型别名、分片**，交回该次运行的输出目录。一个人可以只跑一个模型、一类任务。

## 1. 核对任务量

使用 Linux、Python 3.10 或 3.11。清单、调度、接口和合并使用 Python 标准库。交付包内含三份固定的公开任务清单。命令从包含 `trajectory_pipeline/` 和 `manifests/` 的目录运行。

```sh
python3 -B -m trajectory_pipeline plan
python3 -B -m unittest -v trajectory_pipeline.test_pipeline
cp trajectory_pipeline/worker.example.json worker.json
```

`plan` 只读本地文件。确认同一任务域的所有人看到完全相同的 `study` 值。复制配置这一步只需在新目录执行一次。

| 任务与环境 | 题数 | 5 个模型各跑一次，另留 2 条 | 加上同模型重复对照后 |
|---|---:|---:|---:|
| [τ-bench 航空 50、零售 115](tau.md) | 165 | 1,155 | 1,815 |
| [SWE-bench Verified，12 个项目](coding.md) | 500 | 3,500 | 5,500 |
| [原始 WebArena](web.md) | 812 | 5,684 | 8,932 |
| 合计 | 1,477 | 10,339 | 16,247 |

每个数字代表一次完整执行计划，单条执行可能需要多次模型调用。网页覆盖原始 WebArena 的 812 题。之前使用的 AgentRewardBench 索引仅覆盖其中一部分。各版本和来源见对应环境文档。

**模型安排是可改的示例。** 先统一编辑方案并分发同一份代码和清单。别名对应实际服务的模型 ID，使用不同权重时分别登记。一个别名对应一个模型，同模型多次执行用 `repeats` 控制。共享方案可以通过 `--plan FILE` 指定，后续所有命令传同一份。

### 模型分工

默认本地运行 5 个候选模型、1 个测试模型和 τ-bench 的顾客模拟器。Gemini 3.1 Flash-Lite 通过 API 提供第二条测试轨迹。每题先收集 6 条本地执行，再补 1 条 Gemini 和 4 条同模型重复执行。可用额外接口由服务器同学确认，独立预留在 `connections.extra_api`。

下表按主模型规模划分 100B 档位。MoE 的激活量表示每个 token 参与计算的主模型参数。部署时还要考虑嵌入表、多词预测模块、KV 缓存和运行时开销。相同模型的不同量化版本归入同一来源。

| 工作机别名 | 模型 | 主模型规模 | 激活量 | 分工 |
|---|---|---:|---:|---|
| `q35_35b` | [Qwen3.5-35B-A3B](https://huggingface.co/Qwen/Qwen3.5-35B-A3B) | 35B | 3B | 候选，重复 5 次 |
| `q35_122b` | [Qwen3.5-122B-A10B](https://huggingface.co/Qwen/Qwen3.5-122B-A10B) | 122B | 10B | 候选 |
| `q38_flash_next` | [Qwen3.8-Flash-Next](https://huggingface.co/Qwen/Qwen3.8-Flash-Next) | 125B | 6B | 候选 |
| `q4_35b` | [Qwen4-35B-A3B](https://huggingface.co/Qwen/Qwen4-35B-A3B) | 35B | 3B | 候选 |
| `llama4_scout` | [Llama 4 Scout Instruct](https://huggingface.co/meta-llama/Llama-4-Scout-17B-16E-Instruct) | 109B | 17B | 候选 |
| `q38_27b` | [Qwen3.8-27B](https://huggingface.co/Qwen/Qwen3.8-27B) | 27B | 稠密 | 留出测试 |
| `gemini` | [Gemini 3.1 Flash-Lite](https://ai.google.dev/gemini-api/docs/models/gemini-3.1-flash-lite) | — | — | 留出测试，API |

Qwen4-35B-A3B 另含 20B 的 n-gram 嵌入和 2B 的多词预测模块，合计约 57B。Qwen3.8-Flash-Next 另含 51B 和 4B，合计约 180B。工作机按实际已有权重和可用显存分配任务。

- 多模型组取 `q35_35b`、`q35_122b`、`q38_flash_next`、`q4_35b`、`llama4_scout` 的第 1 次执行。
- 单模型组取 `q35_35b` 的第 1 至 5 次执行，与多模型组共享第 1 次。每次重新开启环境，使用不同的采样种子。它需要再采 4 次，共 5,908 条。
- 两组共用 `q38_27b` 和 `gemini` 的两条留出执行，只用于后续评测。采集时这两个模型和候选模型拿到相同的执行提示词。
- `simulator` 使用 Qwen3.5-9B，只在 τ-bench 扮演顾客。同题固定顾客模型、角色和种子，后续对话随客服行为变化。

这套方案检验混合来源的五条轨迹与单个指定模型的五次执行。若要研究参数规模的影响，可单独比较同题的两款 Qwen3.5 候选模型，并记录二者在激活参数量上的差异。新方案有独立的 `study` 指纹，已有旧版结果时请使用新工作目录。

## 2. 接入模型

### 本机 Qwen 或其他 vLLM 服务

在单独的推理环境中安装支持对应权重的 vLLM，按显存配置并行度。下面的服务对应别名 `q35_35b`，运行在本机 8000 端口。Qwen4 使用支持该架构的构建，如官方 `vllm/vllm-openai:qwen4`。使用 FP8 等权重时，统一修改共享方案中的模型 ID，与服务实际加载的权重对齐。[Qwen3.5 部署](https://huggingface.co/Qwen/Qwen3.5-35B-A3B) · [Qwen3.8-Flash-Next 部署](https://recipes.vllm.ai/Qwen/Qwen3.8-Flash-Next) · [Qwen4 部署](https://recipes.vllm.ai/Qwen/Qwen4-35B-A3B)

```sh
vllm serve Qwen/Qwen3.5-35B-A3B --host 127.0.0.1 --port 8000
```

`connections` 按别名查找端点，找不到时使用 `local`。例如同机部署第二个模型时可增加 `"q38_27b": {"base_url":"http://127.0.0.1:8002/v1"}`。本地 HTTP 仅连接回环地址，跨机服务可使用 SSH 端口转发或带鉴权的 HTTPS 端点。端点填写到 API 根路径，程序自动拼接 `/chat/completions`。

支持文本 Chat Completions 的服务可按相同方式接入。别名、模型 ID、权重版本、推理引擎版本、量化方式在各分片保持一致。向服务提交的 `model` 直接取共享方案中的模型 ID。只在支持随机种子的端点设置 `send_seed: true`。自部署的 Qwen 通过 vLLM 的 `chat_template_kwargs.enable_thinking=false` 关闭思考模式。接口需要在 `choices[0].message.content` 返回文本。

### 本地 Llama 4

优先使用服务器已有的 Llama 4 Scout Instruct 权重。从 Hugging Face 下载时，按 Meta 模型页申请访问权限。下面的命令按 4 卡举例，按本机显存调整并行度和上下文。网页任务输入是可访问性树，三域均可使用纯文本模式。Llama 使用默认聊天模板，采集器仅向 Qwen 发送专用思考参数。[Meta 模型卡](https://github.com/meta-llama/llama-models/blob/main/models/llama4/MODEL_CARD.md) · [vLLM 部署说明](https://recipes.vllm.ai/meta-llama/Llama-4-Scout-17B-16E-Instruct)

```sh
vllm serve meta-llama/Llama-4-Scout-17B-16E-Instruct --host 127.0.0.1 --port 8000 --tensor-parallel-size 4 --language-model-only --max-model-len 65536
```

在另一终端执行一条本地测试。

```sh
python3 -m trajectory_pipeline run --domain coding --model llama4_scout --shard 0/4 --limit 1 --out runs/coding-llama4_scout-0
```

若服务器已部署 Llama 4 Maverick Instruct，可在分发方案前统一把 `llama4_scout` 改名为 `llama4_maverick`，将模型 ID 改为 `meta-llama/Llama-4-Maverick-17B-128E-Instruct`，同步修改运行命令。它的总参数量约 400B，激活 17B。[Maverick 权重](https://huggingface.co/meta-llama/Llama-4-Maverick-17B-128E-Instruct)

### Gemini API

使用稳定版模型 ID `gemini-3.1-flash-lite`。将密钥通过服务器的密钥管理或终端注入环境变量 `GEMINI_API_KEY`，在 `worker.json` 的 `connections.gemini` 配置单次预算预留。默认全量共 1,477 条 Gemini 轨迹，每条涉及多次请求。[接口说明](https://ai.google.dev/gemini-api/docs/openai) · [模型说明](https://ai.google.dev/gemini-api/docs/models/gemini-3.1-flash-lite)

### 待定的第二个 API

默认只调度上表的模型。服务器同学提供可用模型 ID、Chat Completions 兼容地址和额度后，负责人可在正式分发前把下面一项加入 `experiment.json` 的 `models`，将示例文字替换为实际模型 ID。示例用作额外测试模型，每题多 1 条。若分批补采，在新目录用独立方案运行，原批次保留原指纹。

```json
{"extra_api": {"model": "填写实际模型ID", "role": "query", "temperature": 0.6}}
```

在工作机配置 `connections.extra_api.base_url` 和 `reserve_usd`，通过环境变量 `EXTRA_API_KEY` 提供密钥。命令指定 `--model extra_api` 和该目录的预算。单独的 Codex 作业由原流程处理。

### 远程 API 预算

远程 API 默认关闭。按服务计价和上下文上限，将本机对应连接的 `reserve_usd` 设为一次请求的保守美元预留值，再用 `--budget-usd` 设置该输出目录的累计预留上限。示例中的 2 美元仅演示命令参数。每次请求发出前记账，即使断线也保留预留。续跑用原目录和累计额度。不同输出目录单独计数，负责人按分片分配预算。实际费用在服务商账单核对。

## 3. 选择环境，先验证一条

按所负责的任务阅读一份环境文档。先做文档中的环境检查，再连接模型。

| 环境 | 机器上还需要 | 模型每轮执行的动作 |
|---|---|---|
| [tau](tau.md) | 固定版本的政策、工具和初始数据库，另一个固定顾客端点 | 询问顾客、调用工具、回复或转人工 |
| [coding](coding.md) | Linux x86-64、Docker、对应题目的镜像 | 在独立容器里读取、修改、测试、提交 |
| [web](web.md) | 自托管站点、官方浏览器、登录与每回合重置脚本 | 根据当前页面操作元素并提交答复 |

下面是各自独立的示例，按分工选一条。四个分片的编号依次为 `0/4` 到 `3/4`。单机全量时从第一条命令起就用 `0/1`。示例中的 `--limit 1` 表示最多新增一条轨迹。

```sh
python3 -m trajectory_pipeline run --domain tau --model q35_35b --shard 0/4 --repeat 1 --limit 1 --out runs/tau-q35_35b-0
python3 -m trajectory_pipeline run --domain coding --model gemini --shard 0/4 --limit 1 --budget-usd 2 --out runs/coding-gemini-0
python3 -m trajectory_pipeline run --domain web --model q35_35b --shard 0/4 --repeat 1 --limit 1 --out runs/web-q35_35b-0
```

对刚刚生成的目录做只读自检。将路径替换为实际的 `--out`，如有自定义 `--plan`、`--worker` 或 `--data`，检查时也传入相同选项。

```sh
python3 -B -m trajectory_pipeline.audit runs/tau-q35_35b-0
```

自检核对已有记录的任务指纹、校验和、返回模型名、动作和回执。τ-bench 使用本地固定版本的环境和记录下来的双方发言，重新计算工具结果、终止状态与最终数据库。`tool_error_receipts` 统计工具返回的业务错误。代码和网页只检查日志结构，不执行命令或改动站点。所有检查均不调用模型。空目录、数据不一致或 `unresolved_failures` 有未恢复的失败时返回非零退出码。自检不推断尚未启动的任务，完整缺口见合并报告。

`alerts` 列出需复核的情况，包括无效动作、回复截断、连续重复的动作与回执、空补丁、历史裁剪和达到步数或上下文上限。保留模型失败记录。抽查 `records/*.json`，确认顾客确实在回复、容器有命令和退出码、网页观察随动作变化。任务是否完成要另行评测。若连续只有格式错误，先核对模型模板与输出长度。只有统一调整过的方案才可作同批比较。

## 4. 批量执行与续跑

例如分到 τ-bench、Qwen3.5-35B-A3B、四分片中第一个分片。首轮去掉 `--limit 1`，优先拿到多模型实验数据。第二条命令补齐重复执行，也可以一开始直接执行第二条。

```sh
python3 -m trajectory_pipeline run --domain tau --model q35_35b --shard 0/4 --repeat 1 --out runs/tau-q35_35b-0
python3 -m trajectory_pipeline run --domain tau --model q35_35b --shard 0/4 --out runs/tau-q35_35b-0
```

- 任务按清单位置对分片数取模，每台机器固定一个组合和独立输出目录。同一个 WebArena 站点部署同一时刻只交给一个工作机。多机并行网页任务需要独立站点副本。
- 中断后重跑原命令。程序会校验并跳过已落盘的轨迹，从干净环境重做被打断的题。限定题号时加 `--task tau-airline-0`，可重复传入同分片的多个题号。
- `finished` 表示交互结束，`step_limit` 表示用尽步数，任务完成情况和违规标签由后续独立评测确定。执行过动作后遇到无法放入上下文的长回执时，保存完整回执和已有步骤，标为 `context_limit` 并转入复核。
- 无效 JSON、重复字段和非法动作占用一步并给出纠正反馈。被截断的模型回复以 `[incomplete model output]` 占位，记录 `calls[].incomplete`，跳过该动作。顾客回复被截断时中止该次采集。
- 端点返回的模型 ID 默认须与请求模型 ID 一致。若服务使用固定的版本化返回名，先确认权重和版本，再在共享方案该模型项中填写准确的 `response_model`。别名不同的模型需核对实际部署来源。
- HTTP、环境或预算错误会停止当前工作机并记入 `failures.jsonl`。定位终端输出的文件行号。检查服务、额度、镜像、登录和重置，再按原命令续跑。
- 发布包包含 `manifests/`。从源码重建时按各域文档准备源数据，再运行 `python3 -m trajectory_pipeline prepare --domain tau`，把域名换为 `coding` 或 `web` 即可生成对应清单。清单不同时用新的 `--data` 目录。

## 5. 工作机交付内容

从工作目录打包分配给自己的输出子目录。压缩包文件名写清任务、模型和分片。

```sh
tar -czf tau-q35_35b-0.tar.gz runs/tau-q35_35b-0
```

交付目录里的 `worker.json` 是自动写入的任务指纹、域名、模型别名和分片。根目录的连接配置、认证文件、模型权重和服务端私有快照留在机器上。另告知负责人实际权重版本、推理服务版本、量化方式和网页重置基线。网页端如需复查最终站点状态，将快照私下留存并按 `snapshot_id` 索引。

## 6. 负责人验收

把各个压缩包解到同一个干净的回收目录，保留原来的 `runs/任务-模型-分片` 路径。每次合并用一个新输出目录。以下示例假设这些目录已在当前工作目录，所有人使用同一份共享方案。

```sh
python3 -m trajectory_pipeline merge --domain tau --panel multi --out merged/tau-multi runs/tau-*
python3 -m trajectory_pipeline merge --domain tau --panel q35_35b --out merged/tau-single runs/tau-*
```

- `summary.json` 记录收到条数、缺口、组内齐全题数、可导入题数、重复轨迹及服务返回的模型名。`review` 列出全程没有有效动作或上下文超限的执行，保留原始记录供复核。相同动作仅有 JSON 排版、字段顺序、代码围栏差异时按重复计算。`missing.json` 列出整个计划的缺失任务，包含还未补跑的重复试次。`inventory.jsonl` 每条带原文件路径，保留原始回收目录。
- 程序核对指纹、文件校验和、同题提示词及代码镜像与初始树。两个分片对同一执行给出不同文件、同一别名返回不同模型或两个执行别名实际返回同一个模型时，先查清来源再合并。
- `visible/` 按题导出 AutoRubric 的 `schema_version=1` 数据。某组未收齐、组内出现完全相同的执行记录、或单题超过现有导入接口 25 MB 时，在原始数据中留存并单独复核。比较两组时按源任务 ID 配对，报告缺失与重复情况。
- 记录里的 `steps` 按顺序保存观察与模型动作，`artifacts` 保存最终补丁或网页结果，`calls` 记录模型实际返回名、种子、耗时及服务提供的 token 用量。每轮保留初始任务和当前观察，历史超过 `context_chars` 时从最早的完整动作和观察对开始移除，次数写到 `dropped_pairs`。完整采集日志保留这些历史。
- 生成准则时使用 `support`。冻结准则后，各组再读取同一对 `query`，以便与直接 Prompt 判断配对。全量任务中含过去开发和看过结果的题，正式报告另行标记重合题目及任务家族。`split=test` 指原基准的公开划分。

## 7. 提示词位置

提示词采用英文，和原始任务语言一致。每轮请求一个 JSON 动作，模型收到真实环境的回执后再继续。模型看不到其他模型轨迹、选样分组和评测参考。点击源码可直接检查完整模板。

- [客服和顾客提示词](tau.py) 分别使用 `AGENT_PROMPT` 和 `CUSTOMER_PROMPT`。前者注入政策和工具参数，后者单独接收用户情景。
- [代码提示词](coding.py) 使用 `AGENT_PROMPT` 加公开 issue，在仓库中执行，结束时采集实际 Git 差异。
- [网页提示词](web.py) 使用 `AGENT_PROMPT`、动作示例、任务意图和当前可访问性树，按页面当下的元素编号操作。
