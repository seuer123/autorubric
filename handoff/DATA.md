# 归档内容与数据位置

本次整理从本地 AutoRubric 主分支 `7aaa105ce51c321eac940e01a0939ce7e76bc2d2` 开始，原公开远端在迁移检查时为 `cb0da0599afff5bfeb675221d250e83371bcac7c`。其后五次本地提交均包含在 Git 历史中。工作副本里的程序修改、采集程序与开发实验也已纳入。原项目说明存为 [README.legacy.md](../README.legacy.md)，原工作区保持不变。

## 资料和代码

| 路径 | 用途 |
|---|---|
| [materials/originals](../materials/originals/) | 选题、调研、开题、提纲、阶段汇报、早期第六章等原始文件 |
| [materials/outputs](../materials/outputs/) | 主要阶段的 HTML 报告、12 月 19 至 21 日的 Word 稿、采集包、实验复核包 |
| [materials/thesis](../materials/thesis/) | 最新论文 PDF、结构化源文件、图表、复核页、Word 生成和校验程序 |
| [materials/weekly](../materials/weekly/) | 飞书导师周报离线快照，保留三张表与 12 月 23 日读取到的下周计划 |
| [materials/history](../materials/history/) | 另存的 174 份早期实验输入、分章修订稿、报告和图表程序，提供 [包内索引](../materials/history/index.tsv) |
| [trajectory_pipeline](../trajectory_pipeline/) | 三类任务的执行适配、提示词、采集、分片合并和审计 |
| [materials/outputs/autorubric-collection](../materials/outputs/autorubric-collection/) | 发给采集方的程序及 165、812、500 个任务的清单，包含历史计划 |
| [experiments/local_14770_20261213](../experiments/local_14770_20261213/) | 实际本地模型配置、执行索引、候选配对和早期统计 |
| [experiments/trajectories_v1_20261214](../experiments/trajectories_v1_20261214/) | 原始脱敏发布包的导入与核验、历史并列对照、早期小规模评判 |
| [experiments/reference_contrast_20261214](../experiments/reference_contrast_20261214/) | 客服参考操作、网页独立验收与代码修复参考资料 |
| [experiments/paired_v2_20261214](../experiments/paired_v2_20261214/) | 早期本地模型配对试验、Django 验证及复核过程 |
| [experiments/astra_v3_20261220](../experiments/astra_v3_20261220/) | 当前论文主实验、补充实验、统计结果、算法和核查入口 |
| [experiments/three_domain_20261202](../experiments/three_domain_20261202/)、[formal_v1](../experiments/formal_v1/)、[multitrace_direct_v1](../experiments/multitrace_direct_v1/) 和 `scale_v*` | 三类任务的早期探索、正式验证、扩量与 75 组开发目录。分母、数据集和方法随版本变化 |
| [docs](../docs/)、[research](../research/)、[data](../data/)、[lab](../lab/)、[scripts](../scripts/)、[tests](../tests/) | 原始原型、早期研究方案与数据、通用实现、开发脚本和测试 |
| [materials/history-tools](../materials/history-tools/) | 早期汇报和自测工具，保留部分旧机器路径。正式复核使用 handoff 下的入口 |

## 分卷及完整性

[分卷清单](archives/manifest.json) 记录每个文件的字节数和 SHA-256。每卷最大 24 MiB。分卷直接纳入 Git，不依赖 Git LFS、外部网盘、个人缓存或原机器目录。每个文件集都有独立索引。恢复过程校验路径、类型、大小及内容，遇到不同版本的既有文件会停止而不覆盖。

| 文件集 | 克隆后内容 | 恢复位置 |
|---|---|---|
| trajectories | [上游脱敏轨迹包](https://github.com/adamscare/autorubric-local-experiments/releases/tag/trajectories-v1) 的原始字节，96,260,269 字节 | `experiments/trajectories_v1_20261214/private/` 及其 `runs/` |
| evidence | 8,725 个文件，共四个实验目录。包含历史与待评证据、已保存的模型输入输出、验证结果、实际批次及中间文件 | 四个对应实验的 `private/` 子目录 |
| historical | 410 份早期候选数据、开发输入、源快照及辅助资料 | `materials/source-data/` |

原发布包的 SHA-256 为 `e038769c1f74c5ceb5f3fd3188e1133c0088e567652e2714ef7d00f554664c5a`。14,770 个执行记录含 657,066 步，原发布包已有 5,055 个记录含遮盖处理。归档保留发布版，无法将被遮盖的原文还原出来。上游最初的统计归档和后续的轨迹正文均可在本项目中查到。

## 追溯单个实例

1. 在 Astra 目录的 `references.csv` 里按 `task` 找到实例的 `key` 和独立结果 `target`。例如 `web-320` 对应论文第四章的退款案例。
2. 同一个 `key` 在 `selection5.csv`、`adaptive_selection.csv`、`signals.csv`、`decisions.csv`、`predictions.csv` 和 `follow_predictions.csv` 中关联所选轨迹、判定分歧、准则版本和评判。`t13589` 表示历史轨迹中的第 1、3、5、8、9 条。
3. 恢复数据后查看 `private/keys.csv` 中的 `jobs` 与 `query`，分别映射历史执行和独立待评执行的文件编号。完整记录位于 `experiments/trajectories_v1_20261214/private/runs/<执行编号>.json`。
4. `private/history.json`、`private/queries.json` 是实际用于评测的精简材料。`private/attempts/` 与 `private/post/attempts/` 是首轮和补充实验的模型请求与回复。`provenance.csv`、`follow_provenance.csv` 可核对批次和复用来源。

## 迁移范围

- 未移动 GitHub、模型平台、飞书的个人登录、令牌、浏览器会话或本地环境变量。保留项目已有的无密钥配置示例。归档中的第三方基准包含模拟身份、测试字段和仿真任务的字符串，请按研究数据离线使用，勿当作账号登录信息。
- 旧 `scale_v46_dev` 的两份仿真样例中，替换了模拟站点的登录和订阅字段。[替换记录](legacy-redactions.json) 只列路径和变更前后摘要。对应旧开发实验若按原文件哈希核验会有两处差异。该处理未更改当前 14,770 条发布轨迹或 Astra 实验。
- 排除 Python 虚拟环境、可重装依赖、约 923 MiB 的旧模型权重、嵌套 Django Git 镜像、浏览器缓存、临时登录和传输诊断、临时渲染和重复的解压副本。旧本地模型及 Django 环境的重建办法见 [REPRODUCE.md](../experiments/paired_v2_20261214/REPRODUCE.md)。启动新的真实模型调用需要新机器具备相应账户和资源。
- 飞书正文和周报提供离线工作版本。云端评论、个人权限、编辑历史、完整聊天日志和桌面软件状态均不在本次迁移范围内。原始研究文件保留作者署名。第三方代码与数据的许可和使用条款见各自来源。

