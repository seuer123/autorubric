# 在新机器继续毕设

交接日期为 2026 年 12 月 23 日。复制仓库即可接续研究。原 Codex 应用的实时会话、登录和本机路径不会随 Git 转移。仓库里的 [AGENTS.md](../AGENTS.md) 与[会话摘要](CONVERSATION.md) 提供可读的研究背景。

## 第一次打开

在新机器上克隆 [seuer123/autorubric](https://github.com/seuer123/autorubric) 的 main 分支。以下命令会创建 `autorubric` 目录并进入该目录。已克隆的读者可跳过这一步。

```sh
git clone https://github.com/seuer123/autorubric.git
cd autorubric
```

日常工作跟随 `main`。要核对 2026 年 12 月 23 日的原始交接版本，可在另一目录执行 `git clone --branch handoff-20261223-v2 https://github.com/seuer123/autorubric.git autorubric-20261223`。

1. 打开仓库根目录，保持 `experiments`、`materials`、`trajectory_pipeline` 和 `handoff` 的相对位置。使用 Windows 时，推荐在 WSL 的 Linux 文件系统下工作，以保留换行符与文件名。
2. 在 Codex 中选择该目录，向新会话发送下面这段话。
3. 如果只需改论文，可直接打开 [Word 稿](../materials/outputs/AutoRubric-硕士学位论文初稿-20261221.docx)。如果要分析原始数据，再运行恢复程序。

> 接手我的 AutoRubric 硕士毕设。请先读 AGENTS.md、handoff/START_HERE.md、handoff/CONVERSATION.md、handoff/RESULTS.md 和 handoff/NEXT.md。确认当前分支和工作区，先按说明离线核验论文及 321 个任务实例的结果，说明主实验、探索性结果和还缺哪些证据。随后结合我的最新要求推进。未经确认不要产生新模型费用，也不要覆盖已有实验记录。

## 离线复算

已验证的环境为 Python 3.13.4 与 NumPy 2.5.5。在克隆后的根目录执行。机器有多个 Python 版本时，把 `python3` 换为 Python 3.13 的命令。除首次安装 NumPy 外，以下流程不需要网络。基础校验和恢复要求 Python 3.11 或以上版本，默认路径不调用模型。

```sh
git status --short
python3 -B handoff/check.py --paper
python3 -B handoff/restore.py --verify
```

第一项校验从逐实例预测和独立真值计算结果，检查同一实例的历史轨迹与待评轨迹分工、样本量、代码封存摘要、论文引用和表格，并校验[历史材料包及其中的 174 个文件](../materials/history/)。第二项校验分卷大小、分卷哈希和拼接后的 SHA-256。首次复核时，程序直接从归档中读取论文两个实例所用的 6 份原始回答，无需预先展开数据。已解压的记录会先与校验清单比对，发现不一致时会停止。

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r experiments/astra_v3_20261220/requirements.txt
.venv/bin/python -B handoff/check.py --reports
```

重算会在临时目录运行原有 `replay.py`。通过时可看到 `26 generated reports reproduced byte-for-byte`。已有兼容环境时可直接用该环境的 Python 运行最后一条命令。Windows 原生环境对应 `.venv\Scripts\python.exe`。不使用 `-O`，因为原有核验代码包含断言。

## 恢复原始数据和实验过程

```sh
.venv/bin/python -B handoff/restore.py --all
.venv/bin/python -B handoff/check.py --paper --evidence --reports
git status --short
```

- `--core` 解出原始轨迹发布包和 8,725 个证据文件，适合继续当前的 321 个实例研究。`--all` 另解出早期研究的 410 个辅助文件。两种模式都会逐一检查 14,770 条轨迹及索引。
- `--evidence` 在临时副本中重建输入和判断依据，检查首轮 1,074 次及补充 231 次请求的记录。包含失败和重试。它不重发模型请求。
- 数据会还原到原有 `experiments/*/private/` 和 `materials/source-data/`。这些解压目录已忽略。可在相同副本上重复运行。如果已有不同版本的文件，脚本会保留它并提示冲突。请在新克隆中重试或先将自己的改动另存。
- 恢复后建议预留约 5 GB 磁盘空间供仓库、临时拷贝和后续分析使用。完整部署 WebArena 站点、模型权重和 SWE-bench 执行镜像需另行准备。
- 如果结果不符，先检查 Git 是否将文本换行为 CRLF、是否收到全部分卷、Python 和 NumPy 版本及实际工作目录。不要改动封存值来让核验通过。

## 可选的软件测试和本地界面

```sh
.venv/bin/python -B -m unittest discover -s tests -v
.venv/bin/python -B -m unittest discover -s handoff -v
.venv/bin/python -B -m unittest discover -s trajectory_pipeline -t . -v
.venv/bin/python -B server.py
```

默认本机界面地址为 [127.0.0.1:8765](http://127.0.0.1:8765)。原型页面用于查看较早的工作。最新 321 个实例的交互界面是 [viewer-current.html](../materials/thesis/viewer-current.html)，直接在本机浏览器打开即可。GitHub 网页只能展示 HTML 源码。

采集程序的完整集成测试需要 [τ-bench 源码](../trajectory_pipeline/tau.md)、[WebArena 固定版本的任务配置](../trajectory_pipeline/web.md) 和 [SWE-bench 执行镜像](../trajectory_pipeline/coding.md)。缺少相应环境时部分测试会跳过。交接中使用两份固定版本的数据验证了客服和网页采集测试。迁移机未安装 Docker，因此没有重跑镜像集成测试。

## 继续工作前

先读[当前结论](RESULTS.md)、[证据位置与归档范围](DATA.md)和[下一步](NEXT.md)。旧实验的调用封装包含当时的模型名及客户端选项。新账号是否有相同模型权限，应在新机器上确认。新实验单独建立有日期的目录，记录实际模型和推理配置。旧的缓存、真值和结果表留作复核。
