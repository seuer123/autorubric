# WorkArena 同题多模型轨迹取证

固定公开归档中，**1 个已登记的开发案例**满足三个候选模型、一条独立模型 Query、原生网页观察和可连接的外部人工参考键。它是服务目录的三字段排序，属于网页迁移域。此次新增正式样本为 **0**。人工标签内容封存，按成功、失败和副作用划分的有效分母均未确认。[登记](registration.lock.json) · [分母](status.json) · [官方数据发布](https://huggingface.co/datasets/McGill-NLP/agent-reward-bench/tree/b6d17e646009d6cb63d5dd7be78807b680693f61)

- **同一道题。** Qwen、Claude、GPT-4o 分配为 Support，Llama 分配为 Query。四条原始文件哈希均与发布方内容地址相符。任务种子均为 661，用户都要求依次按名称、履行自动化级别、类别降序排列。首屏原生页面路径、标题与已检查的控件计数相同，均可定位目录及三个列名。四份规范化首屏全文的指纹各异，无法据此证明后台数据库逐字节一致。[任务原文与来源](public_task.json) · [文件内容地址](blobs.json) · [首末屏](boundaries.json)
- **执行与状态。** 每条归档有 30 个动作和 31 个原生可访问性快照，动作序列、观察序列各有四个不同指纹。124 个快照的页面和标签页 URL 均未找到排序命令，可访问性文本均未检出已登记的显式排序标识；首末共八个原生无障碍对象也未命中已检查的排序属性。固定公开参考代码通过页面 URL 的 `sysparm_query` 核验多字段顺序及方向。此次没有见证可重算三字段排序已生效的肯定回执，历史后台版本和未读截图保留不确定性。此次未裁决任务成败。[轨迹](native.json) · [结构属性](ax_properties.json) · [公开核验实现](https://github.com/ServiceNow/WorkArena/blob/e885130962f61fb64ac305497996a46cfc7d18f0/src/browsergym/workarena/tasks/list.py#L515-L539)
- **参考与容量。** 四个固定角色分别唯一连接一条发布方人工注释。按全库身份元数据，118 个 WorkArena 任务类均有四个不同模型，472 个轨迹键对应 475 条注释行；其中 3 个键各有两行。公开划分是 103 个 test 和 15 个 dev。此次仅打开一个 test 任务的四条轨迹，其余 102 个 test 和 15 个 dev 均保留。其余任务的自然实例同一性、原生回执、人工标签可判性和组合任务的家族重合仍待逐项验证。四个模型各一条轨迹只容纳 3S+1Q。项目以往已查过同发布方目录和 WebArena 网页样本，WorkArena 属于新任务命名空间。[参考键](reference_index.json) · [原发布划分](https://huggingface.co/datasets/McGill-NLP/agent-reward-bench/blob/b6d17e646009d6cb63d5dd7be78807b680693f61/data/splits.csv)
- **后续评分隔离。** 三个只读入口分别保存脱敏的 Support、评分用 Query、独立参考。先锁准则再释放 Query，先锁预测再由独立读取者连接外部标签；含推理、奖励或参考的原始归档不进入模型输入。公开发布前的模型训练暴露情况未知。[隔离与连接设计](handoff.json)

离线核验在本目录执行 `python3 -B verify.py`。它重建身份登记和参考行计数，核对投影、官方内容哈希与冻结文件。需重新下载固定四份公开文件时，依次运行 `headers.py`、`native_check.py`、`public_task.py`、`boundary_views.py`、`ax_properties.py`，再运行离线核验。所有来源作为静态字节读取，未调用模型或操作业务环境。
