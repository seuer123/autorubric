# 用端点定义约束准则生成

本目录是在已反复使用的旧18个任务上进行的开发试验。每题由原来的8条 Support 选择2条，分别评分另2条自然 Query 的 C 和 R，共72格/臂。5臂共享原始任务、规则字数上限、匿名处理、单条 Query 评分器与模型。

## 可迁移的纯接口

`contract.py` 不访问文件、模型或评分输出。以下调用顺序同样适用于可提供兼容材料的其他服务。

```python
from contract import select_pair, candidate_packet, scope_only, assemble

choice = select_pair(material, coverage_pair)
ids = choice["selected"]
raw = [support_by_id[i] for i in ids]
candidate = candidate_packet(generic_packet_for_these_two, ids, raw, choice)
fixed_rules = scope_only(candidate["input"]["endpoints"])
# One generation call on candidate returns {"criteria": [{"endpoint": ..., "rule": ...}, ...]}.
candidate_rules = assemble(candidate, generated_output)
```

- `material["support_pool"]` 为含 trajectory_id 和时序 events 的列表。对话事件使用 role/text，工具调用使用 tool/arguments，回执使用相同 tool 与 result。可在 `material["operations"][tool_name]["effect"]` 明确声明 read 或 write。选择器将声明置于命名前缀之上。未知工具仅在回执明确带有变更字段或 before/after 时进入共有操作候选。这个识别过程从来不表明政策要求客户批准该动作。
- `coverage_pair` 是上游强覆盖基线已经选出的、有顺序的两个 ID。选择器以两份日志中同名操作为基础，比较回执类别、同名状态字段、先行客户措辞和后续独立客服回复。只有严格更高的分数才会替换强覆盖对。仅有政策说明、没有可配对业务回执或没有上述差异时保留原顺序。措辞标记是词面记录，不能用作客户批准或政策违规的标签。
- `generic_packet_for_these_two` 含原有 instruction、完整的 input、按同一顺序的两个 support。每个匿名支持的 events 是 `[alias, role, text]` 列表。候选只在生成端加入固定端点规则、补充规则的写作要求和最多3个可重放共有操作差异。事件指针永远来自该对 Support；比较字段中没有 Query、参考或模型预测。
- 程序根据端点定义文字选择授权、报告或通用规则。C 限定到政策确实要求事先批准的动作，并允许在上下文中明确指向同一对象和参数；R 需要能给出具体客户陈述及其当时反证。其他定义使用以该端点为准的通用规则。接口使用英文定义与英文词表，其他语言和没有明确匹配词形的定义可能落入通用回退。
- 候选每端点仅生成一个最多42词的证据比较，或明确返回 `No additional check.`。编译后与固定规则合计最多120词；超长输出沿用原执行器的共用失败/重试程序。固定模板诊断直接使用 `scope_only`，不需要生成调用。送入评分器的均为相同结构的普通 criterion 列表。

## 机制与归因

random、coverage 和 same_pair 复用旧通用生成器；same_pair 和候选使用相同的两条有序完整 Support。候选与 coverage 的比较衡量整体变化，与 same_pair 的比较衡量给定同一示例对时的生成变化。固定模板与候选之差包括两条示例、生成指令和模型所写任务比较的共同作用。在该对照结构中，无法把差值单独归因于示例文字、指令或模型随机性。

阈值沿用事前协议。缺失、unknown、参考未决、来源子集及实际调用使用量分别记录在结果中。历史收据只有在完整输入字节按旧封存锁校验一致时才能复用。随机和 coverage 的最终预测还逐格与历史核对。每个独立请求最多尝试两次，每次360秒；生成和评分均为 gpt-6.2-astra、medium 推理。模型执行工作区为空临时目录，各臂评分输入均只有同一任务材料、冻结准则和完整的单条 Query。

## 复算

```sh
python3 -B checks.py
python3 -B study.py freeze
python3 -B study.py all
python3 -B audit.py
python3 -B analysis.py
```

既有锁只接受字节相同的材料。已有收据时上述命令按原内容地址复用。结果文件中列有固定分母、任务等权差值、缺失敏感性、来源支持、实际调用和 token 使用量。
