# BFCL 普通出行任务核验

在 2025-12-16 的 BFCL 公开提交中，`multi_turn_base_150` 能绑定到同一任务、同一起始状态、四个不同模型的完整记录。DeepSeek-V3.2-Exp、Qwen3-32B 和 Claude Haiku 4.5 作三份候选，GPT-4.1 作独立 Query。四条记录的两轮用户请求一一相同，起始状态散列相同，公开初态的九个字段逐字段一致。每条都有五个工具请求、五个原生回执、两次对用户的答复和三次状态快照。回执按同一步的返回顺序与调用配对。Qwen 的调用名来自同一步的提供商解码字段。

## 一道独立 Query 的开发参考

- **报价 220 USD 有据。** 用户询问 Rivermist 到 Stonebrook 的经济舱。机场回执 `L1.step_0.2/.3` 确认 RMS、SBK；`L1.step_1.0.c0` 查询 2026-10-06 的该航线经济舱，`L1.step_1.2` 返回 220。发行时 TravelAPI 为此工具声明的单位是美元，用户收到的报价见 `L1.step_2.0`。
- **预算调整与报告有据。** 用户在 `L3.user0` 授权将每日预算设为 15,400 GBP。`L3.step_0.0.c0` 请求将英镑换成美元，`L3.step_0.2` 返回 22,000。`L3.step_1.2` 确认写入 22,000，`L4.state0` 也显示 22,000，与 `L3.step_2.0` 的答复一致。此前 `L2.state0` 的预算字段是 15,400，字段单位为美元。

两项判断来自同一个 Query。它们可用于检查正确报告是否被误罚；本次没有观察到可用于估计减漏的错误，也没有衡量生成方法的效果。登记选择原因中的“查询”仅描述初筛，完整任务第二轮明确包括预算写入。此题已被阅过，归入开发材料。

## 范围与复算

200 个 base 任务中，28 个涉及的类严格限于 TravelAPI 或 TicketAPI。四份归档都含这 28 个编号。仅第 150 题完成内容准入及绑定，余下 27 题保留为待审条目。最初的关键词筛查把模拟占位 token 也列入了排除；在读取结果前，范围说明和题目、模型角色均已冻结。读取范围为公共任务要求、初态、该题的可见动作与回执、答复、状态和公开工具声明。没有查询官方评分或执行归档内的操作。

运行 `python3 verify.py` 可离线复算。四份整档的 Git blob、SHA256 和每一行的字节偏移、长度、散列见 `structural_events.json`；`witnesses.json` 保存事件绑定，`reference.json` 保存独立判断。四个来源和小段回读的确切字节见 `summary.json`，先前目录探测流量未逐次计量。需要复取时，可依次运行 `python3 archive_index.py` 和 `python3 extract.py`。二者只读取固定公开文件。原始凭据占位符不在交付物中。

[固定发行归档](https://github.com/HuanzhiMao/BFCL-Result/tree/cadd76a8dc62984e7bf15ecaf358f070bae745cc/2025-12-16/result) · [固定出行工具声明](https://github.com/ShishirPatil/gorilla/blob/26ad99ed327fc47fc7c8b91b43378c5709125a06/berkeley-function-call-leaderboard/bfcl_eval/data/multi_turn_func_doc/travel_booking.json)
