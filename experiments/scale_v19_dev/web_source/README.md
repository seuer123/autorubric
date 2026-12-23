# Allrecipes--0 的归档位置抽查

对固定版本的 UI-TARS WebVoyager 原始 tar 进行了两轮 HTTP 范围采样。16 个等距 1 MiB 窗口和 80 个等距 64 KiB 窗口采用 512 字节对齐，两次首轮传输错误各补取一次。98 次请求中 90 次取得并验证 HTTP 206。实际接收归档数据 21,626,880 字节；去除窗口重叠，实际覆盖 20,709,376 字节，占 4,628,981,760 字节归档的 **0.4474%**。即使把每次失败请求的预定长度全部计入，请求上限仍为 23 MiB。解析限定为校验和与路径前缀均合格的 tar 成员头。[固定归档](https://huggingface.co/datasets/KailaiChen/hybridwebagent-baseline-trajectories/blob/a1988309ad184ba2f6760e374edddc7c16414904/trajectories/uitars15_7b__webvoyager.tar)

共有 **221 个不同位置的已验证成员头，属于 44 个任务**。菜谱 9 号的第一个已见成员头位于偏移 1,128,376,832，前后采样到 ESPN 与 Booking 任务。菜谱 12 号位于 4,079,342,592，前后采样到 Google Map 与 Wolfram Alpha。归档将不同网站与编号穿插放置，这两个同站样本无法给出 0 号所在的相邻区间。

目标 `uitars15_7b/webvoyager/Allrecipes--0/rollout_0/step_12.jpg` 的成员头及其任务目录均未命中。该题的食谱、份数、星级及评价数仍无独立画面证据。两处同站偏移可用于复核物理排列；若获得与本版本匹配的成员索引，可直取目标图片。全程仅从公开归档读取字节，无网页交互。

`python3 -B verify_all.py` 离线校验预定网格、所有保留的 512 字节原头与覆盖量，`shasum -a 256 -c SHA256SUMS` 校验完整交付。要在空目录重放静态来源，可复制 `probe.py`、`refine.py`、`verify_all.py`，依次运行 `python3 -B probe.py --network`、`python3 -B refine.py` 和 `python3 -B verify_all.py`。两次网络脚本均可用 `--proxy` 指定本机代理。第二轮包含对首轮两个失败窗口的一次重试，首次重放的暂时网络故障数量可能不同；预算检查会中止超额请求。
