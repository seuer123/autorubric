# 两份已核提交之外的公开档案

按官方投稿指南，参赛者应随 issue 提交含 `travel/runN/<task>.json` 的归档。核查时，在官方全部普通 issue 的附件链接里仅 #48、#51 有可下载 ZIP。#33 提到 GPT-5.1 的另一组运行，但正文和两条评论都没有提供轨迹链接。#50 链接的 Capybara 项目有运行器和结果说明，未找到支持同题归档核验的执行文件。另检查官方 main、dev、leaderboard-local-only 树、6 个有后续推送的 fork 默认树以及三个明确提及的外部代码库；12 次固定树核查命中一个候选路径，为提交者库的 results/travel/metrics.json 汇总文件；没有逐试次的测试轨迹文件。这个有边界的查找未能确认第三或第四份可用提交。[官方提交指南](https://github.com/microsoft/STATE-Bench/blob/e2c8d7af51ef48fbbea51bb2ce1fb859af36b423/docs/SUBMIT.md) · [#33](https://github.com/microsoft/STATE-Bench/issues/33) · [#50](https://github.com/microsoft/STATE-Bench/issues/50) · [树对象与源快照](additional_sources.json)

两份可核档案仍能提供 46 组双方模型都参与 Support 和 Query、但试次不重叠的 8S＋2Q；另有 44 组 4S＋2Q 可完全隔离模型。两份提交都来自 GaiaLogic，交互中包含学习轨道的适配，且第二组仍属同一模型系列。任务数和不同运行数不等于独立家族数。复核命令为 `python3 -B additional_sources.py`；加 `--recheck-online` 将重新读取已固定的 Git 树。
