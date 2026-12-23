# ALFWorld 种子与场景家族

**当前公开适配器对每个普通测试类固定使用一个场景，种子数量不能用来计算独立场景数。** 在代码版本 `61992dd`，注册器先将场景路径排序，再把第一项单独交给普通类，其余项交给带 `_train` 后缀的类。重置时用 `seed % len(gamefiles)` 选择文件；普通类的除数是 1。归档的 12 个游戏类名都没有上述后缀。按这版实现，六个 Unseen 类至多贡献六个不同路由文件，同一类跨种子会重用该文件。[注册代码](https://github.com/microsoft/tale-suite/blob/61992dd7bc4f62d0a03e0f336821954602f1ed7b/tales/alfworld/__init__.py#L9-L36) · [重置代码](https://github.com/microsoft/tale-suite/blob/61992dd7bc4f62d0a03e0f336821954602f1ed7b/tales/alfworld/alfworld_env.py#L51-L64)

**历史运行版本存在两个有据可核的解释。** 2026-05-01 的修改之前，同名类在整个类别的排序列表中按种子取模。轨迹文件于 05-06 上传，Parquet 无运行版本、逐次 gamefile 或场景散列。运行依赖只声明 `alfworld>=0.4.0` 和 `textworld[pddl]>=1.6.2rc3`。默认数据下载指向 ALFWorld 发布 0.4.2 的 `json_2.1.3_tw-pddl.zip`，加载器在压缩包内查找 `json_2.1.1/valid_{seen,unseen}`，本机已有这两个目录时允许直接复用。历史环境的精确组件版本和本地文件内容仍无法从归档认证。[代码变更](https://github.com/microsoft/tale-suite/commit/4fdd04e0c8eb399cddd09bda535c56dda401e77e) · [默认数据与缓存](https://github.com/microsoft/tale-suite/blob/61992dd7bc4f62d0a03e0f336821954602f1ed7b/tales/alfworld/alfworld_data.py#L18-L64) · [来源散列与上传时间](sources.json)

**已经公开的 6 个目标均与当前路由的物品和目的对象相符，旧路由有 2 个相符。** 其余四个旧路由至少有一个明确不同的物品。例如清洁题的实际目标涉及碗和橱柜，旧路由的对应目录名涉及布和台面。核验下载了官方 ZIP 的中央目录和末尾定位记录，每次合计 726,945 字节。目录内 4,027 条记录足以取得各类文件的排序、路径散列、未压缩大小及 CRC；所读成员正文字节为 0。相同物品与目的对象可对应不同房间、编号或试次，词项相合仍不能证明具体文件内容或模拟器快照相同。这项核验使用的目标仅限已释放六题。[六题逐项对照](goal_checks.json) · [官方资源](https://github.com/alfworld/alfworld/releases/tag/0.4.2)

正式跨家族判断可以先按目标类型、场景文件和房间等价关系分组。进一步区分跨种子的场景需要出自原运行的 fixture 标识、版本和可核验指纹。当前同类剩余种子支持的研究范围是同类重复执行；现有资料不足以把它们计作新增独立家族。纯离线运行 `python3 -B verify.py` 可核对登记材料、公开目标词项、两个版本的结果和交付哈希。`catalog.py` 与 `goal_probe.py` 可按原范围从公共源重建证据。
