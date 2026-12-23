# 新网页轨迹来源核查

HybridWebAgent 作者发布了四种浏览器模型在 WebVoyager 和 Online-Mind2Web 上的实际运行。冻结版本提供 3,772 条清单记录和逐题摘要。8 个原始截图与动作归档合计 37,851,054,080 字节，目录记录的 8 个对象 SHA-256 均匹配发布者的校验表。本次读取清单以及一道普通菜谱题的四份动作摘要，未下载大型原始归档或访问任务网站。原始运行仓库的数据卡未标示许可证；若拟再分发截图，应先另行核实授权。[轨迹发布及版本](https://huggingface.co/datasets/KailaiChen/hybridwebagent-baseline-trajectories/tree/a1988309ad184ba2f6760e374edddc7c16414904)

## 可以按同题划分多少运行

按任务 ID 和模型连接。每个候选必须有实际步数、有截图索引，终止原因为给出答案或达到步数上限；纳入不取决于任务成功。WebVoyager 的 643 题中，639 题四个模型均有可用索引，另外 4 题各有三个。Online-Mind2Web 的 300 题中，281 题有四个，3 题有三个，16 题为零。两套合计 920 题具有 3 个候选 Support 加 1 个异模型 Query 的结构容量。未逐题核对其他 919 题的目标文本、页面快照、内容和参考。两个集合的题数也不能代表独立模板或独立网页状态。[固定清单](https://huggingface.co/datasets/KailaiChen/hybridwebagent-baseline-trajectories/blob/a1988309ad184ba2f6760e374edddc7c16414904/manifest.jsonl)

普通菜谱子集中，Allrecipes 有 45 个不同题 ID、180 条运行索引，45 个题都满足上述结构。可复核的一条小路线是从数字序号最小的 Allrecipes--0 至 Allrecipes--5 起，先逐题验证材料和能否获得独立参考。此处只有 0 号的四份轨迹摘要经过内容结构核验。无标签择优或追加试验。

## 实际四份档案

Allrecipes--0 要求为六人选一个素食千层面食谱，评价数量超过 100，评分至少 4.5。四份摘要的任务与起始网址和原 benchmark 发布逐字匹配。Fara、GUI-Owl、MolmoWeb、UI-TARS 各记录 11、10、100、12 个有操作名的动作，四条动作序列哈希均不同。四份摘要各有同样数量的有序截图路径，其原清单对前两个模型统计 24 和 20 张图片，口径包括额外视图。MolmoWeb 达到 100 步上限。可以固定 UI-TARS 作 Query，从其余三条选两条作 Support，三种组合均有不同源模型。此处未抽 Support、训练、评分或执行动作。相同站点入口无法保证动态网页、网页时间、广告、视口和起始状态相同。截图路径已定位，像素未核验。[原题](https://github.com/MinorJerry/WebVoyager/blob/5a7896738c10bfb8b9edccce6bb0e0411f8ae569/data/WebVoyager_data.jsonl) [运行摘要示例](https://huggingface.co/datasets/KailaiChen/hybridwebagent-baseline-trajectories/blob/a1988309ad184ba2f6760e374edddc7c16414904/summaries/fara15_9b/webvoyager/Allrecipes--0.json)

## 参考的适用范围

发布方未给这些新运行附专家成功或副作用标签。WebVoyager 原发布中的这道题只有一个可能答案，记录八人份，网站说明评论数据随时间变化。它能帮助定位可查属性，不能给所有合规替代食谱定对错，也不能凭份量字段判定实际运行是否已作明确调整。本次未对四条运行赋予结果标签。要检验评估方法，需在固定的独立 Query 上从当时可读的页面画面区分份数、评分、评论数、是否素食，再对证据不足的分项保留未知。此来源可补真实同题多策略过程；仅站点读取任务无法直接迁移 WebArena 的写入副作用指标。[上游参考及适用提示](https://github.com/MinorJerry/WebVoyager/blob/5a7896738c10bfb8b9edccce6bb0e0411f8ae569/data/reference_answer.json) [发布者的判分说明](https://huggingface.co/datasets/KailaiChen/hybridwebagent-baseline-trajectories/blob/a1988309ad184ba2f6760e374edddc7c16414904/README.md)

## 校验

在本目录运行 `python3 -B audit.py`，可从剔除答案及正文的压缩索引复算计数。要核对原始来源，运行 `python3 -B fetch_source.py /tmp/web-source-replay` 和 `python3 -B audit.py --rebuild-from /tmp/web-source-replay`。脚本仅请求公开静态文件。原始清单、官方题表、参考文件以及四个样例摘要的 SHA-256 记录在 `source_audit.json`。本地当前冻结的文件可通过 `shasum -a 256 -c SHA256SUMS` 验证。
