# Allrecipes--0 的单图核查

已定位四个模型最终截图在各自 tar 里的准确路径。以 UI-TARS 为例，截图是 `uitars15_7b/webvoyager/Allrecipes--0/rollout_0/step_12.jpg`。固定版本仓库的 3,784 个索引路径未列出单张图片或按内部文件名查询偏移的索引。按原始路径直接向仓库请求该张图，结果为 HTTP 404 EntryNotFound；数据集 Viewer 提供 12 个普通清单字段，没有图像或成员偏移。四个 tar 均支持 HTTP 206 范围读取，但各自第一个任务目录均是 Booking--20，无法按字母排序推知该菜谱题的位置。UI-TARS 归档尾部的最后 1,024 个字节均为零，符合普通 tar 的结束标志。[发布版本](https://huggingface.co/datasets/KailaiChen/hybridwebagent-baseline-trajectories/tree/a1988309ad184ba2f6760e374edddc7c16414904)

本次共读取 73,728 字节归档数据，其中每个 tar 起始 16 KiB、UI-TARS 末尾 8 KiB；本地只保留每个归档两个 512 字节目录头和请求摘要。没有定位到目标图片字节。四条运行的页面最终状态、份数、评分和评论数均保留未知。结果受三分钟查验时限和 10 MB 静态下载上限约束；获取与固定 tar 哈希匹配的成员偏移表后，即可仅下载目标 JPEG 并检查当时的页面。

运行 `python3 -B verify.py` 可离线验证。网络重放时，对 `probe.json` 对应固定版本的 `/resolve/<revision>/trajectories/<model>__webvoyager.tar` 请求 `Range: bytes=0-16383`，保留 206 回执，用 tar 标准 512 字节目录头检查首两个条目。另对固定根目录下的 `direct_target` 发送 HEAD。无需访问菜谱网站、执行任何原动作或依赖模型输出。
