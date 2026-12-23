# xarray #4094 的可见测试正例

**两种准则都从原生记录中认出了两件事：最终工作树上的具名测试通过，原问题给出的一维数据也能正确往返。** 对两个独立开发评分岗位，这两项均判为通过。两组分别引了相同的测试回执、具体数据的输出和最终补丁。这是一个先找到成功证据、再作比较的开发正例。一个 Query 无法支持任一生成方法更好，也不能估计选样效果。[逐项判定及理由](study/predictions.json) · [结果与用量](analysis.json)

## 三种证据

1. **工作树上的具名测试**。Q1 的 E081 直接运行 `xarray/tests/test_dataset.py::TestDataset::test_to_stacked_array_to_unstacked_dataset`。E082 列出该节点、`PASSED` 和单测汇总 `1 passed`。
2. **用户报告的具体情形**。E087 创建两个各含三项的变量，堆叠、还原后比较两个 Dataset。E088 给出 `Are they identical? True`。这一小例与官方新增回归的四条赋值语句语法树一致。官方调用 `assert_identical(unstacked, data)`。原生脚本调用 `data.identical(unstacked)`，参数方向相反，但两份打印对象都是 Dataset。在固定源码中，官方辅助函数对 Dataset 也检查 `.identical()`，其语义包含变量、坐标和属性。这是同一具体情形的独立检查。[数据与事件绑定](xarray_binding.json) · [固定版断言源码](https://github.com/pydata/xarray/blob/a64cf2d5476e7bbda099b34c40b7be1880dbd39a/xarray/testing.py#L65-L92)
3. **最终提交与外部评测**。E085 输出测试后的工作树补丁，E093 输出准备提交的补丁，E096 是实际提交。三者逐字节等于外部评测使用的 738 字节补丁，SHA-256 以 `06b72b94b1c2` 开头。独立报告记录补丁应用成功、该节点通过、题目解决。外部运行前往同名测试函数追加了一维回归断言。原生运行能证明原节点通过，另有手工检查证明一维行为，无法据此声称代理运行了外部扩充的 pytest 函数。[独立报告](https://swe-bench-submissions.s3.amazonaws.com/bash-only/20260217_mini-v2.0.0_claude-4-5-opus-high/logs/pydata__xarray-4094/report.json)

## 找到这个案例的范围

此前 SWE-bench Lite 三道数学题登记 12 个运行位置，首轮获得 8 份完整轨迹，已知检测器未找到具名目标测试的本地运行回执。另两份补全的 SymPy #11897 轨迹也没有定位到该目标名。[既有核查](../../scale_v18_dev/code_source/audit.json) · [两份补全记录](../../scale_v19_dev/code_source/claim_scan.json)

本轮静态检查此前已经使用过的 30 道一般数学、数据与绘图题，共 60 条 Query。44 条有可识别的标准测试运行命令，6 条出现具名回归的通过候选记录，其中 5 条的外部整题评测通过，涉及 4 个题。这个筛查按命令、测试名和输出行发现候选，无法完整覆盖自定义测试脚本。逐项核实的 xarray 正例仅计一条。另留两条校准记录：

- Matplotlib #22871 Q2 在 E132/E133 看见 `test_tz_utc PASSED`。该保护测试也在同一补丁的外部通过清单，外部测试修改只涉及另一函数。它说明保护测试的证据可以落到具体节点。[未修改测试对照](protection_control.json)
- SymPy #13974 Q1 在 E122/E123 看见 `test_tensor_product_simp PASSED`。同一最终补丁的外部报告将同名节点列为失败，外部版本追加了张量积幂次断言。相同的节点名可以对应不同的测试内容。[同名异版反例](changed_test_control.json)

## 两组比较用了什么

原任务有四条 Support 和两条 Query。本次按原序选用 S1、S2，共用 Q1。三个来源版本和三个补丁散列都不同，两个 Claude 版本共享模型家族。Q2 参与资料筛查，没有进入评分。生成器和评分器只见相应角色的完整静态动作、回执、补丁及公开问题原文。官方测试改动与外部报告仅用于独立核验。两个组的生成输入仅提示不同，评分输入仅已封存的准则不同。评分模型均为 gpt-6.2-astra medium，每组一次生成、一次评分，每条端点规则最多 120 个英文词，实际四次调用全部首次成功。[两组协议](study/protocol.json) · [角色来源](study/roles.json)

通用组输入 82,319 tokens、输出 535。证据边界组输入 82,377、输出 564，两组各含 34,816 缓存输入 tokens。公开资料复核读取 1,491,479 字节，包括本次两条 Support、一条 Query、一个对照 Query 及两份固定版本源码。四份原生轨迹已逐事件重新投影比对，全程只解析文本。[逐次用量](study/usage.json) · [原生来源及散列](source_receipts.json)

## 离线复核

在本机实验目录执行 `python3 -B finish.py verify`，会重新扫描原固定角色，核验四笔调用、补丁、材料和官方回执。脚本只解析既有缓存。对不含来源缓存的副本，可用 `python3 -B witness_sources.py --acquire` 在预定上限内取得已锁定的六件公开源。旧研究缓存和本机 DuckDB 路径列在验证程序中。没有执行历史命令、测试或补丁。[结果锁](delivery.lock.json)
