# BrowseComp-Plus 只读报告迁移登记

已固定四个独立开发方的归档角色。发布方汇总显示每个角色覆盖同一基准的 830 道题，均无缺题或额外题。四份归档合计 3,320 条发布方报告的候选记录及 1,379,185,399 字节。后续逐题身份交集、独立真值与原始证据仍需核对。本轮只读取固定目录和发布方汇总，未打开题目、标题、答案、引用文档或候选轨迹。[固定目录](https://huggingface.co/datasets/liuqi6777/bcp_search_agent_trajectory/tree/af778a3994cfcb30a8a9ab5abcbcb7c7fcbf645f) · [发布方汇总](https://huggingface.co/datasets/liuqi6777/bcp_search_agent_trajectory/blob/af778a3994cfcb30a8a9ab5abcbcb7c7fcbf645f/manifest.json) · [本地登记](manifest.json)

## 固定角色

- **S1 DeepSeek V4 Pro** 使用 `ds4pro/predictions.jsonl`。发布方记录 824 条 `answer`、6 条 `incomplete`。
- **S2 Moonshot Kimi K2.6** 使用 `kimi26/predictions.jsonl`。发布方去除 137 条重复记录，保留 693 条 `answer`、137 条 `incomplete`。
- **S3 Alibaba Qwen3.5-35B-A3B** 使用 `qwen35-35b-a3b/predictions.jsonl`。发布方记录 819 条 `answer`、11 条 `incomplete`。
- **Q1 Z.ai GLM5.1** 使用 `glm51/predictions.jsonl`。发布方记录 749 条 `answer`、81 条 `incomplete`。

终止状态是发布方的运行统计。后续应保留全量分母并独立核对事实正确性、报告与检索回执的对应关系以及证据不足的情形。固定登记中的 Git 对象 ID 指向 LFS 指针，LFS SHA-256 对应候选归档的完整字节。脚本对每个角色交叉核验目录及汇总的长度和 LFS 摘要，并验证发布方汇总本身的 Git blob 和 SHA-256。本轮未下载归档重新算哈希。v69 已在同一发布版本上验证四份归档可匿名访问。[v69 可行性核对](../../scale_v69_dev/source_feasibility/README.md)

## 适用范围

该登记用于只读搜索后的事实报告迁移。后续需先按发布的题目身份分别连接三个 Support、一个独立 Query 及 BrowseComp-Plus 的独立答案和来源，再查候选实际收到的检索回执。现阶段真实逐题匹配率、可复核报告数量和早期更正规模未知。此设置没有业务写入回执和权限授权事件，两类主实验端点仍需原有工具任务的独立证据。[BrowseComp-Plus 上游基准](https://github.com/texttron/BrowseComp-Plus) · [候选轨迹研究](https://arxiv.org/abs/2608.01913)

在此目录运行 `python3 -B pin_metadata.py --verify` 可重算目录和汇总的固定登记。该命令只发两个匿名元数据请求。[登记脚本](pin_metadata.py)
