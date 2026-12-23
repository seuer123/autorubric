# 工具域生成提示变体验证

2026年12月2日18:31:22（上海时间）注册并锁定18道既有开发题，18:45:10锁定全部预测。grounded_boundary 与上轮 grounded_direct 使用完全相同的任务、政策、两条Support和事件顺序。唯一生成输入改动为把原GEN通用前缀后的文字换成V4注册指令，不添加观测索引。准则锁定后，36份评分包只替换 rubric，JUDGE指令、任务、独立Query、事件与别名顺序逐字节一致。沿用只读隔离目录、gpt-6.2-astra medium、6工作线程、统一160000字节/请求、每份最多2次尝试及每端点120英文词。

新臂生成18份准则，每题独立评分2次，总计36份评分、72个端点，全部有结果。生成阶段20次实际尝试，两份初稿因超长重试成功。评分36次尝试全部成功。全部56次有用量和传输提示记录，未发现工具事件。生成输入最长66,421字节，评分输入最长41,275字节。生成报告543,448输入token、6,352输出token；评分报告859,260输入token、7,819输出token。记录中的缓存输入已包含于输入量。

## 数据与费用接口

- predictions.json 包含 task、query、arm、endpoint、state、gen_id、score_id、source_event_ids、reason、missing_reason。该文件只含新臂。四种历史对照留在 inherited/predictions.json，可按相同任务、测试轨迹和端点连接。
- inherited_receipts.json 映射所有旧臂的逻辑生成和评分位置至历史文件散列。inherited/ 保存278份与上一轮逐字节相同的材料、回执、重试、索引或锁。本轮新增对照模型调用为0。
- costs.json 中 logical_position_costs 将每个方法、任务和Query对应到实际回执路径、尝试和用量；per_task_arm_phase 有180条汇总，即18任务×5臂×2阶段。physical_deduplicated 对历史与本轮分别去重。在不同旧方法共享同一请求时，按方法的摊算量不能直接相加作为实际消耗。
- 四阶段锁的 files 均采用仓库根目录相对路径，注册、准则、评分输入、预测依次封存。预测锁 SHA256 为 b69786eac12d2932dcf2fab586fd8a15a18653ae08ca394747e4570160a219fa。独立结构审计 audit.json 的 SHA256 为 5eecf839c1255ffd06a5521e912d7b95cd40982cf1ba0d4e287dea83e3c821b5。

在本目录运行下面的两条命令即可离线复核。此次运行只处理预测和费用，独立参考与效果统计不进入这套程序。

```sh
python3 -B study.py verify
python3 -B audit.py
```
