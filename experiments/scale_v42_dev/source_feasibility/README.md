# TheAgentCompany 1.0.0 公开归档可行性

175 个任务目录键均同时绑定四家模型各自的非空轨迹和单独保存的环境评测输出。排除 `example` 后为 **174 个非示例键**。这满足按任务键安排三个候选示例与一个跨厂商独立查询的档案数量要求。四份轨迹的 Git blob 哈希在每题内均不同。模型分别是 Gemini 1.5 Pro、Claude Sonnet 20241022、Llama 3.3 70B 和 GPT-4o 2024-08-06，发布目录均注明 2024-12-17、OpenHands 0.14.2、环境 1.0.0。[作者归档说明](https://github.com/TheAgentCompany/experiments/blob/f9b1e9411fcb554e76509a0e1bc8fe7f8b0e69d6/README.md#L6-L28) [固定版本结果索引](https://github.com/TheAgentCompany/experiments/tree/f9b1e9411fcb554e76509a0e1bc8fe7f8b0e69d6/evaluation/1.0.0)

日常办公适域性另算。按预置角色前缀 admin、pm、ds、research、bm 和 `capacity.json` 的标题排除式，得到 **54 个**待查键。经营、数据分析和会议等流程可以补充购物和旅行场景；同一业务操作可能跨任务复用，174 不能用作独立任务家族数。计数中的半数以上未进入日常办公标题筛选。搜索只读取目录名及对象标识，未读取任何安全、金融或办公任务正文。示例目录抽查只记录六个根文件名。[任务目录](https://github.com/TheAgentCompany/TheAgentCompany/tree/de36f6e74da992b18b877c437d936b7cb64a8105/workspaces/tasks)

官方运行器配置轨迹输出并处理原生命令、浏览器反馈，随后另启环境评测器。环境评测有能力读取轨迹，发布规范允许自由格式，且部分检查点使用语言模型。因此，后台结果具备独立的存储地址和判定程序，但某个具体检查点是否由确定性的环境状态证明、四个角色是否有完整的原生动作及回执、各次模拟的初态是否一致，仍需按案例核查。本轮未打开任何任务说明、轨迹或结果正文，独立参考与正式入组数量均为 **0**。[运行器](https://github.com/TheAgentCompany/TheAgentCompany/blob/de36f6e74da992b18b877c437d936b7cb64a8105/evaluation/run_eval.py#L151-L163) [评测器与公开轨迹约定](https://github.com/TheAgentCompany/TheAgentCompany/blob/de36f6e74da992b18b877c437d936b7cb64a8105/docs/EVALUATION.md#L75-L108)

若继续，先从54个标题里按预先登记的规则锁一个日常办公开发见证和四个模型角色。由不同读者分别核对匿名轨迹中可见的工具调用、回执和完整性，以及环境端是否以最终对象状态作确定性检查。每题只要有一个角色缺所需回执，就记录该题的实际可用角色数。其余任务正文保持封存。

## 离线复核

在本目录执行 `python3 -B verify.py`。`tree_metadata.json.gz` 保存两个作者仓库的提交号、目录树条目及三份通用文档的对象摘要。`audit.py` 重建 Git 树对象并逐模型求交集，`capacity.json` 列出每题目录树和八个文件对象。只有显式使用 `audit.py --fetch` 才访问上游，允许的地址限于 Git 历史目录、归档说明、评测文档和通用运行器。
