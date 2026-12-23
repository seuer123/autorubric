# 18题前瞻性开发复验

按封存队列纳入所有18个已见家族的新任务，航空和零售各9个。2026年12月2日18:00:14（上海时间）锁定生成输入，18:24:44锁定全部预测。每题8条Support供四种方法选取2条，2条独立Query分别评分。规则生成共72个逻辑位置，测试评分共144个逻辑位置；每次评分同时回答C和R，共288个端点，全部有结果。这批结果与此前6题分开保存。

四种方法为 random、coverage、grounded_direct 和 grounded_ledger。execute.py 调用原 fresh/method.py 的选取、证据别名、生成输入与固定提示逻辑，按同一构造生成评分输入。各方法共享候选池、政策和原始脱敏证据，账本按相同内容散列合并物理请求。每次调用创建隔离工作目录，沿用原默认模型 gpt-6.2-astra、medium、只读和禁用工具的协议。没有使用独立参考。

## 运行和用量

45份不同生成输入经历47次应用层CLI尝试，90份不同评分输入经历90次。两份初次生成结果超过每端点120个英文词的上限，按既定协议各重试一次后有效。137次尝试均有用量日志，未观察到模型工具动作。每次CLI调用都还记录了内部TLS握手失败后的重连提示，保留在原始尝试日志中。最长生成输入67,284字节，最长评分输入41,284字节，均低于共同硬上限160,000字节，无截断、超限、跳过或缺失格。

生成阶段报告1,287,705个输入token（其中缓存823,552）、15,371个输出token。评分阶段报告2,144,601个输入token（其中缓存1,569,792）、19,201个输出token；另有810计入提供方 reasoning_output_tokens 字段。成本为提供方实际回传的token计数，不推算货币费用。costs.json 按臂登记逻辑用量，同时独立保存去重后的实际用量。

## 复核与数据接口

- gen_index.json 将任务和方法映射到准则回执；generation_status.json 列出全部72个预定位置。
- score_index.json 保存测试轨迹的匿名事件别名与原事件编号映射。predictions.json 的 rows 有 task、query、arm、endpoint、state、source_event_ids、reason、gen_id、score_id、missing_reason。
- 每次调用对应的输入、成功输出、原始回复、失败尝试和用量按不可变内容散列归档。design、generation、evaluation_inputs、predictions 四个 lock 的 files 均使用仓库根目录相对路径。最终预测锁 SHA256 为 c3098b8e2cbc4c530fb86d619c810f4a565bdc889b818a607c6ceaa52daab06a。

以下两条命令独立复算完整封存链、全分母、事件定位和物理用量，不发起模型请求。

```sh
python3 -B execute.py verify
python3 -B audit_run.py
```
