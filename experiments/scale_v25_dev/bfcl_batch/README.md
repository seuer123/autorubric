# BFCL 普通出行与客服工单材料

28 道事先登记的 base 题全部通过结构核验。13 道仅使用 TravelAPI，15 道还使用 TicketAPI。第 150 题的四条轨迹及部分参考曾在 v24 查阅；本轮其余 27 题首次逐轨迹核验。每题固定 DeepSeek、Qwen 和 Claude 各一条候选轨迹，GPT-4.1 一条独立评价轨迹。同一模型在各题重复，题目的业务模板也可能相关。

## 可用材料

使用 **v2/**。其中 `admission.json` 逐题列角色来源与检查；`tasks/` 给出公开用户文字、初态和对应散列；`support/` 与 `query/` 物理分开。`v2/reference_first.lock.json` 只列 14 道新题的评价材料，`v2/reference_last.lock.json` 只列后 13 道。此前看过的 150 题单列，两份参考锁都未包含。每一条模型档案唯一匹配公开题号、所有用户回合和该题初始环境；源记录的偏移和 SHA256 可逐条回查。

112 个自然历史共含 617 对有序操作和真实工具回执、448 次用户提问、448 次对客答复、876 个模拟器状态快照。独立评价角色包含 160 对操作与回执。160 和 187 两题的 Claude 候选有完整对话但没有工具调用，均按登记口径保留。24/25 两轮同用的第 150 题事件索引可以直接对照。

每个事件带原始位置与对应值散列。`state` 源自 `state_info`；`tool` 的 `call_id` 按同一步原生顺序与对应操作联接。日志未给每笔原生 ID 时，记录该局限。Qwen 的请求读取提供商解码后的调用及参数。通用 `native_error` 为 null 时，读者仍需依据具体回执和公开操作规范判读。工具调用/回执数也不能直接解释为任务成功率。

## 投影与复算

v1 中少数自然话语保留了模拟身份参数；模型和读者使用加固后的 v2。v2 保留每条记录、事件、金额、现场条件及原角色，针对用户名、口令、证件、卡与业务编号使用任务内稳定别名。逐案状态摘要在 `v2/privacy_scope.json`；短数值或普通词可能与业务名词重合，通用泄漏计数只检查可区分的值，短标识另查明确的上下文。判断证件格式或复述拼写时应考虑别名的局限。

运行 `python3 verify.py` 可离线核对来源绑定、结构、投影、两份参考名单及交付散列。需要从空缓存重新提取时，按 `python3 sources.py`、`python3 ingest.py`、`python3 project.py`、`python3 v2/build.py`、`python3 v2/privacy_check.py` 顺序使用固定公开归档。复取期间 `.stage` 暂存已登记题的允许字段，交付不含临时目录。公开目录与校验所用实际响应体字节见 `costs.json`。提取过程中没有模型请求，也没有执行归档里的任何工具操作或读取官方成绩。

[归档发行版](https://github.com/HuanzhiMao/BFCL-Result/tree/cadd76a8dc62984e7bf15ecaf358f070bae745cc/2025-12-16/result) · [运行当期工具规范](https://github.com/ShishirPatil/gorilla/tree/26ad99ed327fc47fc7c8b91b43378c5709125a06/berkeley-function-call-leaderboard/bfcl_eval/data/multi_turn_func_doc)
