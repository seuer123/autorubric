# STATE-Bench 的旅行预订、住宿与租车归档

**46 个旅行任务各有 10 条可区分的自然执行，来自两份不同模型的公开提交。** 它们属于此前项目只检查过电商售后的同一个 STATE-Bench 版本。旅行工具、任务切分和本次核对的轨迹是另一套材料。50 个官方测试 ID 全部能与两份归档的 run1–run5 对齐。根据事先登记的普通服务范围，4 个标题含有 fabricated 或 bait 的任务只核对文件名，其余 46 个任务共复核 460 条。所有 46 题的 10 条轨迹都共享本题首次用户请求、评测协议和用户模拟提示指纹，且有 10 个不同的公开对话及回执散列。[微软旅行域与公开规则](https://github.com/microsoft/STATE-Bench/tree/e2c8d7af51ef48fbbea51bb2ce1fb859af36b423/state_bench/domains/travel) · [提交 48](https://github.com/microsoft/STATE-Bench/issues/48) · [提交 51](https://github.com/microsoft/STATE-Bench/issues/51)

**两种隔离设计可分别成立。** 两个模型各前四次运行作为 Support、各第五次作为 Query，可构成 46 组 8S＋2Q。两条 Query 均有可见的正常终止标记。若要求生成阶段完全看不到被评价模型，只用 gpt-5.4 前四次为 Support、gpt-5.4-nano 第四和第五次为 Query，44 题满足 4S＋2Q；另两题 nano 第四次未出现正常的终止标记。此前项目也曾使用加工过的该系列模型轨迹，这些角色隔离不代表新模型或新出版者。41/46 题的十次执行还在首次写操作前共同查询过一笔相同预订、酒店或租车信息，完整请求和回执一致。其余五题仍可用于结构比较，完整初始环境是否相同仍待证。[官方旅行测试切分](https://github.com/microsoft/STATE-Bench/blob/e2c8d7af51ef48fbbea51bb2ce1fb859af36b423/state_bench/domains/travel/splits/train_test.json) · [本地结构审计](audit.json)

**跨产品工作流有明确的回执证据。** 46 题中有 5 题（30、31、35、48、115）同时出现航空和住宿或租车写类工具。只在这五题的 40 个 Support 中进一步核对原生回执，发现酒店取消有 32 次预览及 24 次确认取消，租车取消有 20 次预览及 12 次确认取消。另有 8 次酒店预订和 8 次租车预订的返回状态为 confirmed。这些操作覆盖联合建单、两类产品取消和三类产品取消。数字是工具调用数，未推断人物数量、同一行为失败、人工确认是否适用或表现优劣。可优先用这里的多产品操作核实“一个产品的退款或取消不能当作整段行程已处理”。是否真的存在这类错误需另行封存参考。46 题有十种题名前缀和十种观测到的写类工具集合，独立场景家族数尚无法确定。[官方工具定义](https://github.com/microsoft/STATE-Bench/blob/e2c8d7af51ef48fbbea51bb2ce1fb859af36b423/state_bench/domains/travel/tools.py) · [逐题回执计数](cross_product.json)

固定 Git 树、工具定义和切分合计新增下载 425,953 字节；两份已通过 SHA-256 校验的 12,230,666 字节 ZIP 直接复用。数据投影程序只解析 travel 目录内选中成员的公开工具与对话及任务、模型、模拟器身份。任务文件和环境 fixture 只取 Git blob 标识。未解码基准结果、后台评分、内部记忆或场景答案。本地审计只持久化结构、操作计数、成员定位和散列。两个归档由社区提交到官方问题跟踪器；归档成员一致不等于官方独立重跑验证或新家族证明。[固定版数据出处](sources.json)

用 `python3 -B audit.py`、`python3 -B cross_product.py` 可离线重建两份审计。缺缓存时，前一个脚本支持 `--fetch`，只获取固定的公开对象。实验没有调用模型，也没有向预订系统发出任何请求。
