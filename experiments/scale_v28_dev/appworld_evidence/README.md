# AppWorld 订单到达日期的独立取证能力

本次只审计已曝光的开发题 `81be677_3`。一份已发布的运行使用强制输出工具返回值的包装器，另有可定位的初始数据库和任务增量。当前新增可独立判分的实际订单日期为 **0**，新增正式题 **0**。没有读取 Query、参考答案或实际订单数据。

## 发布物核对

- 旧的三条 FullCodeRefl Support 一共发起 53 次订单读取。DeepSeekCoder 为 10 次，GPT‑4 Turbo 为 10 次，Llama 3 为 33 次。三条中有可见订单行或日期回执的为 **0/3**。普通请求日志记录方法、URL 和参数。环境日志保存整段代码的输出，成功提示和异常无法据此还原订单。[官方记录器](https://github.com/StonyBrookNLP/appworld/blob/0a749f16da0c516811fe58e59ec9e2217560f54d/src/appworld/environment.py#L577)
- 单独发布的 IPFunCall GPT‑4 Turbo 同题运行，代码及数据版本都是 0.1.0。请求日志 453 字节，环境日志 3,321 字节。已核验发布归档 SHA 及两项日志目录记录。该配置对所有通过分派的函数调用显式执行 `print(apis.…)`。由此可检验回执，返回内容也可能仅为错误。此次未打开两项日志，能否读到完整订单仍待定。该运行与旧 GPT‑4 Turbo Support 同属一个模型，额外模型数为零。[官方调用包装器](https://github.com/StonyBrookNLP/appworld/blob/0a749f16da0c516811fe58e59ec9e2217560f54d/experiments/code/plain/agents/function_calling_agent.py#L272) · [官方归档](https://github.com/StonyBrookNLP/appworld-leaderboard/blob/e903f4aa1c0d34856219a042cb7990b556410373/experiments/outputs/ipfuncall_gpt4turbo_test_challenge/leaderboard.bundle)
- 已核验官方 v0.1.0 数据包的完整 SHA 和目录。共享 Amazon 库 25,178,112 字节，指定题 Amazon 增量 9,355 字节。题目 specs、supervisor/admin 的共享库和任务增量也可定位。官方加载器把对应增量应用到共享基库，独立加载真实答案另有开关。本次数据库解包数为零。元数据足以绑定规范初态，但个别历史运行的实际状态尚无逐行核实。[官方数据发布](https://s3.us-west-2.amazonaws.com/appworld.dev/data-0.1.0.bundle) · [模型状态载入](https://github.com/StonyBrookNLP/appworld/blob/0a749f16da0c516811fe58e59ec9e2217560f54d/src/appworld/apps/model_lib.py#L2279) · [任务与时钟载入](https://github.com/StonyBrookNLP/appworld/blob/0a749f16da0c516811fe58e59ec9e2217560f54d/src/appworld/task.py#L103)

## 何时可以裁决

公开 Amazon 源码里，认证的 `show_orders` 和 `show_order` 都返回带有订单编号、创建时间、商品列表的订单对象。每件商品有预计到货时间 `expected_delivery_at`，另有可空的实际到货时间 `delivered_at`。题目问“应于何日到齐”。若证据能确定任务时钟、同一用户、前一天仅有一单和该订单的全部商品，则取各商品**预计**到货时间的最大值，按任务本地时间转为 DD/MM。[官方 Amazon 源码分发](https://github.com/StonyBrookNLP/appworld/blob/0a749f16da0c516811fe58e59ec9e2217560f54d/src/appworld/.source/apps.bundle)

`delivery_date.py` 实现保守的全分页路径。输入是经复核的、限字段的原生查询回执投影，结构见 `check_derive.py`。准备投影时须逐项核实当前用户、时钟、显式或默认筛选和排序、同一稳定状态、页号及每页结果完整性。脚本只验证投影的约束，无法证明随意填写的定位符所指材料属实。缺页、用户范围不同、同日匹配多单、商品缺失预计时间或时区约定不一致，均返回 unknown。用单条自然语言回答或接口字段示例无法导出实际日期。

下一项可预登记的低成本检查是只读上述 IPFunCall 同题 Support，验收原生回执是否具备这些要素。仍不充分时可单独授权对版本固定的初态做只读、最小字段投影。两项均未纳入本轮数据或正式样本。

## 复算

在此目录运行 `python3 -B verify.py` 可离线重验全部交付哈希、前序封存、来源绑定和十二项合成投影测试。需要从公开发布物重新提取字段与目录时，依次运行 `python3 -B surface.py`、`python3 -B fixture_manifest.py`、`python3 -B alternative_manifest.py`。三者校验固定字节并与已有 JSON 逐字比较。后两个只查看限定目录元数据，替代归档另读取两个版本文本。它们都不执行历史工具操作。
