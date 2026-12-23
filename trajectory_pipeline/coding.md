# SWE-bench Verified 代码修复采集

固定使用 Verified 的 `test` 全集，覆盖 12 个项目的 500 道题。每条轨迹从独立容器开始，模型读取 GitHub issue，执行命令、修改代码、运行测试，最后交回实际补丁。[数据集固定版本](https://huggingface.co/datasets/princeton-nlp/SWE-bench_Verified/tree/c104f840cc67f8b6eec6f759ebc8b2693d585d4a)

## 服务器准备

从包含 `trajectory_pipeline/` 的目录执行。使用 Linux x86-64 服务器，安装 Python 和 Docker Engine，确保运行账户可以访问 Docker。Docker 在首次遇到某个实例时拉取镜像，后续复用本机缓存。建议按分片规划磁盘空间，持有全部实例镜像可能需要 TB 级空间。[SWE-bench 的 Docker 指南](https://www.swebench.com/SWE-bench/guides/docker_setup/)

```sh
docker version
docker system df
docker pull --platform linux/amd64 docker.io/swebench/sweb.eval.x86_64.astropy_1776_astropy-12907:latest
AUTORUBRIC_TEST_DOCKER=1 python3 -B -m unittest -v trajectory_pipeline.test_coding
```

确认 6 项测试通过。真实镜像测试直接运行两次同题容器，检查依赖、初始空补丁、新文件、命令超时和重置，全程零模型请求。在工作机配置 `worker.json` 的 `coding.pull_timeout` 可以调整镜像拉取和启动的超时，默认 900 秒。每个容器限 2 CPU、6 GiB 内存和 512 个进程，隔离网络，最长保留 4 小时，任务结束即删除。

## 任务清单

收到 `manifests/coding.json` 的工作机直接使用它。只有负责生成清单的人需要原始数据。以下两种方式任选其一。

- 使用本地 JSONL。把 `worker.json` 中的 `coding.snapshot` 指向文件。每行包含 `instance_id`、`repo`、`base_commit`、`problem_statement`，适配器只提取这四列。执行 `python3 -m trajectory_pipeline prepare --domain coding`。
- 从 Hugging Face 获取固定版本。在虚拟环境中运行 `python3 -m pip install datasets`，移除工作机设置中的 `coding.snapshot`，然后运行同一条准备命令。

清单生成前先按 `instance_id` 排序、校验公开输入的 SHA-256。题目、提交或题量不符都会中止。标准补丁、测试补丁、测试标签和提示信息留在原始数据源。校验通过后用 `python3 -m trajectory_pipeline plan --domain coding` 与其他工作机核对任务数和研究标识。

## 运行一条模型轨迹

配置好对应模型服务和本地 `worker.json` 后，先在本地服务上执行一条。

```sh
python3 -m trajectory_pipeline run --domain coding --model q35_35b --task astropy__astropy-12907 --limit 1 --out runs/coding-q35_35b
```

核对输出的 `records/*.json`，包含模型动作、命令输出和最终补丁后，可省略 `--task` 与 `--limit` 在同一目录续跑。若打算用多个分片，在首次试跑时就带上分片参数，每个分片使用单独目录。

[coding.py](coding.py) 中的 `AGENT_PROMPT` 要求模型每轮只返回一条 JSON 动作。下面是分属不同轮次的动作示例。

```json
{"action":"bash","command":"git status --short"}
```

```json
{"action":"finish","summary":"Updated the implementation. The focused test timed out."}
```

命令在容器内的 `/testbed` 目录运行，每轮开启新的 shell，文件改动保留。每条命令默认限时 120 秒。输出超过 1 MiB 时，采集器保留开头和结尾各 512 KiB，再按字符预算展示两端，保留末尾测试摘要并标记中间省略。默认展示 10,000 个原始字符。需要修改这些条件时，在共享方案的 `limits.coding` 下统一设置 `command_timeout` 和 `max_output_chars`。命令超时通常返回退出码 124，模型可以据此继续执行。若采集器未能取得有效退出码，工作机停止当前轨迹，便于排查并从头重试。

## 回传与排查

每道题使用官方 `swebench/sweb.eval.x86_64.*:latest` 镜像。启动时核对题目基线提交，允许官方安装依赖后增加的 `SWE-bench` 提交。已逐项核对 500 个任务的上游镜像名、基线提交和环境构建脚本。[官方任务仓库](https://github.com/SWE-bench/swe-bench-tasks/tree/3d07b464b7b311a0cbfb5ed5b2d8a3b96f84a33d/tasks) · [官方运行器镜像选择](https://github.com/SWE-agent/mini-swe-agent/blob/04d809ceab9df28f9adaed044884180159172930/src/minisweagent/run/benchmarks/swebench.py)

- `artifacts.image_id` 与 `artifacts.initial_tree` 记录镜像和初始文件树。同题各工作机应使用相同的镜像内容，遇到差异请统一镜像后重采受影响的轨迹。
- `artifacts.model_patch` 是相对初始文件树的 Git 差异，包含新增且未被 Git 忽略的文件。程序保留空补丁，超过 8 MiB 或无法按 UTF-8 读取的补丁会中止采集。实际修复效果留给独立评测。
- 若遇到 Docker 启动错误，可针对出错的任务 ID 重新运行上方的拉取和检查命令。镜像名称中要把 ID 的双下划线替换为 `_1776_` 并转小写。容器故障中断时修复环境，再运行原命令，工作机会重试缺失任务。
