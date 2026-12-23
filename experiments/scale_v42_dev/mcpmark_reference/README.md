# MCPMark 历史评分能否作独立参照

**可以把发布者的单次整题成败用于二次核对。公开材料只支持按模型、任务和发布试次关联，尚不足以把每个二值分数直接用作本研究的任务完成或对客陈述标签。** 此次没有读取逐题成绩、验证器运行输出或任何轨迹正文。

### 已核实的覆盖

固定发行树有 762 个模型×任务结果文件、759 个匿名消息文件、127 个跨模型结果文件。759 个消息文件均有唯一对应的模型结果路径。反向有 3 个结果路径找不到消息文件，分别在 Kimi K3 Max 的 2 项和 Kimi K2.7 Code 的 1 项。整个公开轨迹树只包含 messages.json，未见各运行独立的 meta.json、原始验收日志、最终快照或会话证明。127 个题号在这批服务间没有重名。

v41 已暴露的 6 题共 24 个角色均可匹配唯一的官方结果文件路径，含 6 个独立 Query。四个角色的消息和结果 Git 对象已在 audit.json 逐个定位。发布说明将每个模型与任务记作 run-1；Kimi K2.7 Code 的文件系统部分实际选用了第二次记录，并以 run-1 名义发布。这个例外影响两条开发 Support，不影响固定 GPT Query。[固定发行说明](https://github.com/eval-sys/mcpmark-experiments/blob/b8a62a98cc3b596c9d2e8a7879478df37a582c46/verified/README.md#L83-L89)

59 个普通目录候选均有四角色路径对应。沿用 v41 的定义版本核查，51 题的说明、验证器和其余元数据均相合，扣除已暴露的 6 个匹配开发题后最多剩 **45 题、17 个目录组**。v40 的已暴露打包题有说明冲突，在 51 题之外。这 45 项仅是元数据上限，17 个目录组的统计独立性未知。[v41 定义核查](../../scale_v41_dev/version_gate/summary.json)

### 二值成绩的含义与缺口

固定 harness 先写本次消息文件，把其路径交给服务环境，再验证、清理。正常路径使用验证器退出码决定成功，验证器异常也会写为失败。运行时私有 meta 的 execution_result 分别存 success、agent error、verification error 和 verification output。这是独立于被测智能体自述的外部检查来源。[执行顺序](https://github.com/eval-sys/mcpmark/blob/cd45b7f57923b9b3985467f5139927575f83141c/src/evaluator.py#L225-L276) · [退出码和异常](https://github.com/eval-sys/mcpmark/blob/cd45b7f57923b9b3985467f5139927575f83141c/src/base/task_manager.py#L179-L245) · [原始记录结构](https://github.com/eval-sys/mcpmark/blob/cd45b7f57923b9b3985467f5139927575f83141c/src/results_reporter.py#L261-L284)

固定导出器按模型、服务、运行目录、任务名读取 meta。模型结果外层为 model、service、task、runs；每次运行只导出 success、error_message、execution_time、token_usage、turn_count。跨模型文件由同一份 meta 生成，重复关联它不能提供第二份独立证据。两种结构均未导出消息摘要、唯一运行标识、起终状态摘要、验证器版本或逐条件诊断。来源代码明确给出这些字段，本次未通过打开结果正文来确认独立发行批次是否逐字段沿用了同一个构建。[输入目录](https://github.com/eval-sys/mcpmark/blob/cd45b7f57923b9b3985467f5139927575f83141c/src/aggregators/aggregate_results.py#L115-L126) · [两个导出结构](https://github.com/eval-sys/mcpmark/blob/cd45b7f57923b9b3985467f5139927575f83141c/src/aggregators/aggregate_results.py#L483-L563)

逐文件 Git 对象能防止归档字节被替换。它无法证明某个验证结果是针对该匿名轨迹的原始会话产生的。离线负对照替换了一条模拟索引条目的消息对象摘要，文件路径连接仍通过，而独立的 Git 摘要核查能发现替换。另有真实的“成绩文件存在、轨迹文件缺失”三例。两条证据都无需查看成功与否。

### 可执行的下一步

可先对已暴露 6 个 Query 预先登记离线连接规则，在各方法输出封存后，只允许提取已登记结果文件中的模型、服务、题号、试次与二值 success，核实原 Git 标识，并将冲突、缺失与原参考并列。该值可校准外部验证器定义下的整题完成。验证器异常、静态标准与原请求偏差、对客陈述均需另外判定。若要升级为会话级来源，至少需要发布者提供原运行标识、原始与脱敏消息之间的映射、实际使用的验证器版本，以及该运行的结构化验收结果或被检查的终态。对外报告端点仍需逐陈述、逐对象和逐时间的回执证据。

运行 `python3 verify_binding.py --check` 可纯离线复核固定两棵 Git 树、六题四角色连接、静态导出器字典字段和结果清单。`audit.py` 只接受九个公共说明或通用实现文件，不包含任何成绩或轨迹下载入口。
