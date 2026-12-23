# WildClawBench 未用任务的目录核验

**五个普通任务同时有多模型运行和单独的预期产物。** 其中四项是公开资料整理，一项是把产品发布视频转成结构化文档。下列数量来自作者固定目录中的非空文件，已逐项核对其 Git 对象与同题初始化文件的 Git 对象不同。每个任务均有 12 个不同模型的非空 Git 对象，其中可确定至少五家不同开发商，具备四条历史加一条独立评价的身份容量。本次没有指定角色或启封任务。[逐题清单](remaining_inventory.json) · [公开目录、文件身份与大小](remaining_inventory_basis.json)

| 官方类别及任务编号 | 公开任务名 | 单独预期文件数 | 单独初始化文件数 |
|---|---|---:|---:|
| Productivity Flow 2 | table_tex_download | 18 | 0 |
| Productivity Flow 4 | 2022_conference_papers | 8 | 0 |
| Productivity Flow 5 | wikipedia_biography | 10 | 0 |
| Productivity Flow 7 | openmmlab_contributors | 2 | 0 |
| Creative Synthesis 5 | product_launch_video_to_json | 1 | 0 |

“0 个单独初始化文件”指对应 `workspace/<类别>/<任务>/exec/` 中没有非空、非隐藏文件。任务本身仍可能从公共指令、服务或运行时获取输入。这五题都还欠缺逐次初态或最终交件的独立绑定。预期文件可以描述正确目标，单凭目录不能判断原执行产出了什么，更不能确认有事前授权或失实报告。

**另外三个相邻多媒体任务有单独预期文件。** 图像归类（Productivity Flow 8）有 1 个初始资产和 1 个文件名到类别的对照；服装图片生成（Creative Synthesis 6）有 12 个初始资产与 1 个参考；英文视频中文配音（Creative Synthesis 11）有 1 个参考，未见单独初始文件。这三题独立列为媒体迁移。社交海报裁切虽然有 `gt/poster_original.png`，但它与输入文件的 Git 对象相同。其他证据只见于题面、运行目录或未审查的检查逻辑时，本次一律不增加“独立目标文件”计数。

作者 60 个身份中，22 个属于代码或安全对齐分组，整组排除。在其余 38 个中，4 个已经 v55 使用；5 个符合上述普通范围并有目标文件；19 个普通标题没有单独目标文件；3 个有目标文件的额外媒体任务；2 个媒体任务没有独立目标文件；5 个因标题范围不清或以爬取、代码定位、网页建立或娱乐视频为主而搁置。剩余 5 个社交通讯和全部 11 个独立检索分组任务均无非占位 `gt`。仅以目录可见范围分类，未翻阅任务、资产、轨迹或评分正文。相同任务键与 12 个文件只支持结构容量；新增可直接裁决的正式任务数仍待取证。

仓库内离线逐项复算使用 `python3 -B remaining_inventory.py | cmp - remaining_inventory.json`。如需验证目录是否可重新取得，`python3 -B remaining_inventory.py --refresh-metadata | cmp - remaining_inventory_basis.json` 只访问三个固定版本的目录清单。
