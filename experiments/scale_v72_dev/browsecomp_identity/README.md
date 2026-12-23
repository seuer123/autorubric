# BrowseComp-Plus 只读报告迁移的身份核验

四份固定模型归档实际各有 830 个问题，共 **3,320 条运行**。逐题比对精确题干 SHA-256 后，四个角色的交集是 **830 道**，且 **830/830** 均唯一映射到独立官方题号。原轨迹 JSONL 未保留显式官方题号，因此不能靠行序或同样的总数连接。此阶段保留任务与行位置、终止状态及结构计数；未读取发布轨迹中的参考答案字段或独立答案列来评判结果。[规模结果](identity_census.json) · [四角色字节地址](role_addresses.json) · [协议](protocol.json)

## 参考如何建立

官方测试集六个固定分片的 `query_id` 与两份官方相关性索引的题号集合完全一致。随后仅投影官方测试集的 `query_id` 与 `query` 列。按发布方公开的转换规则，在本地内存中恢复题干字节并立即算哈希。没有保存或输出明文，也没有请求答案列或语料正文。830 个官方题干的精确摘要均唯一，并与四个角色中的原始摘要逐项一致。工具保留了按发布者描述去除首尾空白的敏感性摘要；实际连接均使用精确摘要。[官方标识核验](reference_scope.md) · [本地题干哈希映射](official_question_map.json) · [发布方公开转换](https://github.com/texttron/BrowseComp-Plus/blob/046949032b0328319cc9a02663a759ec601d9402/scripts_build_index/decrypt_dataset.py)

## 轨迹形状与保留分组

- 四个固定角色分别为 DeepSeek、Moonshot、Alibaba 提供三条候选历史，Z.ai 作独立评价。候选历史每题可三选二。Q1 有 749 条可见终答、81 条未完成；830 条 Q1 都保留至少一次可绑定工具回执。四角色均有可见终答及可绑定回执的交集为 **646 道**。回执可见与报告正确分别核验，未完成位置保留在分母。[归档结构盘点](identity_census.json)
- 仅按官方身份摘要的固定排序，登记 **24 道校准题和 806 道保留题**。校准的评价侧有 23 道可见终答、24 道有可绑定回执。登记和分组没有按预测好坏或答案筛选。已逐行验证 3,320 份候选记录的字节地址，以及 24 道校准题的独立参考分片和行位置。上述地址尚未用于审阅正确性或生成规则。[校准评价角色](calibration/query.json) · [校准独立参考地址](calibration/reference_addresses.json) · [保留侧登记](unopened_reserve/query.json) · [验证收据](verified_addresses.json)

此来源可规模化审计同一只读检索任务的末答和报告依据。是否存在足量的明确失实断言、证据不足及后续更正，需要实际参考盲审。涉及授权和业务写入的主实验仍使用对应的工具执行任务。[正式三域实验](../../formal_v1/README.md)

## 复核

运行 `python3 -B download.py --verify-only` 核对 1,379,185,399 个固定源字节。`python3 -B candidate_index.py --output <新的临时路径>` 重造只含结构的候选索引，比较 `candidate_index.json`。`python3 -B join.py join` 重算四路题目及独立题号匹配；`python3 -B verify_addresses.py` 对照归档重验字节地址，且不会解码任何候选内容或官方答案。官方题号及题干摘要的两段核验分别见 `reference_pin.py` 和 `project_questions.py`。[下载回执](download_receipts.json) · [设计锁](design.lock.json)
