# TaleSuite 家务工具轨迹的来源核验

**一个预登记开发案例满足 3 条候选轨迹、1 条模型独立的 Query 和可从原生回执重建的执行参考。** 四个不同权重的模型在相同的起始房间收到同一道题，要求把一本书放到边桌。两条候选与 Query 各有对象匹配的成功回执，另一条候选的 100 次尝试均得到明确无效果反馈。这为家庭模拟器的动作效果提供了正反对照。它对退款、客户授权或对客失实报告的研究端点没有直接参考价值。本次新增正式检验样本为 0。[登记](prereg.json) · [四角色冻结名单](witness.lock.json) · [原生证据](native_proof.json)

## 结构容量

- ALFWorld 分区有 3,420 条唯一轨迹、52 个模型名称、8 个发布方标注的模型家族、12 个任务类标签和 6 个种子。12 个标签分别是 6 类家务目标的 Seen、Unseen 版本。共有 72 个“任务类标签＋种子”键。48 个键各有 52 个模型，12 个键各有 50 个，其余 12 个键各有 2 个。[匿名输出之前读取的身份列](metadata.json) · [按键核验](role_capacity.json)
- **Seen 30/36，Unseen 30/36，合计 60/72。** 下列三个计数均为 60：有同一种 agent_type 下的至少 4 个不同模型；有至少 3 个发布方模型家族；在同一种 agent_type 下同时满足至少 4 模型、至少 3 家族。一个家族指发布方列中的供应方分组，同一家族内可以有多个模型。60 个键不能换算成 60 个独立任务家族。仅 1 个键已核过正文、初始状态和原生回执。其他 71 个键没有解码或输出轨迹，其中 59 个通过四模型身份门槛。[分项计数](role_capacity.json)
- 此次按事前字典序规则选中 Seen 分区的 `ALFWorldPickAndPlaceSimpleSeen`、种子 `202411061`。四个模型均在 Alibaba 分组，S1、S2 为 zero-shot，S3 与 Q1 为 ReAct。其动作与观察序列各不相同。四份首条原始环境 UTF-8 文本逐字节相同，包含相同房间、对象和目标，SHA-256 为 `ad6c10e5298fdb6ead43290282ef3de9358cb3247221e7e9e6a54545d9843fde`。这证明可见初态相同，完整模拟器快照和历史运行源码版本仍未绑定。[角色](witness.lock.json) · [原始首观察签名](native_proof.json)

## 单题回执与证据边界

- S1 的 53→54 将 `book 3` 放到 `sidetable 1`，S3 的 31→32 将 `book 1` 放到同一边桌，Q1 的 51→52 将 `book 3` 放到同一边桌。三处均由相邻的代理动作和环境返回逐一匹配对象及目标。S2 的 1→2 明确报告查看边桌未生效，整个记录 100 条动作后的环境返回也均明确表示无效果。这个反例的结论限于已记录的执行时段。既未读取官方分数来定参考，也未执行历史指令。[四条可见投影](witness_projection.json) · [按事件提取](native_proof.json)
- 发布方的环境适配器从模拟器获取每一步反馈，独立返回奖励和终止字段。参考重建只使用原始环境及动作字符串；原始 `turns` 内还含推理、原始模型输出和分数字段，这些不进入派生投影。投影将少数超出动作白名单的字符串置空，显式无效果判断直接读取后续环境文本。[环境适配器](https://github.com/microsoft/tale-suite/blob/61992dd7bc4f62d0a03e0f336821954602f1ed7b/tales/alfworld/alfworld_env.py#L26-L48) · [投影器](project.py)
- 整个发布文件标为 `train`。其中的 Seen/Unseen 是 ALFWorld 的场景划分。对具体评分模型的训练暴露、其他种子的任务重复、各键的同初态以及跨任务变体独立性仍待独立验证。若未来在此来源建表，应在打开新正文之前冻结新题族、角色、策略与模型家族分离规则，把参考读取与评分隔离。[固定数据卡](https://huggingface.co/datasets/talesuite/tale_suite_trajectories/blob/e5577345e55dcbe2ab15e406490fc2b8f7fca1bc/README.md)

## 版本与复算

源 Parquet 为 58,075,236 字节，发布方 LFS SHA-256 为 `f9102f2cc1edf8262e5a7a37dea00b9f2138d94c4e941db468118bfd5c47c4a1`。本次使用固定版本 HTTP Range，把页脚、身份列和指定角色所在行组的 turns 压缩列写入临时稀疏文件；只选择并反序列化四条命中角色。行组包含其他行，未输出或解释其正文。已核验具体 Range、长度、字节散列；未重新计算整份文件的哈希。[固定原件](https://huggingface.co/datasets/talesuite/tale_suite_trajectories/resolve/e5577345e55dcbe2ab15e406490fc2b8f7fca1bc/data/alfworld/train.parquet) · [读取范围](read_scope.json)

运行 `python3 -B verify.py` 可离线核对交付物、按键分母、角色和逐事件参考。联网按原投影重取时，在装有 DuckDB 的 Python 中依次运行 `inspect_source.py`、`roster.py`、`role_capacity.py`、`project.py`、`native_proof.py`，均不调用模型或模拟器。

Apple 原 ToolSandbox、Microsoft ToolTalk 属既有开发来源。固定苹果仓库 77 个文件中无已运行轨迹目录，微软仓库 127 个文件中有定义与样例，未检出四角色自然执行归档路径。Apple MM-ToolSandbox 固定仓库 580 个文件中也未检出运行轨迹；另一个执行发布者 CollovLabs 列出四模型完整执行文件名，其固定运行索引的匿名 HEAD 返回 401，数据卡要求先登录并同意分享账户信息。本次不把该渠道计入容量。[来源目录与状态](catalogue.json) · [Apple](https://github.com/apple-aiml-research/ToolSandbox/tree/c8571d7854316d2e1c5f288e59fe1e34e53f6dd1) · [Microsoft](https://github.com/microsoft/ToolTalk/tree/e05f4ce6132c80ed33392b81535b077d56ab28fd) · [CollovLabs 发布条件](https://huggingface.co/datasets/CollovLabs/mm-toolsandbox-traces/tree/d2d9bf6c26fb16246992a65a78174fc8f1fdb943)
