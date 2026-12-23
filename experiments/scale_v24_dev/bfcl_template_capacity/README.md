# BFCL 普通出行题型的元数据容量

在 BFCL V4 的固定任务版中，对基础、多轮缺工具、缺参数、长上下文四个类别的题表只保留 TravelAPI 或 TravelAPI 与 TicketAPI 的纯出行组合。共有 112 个题号，其中 52 个仅含 TravelAPI，60 个同时含两类。对完整用户题面和初态一起逐字规范化去重后，有 89 组。工具类型序列共有 28 个代理分组。[固定任务源码](https://github.com/ShishirPatil/gorilla/tree/6ea57973c7a6097fd7c5915698c54c17c5b1b6c8/berkeley-function-call-leaderboard/bfcl_eval/data) · [元数据及散列](inventory.json)

这份清单未读取模型轨迹或成绩。89 组表示题面与初态的结构容量，真实模型角色、回执完整性和独立参考仍待逐题匹配。固定四类数据的原始 URL、字节数及 SHA256 在清单内。运行 `python3 -B inventory.py` 可离线重算汇总，或用 `python3 -B inventory.py --fetch` 重新拉取固定版本核验。
