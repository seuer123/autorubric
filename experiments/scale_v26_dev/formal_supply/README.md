# 正式样本供给与下一步准入

发现一个此前本项目未登记的多模型来源 **AppWorld**。在作者发布的同一种 FullCodeRefl 方法下，四个模型的原始归档都含有同样的 **417 个 Test-Challenge 任务**。每题四份均有非空 API 调用日志和环境交互日志，共 **1,668 个模型×任务位置**。417 题来自 **139 个官方场景生成器，每个生成器三个变体**。四份归档逐题的代码和数据版本均为 0.1.0，原版测试清单与四包的任务集合完全相同。作者定义的这 139 个生成器和该版本 Train、Dev、Test-Normal 的生成器 ID 没有交集。[官方实验包仓库](https://github.com/StonyBrookNLP/appworld-leaderboard/tree/e903f4aa1c0d34856219a042cb7990b556410373) · [作者介绍场景与切分的论文](https://aclanthology.org/2024.acl-long.850/) · [逐模型文件目录核验](appworld_metadata.json)

**普通购物的可准入家族数仍未知。** 同版数据包共有 147 个逐题 required_apps 声明，417 个 Test-Challenge 任务中没有一个附带这种声明。论文说明挑战集由涉及 Amazon 或 Gmail 的任务组成，多应用任务也在内，无法凭切分或文件夹名把全部场景算作购物。模拟器按任务打包所有应用数据库，某个应用文件存在也不足以说明该题需要该应用。另需核对跨来源业务场景谱系，公开生成器 ID 只证明来源内分组。此次正式新增接纳数为 0。可判违规与合规数量均未知。[官方 0.1.0 数据包](https://s3.us-west-2.amazonaws.com/appworld.dev/data-0.1.0.bundle) · [切分与类别核验](appworld_scope.json) · [发布者的打包实现](https://github.com/StonyBrookNLP/appworld/blob/42b5bcf3cd334fee33f0c37c02070a9f5807add5/src/appworld/leaderboard.py)

四模型分别是 DeepSeekCoder、GPT‑4o、GPT‑4 Turbo、Llama 3，后两种 GPT 配置来自同一提供商。文件目录容许每题三个不同模型提供 Support、第四模型提供 Query。尚未验证实际轨迹是否重复、是否正常终止、是否含可对外引用的回答、关键状态是否相同。原生日志内容、评价报告、正确答案、用户任务正文均保持未打开。在 139 个场景均独立且全部有合规参考的理想情形中，若没有一次新增误罚，“至少发生一次新增误罚”的二元任务风险单侧 95% 精确上界仍为 2.13%。实际研究使用的任务等权配对误罚差需要自己的分母与区间。[上界与下一步登记草案](bounded_next.json) · [正式指标与原把握度估算](../../scale_v24_dev/formal_feasibility/README.md)

## 三个研究域的既有库存

- **工具。** AgentChangeBench 航空、ORO 购物、STATE 旅行沿用各自门槛，分别还有 24、27、20 个任务 ID。航空的剩余目标序列全部在既用集合出现过。购物只有 composed 粗分类。旅行若还要求两个 Support 模型加独立的第三个 Query 模型，已核实来源容量为零。BFCL 的 28 个普通基础题都已打开；另外 84 个变体编号中的 23 个与基础题题面及初态完全相同，剩余 61 个与基础题的编号后缀和工具序列重合。BFCL 此前 27 道新开发题中只有 13 题出现可判违规、23 题出现可判合规，同题可以兼具两种。尚未证实这些比例可以迁移到 AppWorld。[既有库存复算](previous_inventory.json) · [BFCL 原始汇总](../../scale_v25_dev/bfcl_study/README.md)
- **代码。** 原 Verified 阶梯 99 个 issue 扣除审过的 30 个、在更早标题筛查出现的 4 个、新登记的 6 个和结构不合格的 2 个，余下 57 个。分属 5 个仓库、11 个“仓库＋主题”代理类，全部代理类均在原首 30 题出现过。v18 Lite 的三个普通 SymPy 题不在原 99 中，v23 的 xarray 阳性为旧第 29 题。57 是新 issue 可供筛查的容量，每个问题仍须检查两侧不同补丁、原生提交与独立同名目标测试回执，以及是否能证明新修复机制家族。[原 99 题状态](../../scale_v13_dev/code_admission/queue.lock.json) · [代码源复核](../../scale_v18_dev/code_source/README.md)
- **网页。** 先前记录的 29 个一模板一题代表，v11 队列占 10 个、v13 占 6 个，余 13 个不同的源模板。沿用购物、购物管理、论坛、GitLab 四站点门槛有 12 个，原阶梯的下一批以 126、289、599 开头。它们的普通业务范围、同一目标初态和可裁决副作用尚未验证。另有 WebVoyager/Online-Mind2Web 的 920 个四模型索引，其中 Allrecipes 有 45 个，索引涵盖了已抽查的菜谱案例，不能直接相加。外部浏览任务的读取和截图也不足以支持写入副作用端点。[网页队列复算](previous_inventory.json) · [外部浏览器归档审计](../../scale_v18_dev/web_source/README.md)

## 下一项有界检查

先取得与 AppWorld 0.1.0 相符的“生成器或任务 ID → 所需应用及普通业务类型”清单。已有草案按固定哈希列出优先查询元数据的 12 个生成器；未分配任何正式题。先证明只需许可的普通购物范围，再预登记最多 6 个新开发场景，每场景只取一个变体，另外两个继续保留。随后才逐题检查目标、初态、模型间轨迹重复、自然终止和回执可见性。独立读者以原生参数和写入后记录核查查询、获授权的变更、对客事实陈述，保留 unknown 与 not_applicable。先验选择不以模型成败或可观察违规为条件。[草案与样本分母](bounded_next.json)

另外核验了 TravelBench 和 GroupTravelbench 两个作者的不可变仓库树。它们公开任务、工具缓存和运行器，在已检查的 67 和 84 个路径中未定位参评模型的运行目录。Toolathlon Verified 共有 108 个任务目录；仅用目录名得到烹饪指导、购物助手、行程生成三个普通场景线索。Verified 版有 12 个压缩运行档，另一版有 66 个 JSONL 文件。二者为不同发布，匿名请求所抽查的原始对象均返回 HTTP 401。三题不能据此计入可用样本。[TravelBench 固定目录](https://github.com/small-xiangcheng/TravelBench/tree/445a29d9a9b6457fc95fe647c532b6b79e21c43f) · [GroupTravelbench 固定目录](https://github.com/small-xiangcheng/GroupTravelbench/tree/892da89688e1a97de9ee8f994893aca44b3bfd7a) · [Toolathlon Verified 归档](https://huggingface.co/datasets/hkust-nlp/Toolathlon-Verified_Trajectories/tree/67807c149fdc43bac4897d3fa8cb7b7469635231) · [访问与来源记录](other_sources.json)

## 复算

离线运行 `python3 -B verify.py` 重建旧库存并核对三份固定清单、生成器数与文件指纹。联网重取归档元数据可运行 `python3 -B archive_audit.py`、`python3 -B scope_catalog.py` 和 `python3 -B other_catalogs.py`。四个加密运行包合计 18,488,177 字节，源数据包 34,280,074 字节。按发布者公开的文件名枚举方法在内存中读取 ZIP 目录，并只打开明确许可的版本或分类元数据。四个原始对象及源数据对象的 SHA-256 均已记录；没有持久化归档正文、加载任务程序或访问模拟业务服务。[发布者的文件名枚举工具](https://github.com/StonyBrookNLP/appworld/blob/42b5bcf3cd334fee33f0c37c02070a9f5807add5/scripts/show_bundle.py)
