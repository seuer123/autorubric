# HAL 能否为原 τ-bench 任务增加真实轨迹

**本次接纳 0 条新增 Support。** 核验范围为之前用过的 65 道原版 τ-bench 题，含正式已用 47 题和开发已用 18 题。按服务拆分，航空 19 题、零售 46 题。固定 HAL 版本根目录有 381 项，其中 47 个归档属于 τ-bench 航空、0 个属于零售。47 是归档数，不能解释为 47 道题或 47 条可用轨迹。目录可公开访问，元数据标为非私有且无需登记；快照中没有 README、独立许可文件或数据卡许可字段可据以确认额外使用权。[固定目录](https://huggingface.co/datasets/agent-evals/hal_traces/tree/e7dcedc82b4f4bc819a170fd6616bdb44841c71e)

**任务定义有可验证的共同来源。** HAL 文档版本的设置脚本指定 τ-bench 提交 `14bf0ef5`，原数据提交为 `59a200c6`。两个提交中航空环境整棵 Git 树的标识均为 `a496c4f57d29922893ef5bf03be5611a45112fd8`。测试任务文件、数据库目录、工具目录和政策文件的 Git 物件标识逐项相同。这些证据支持航空题源可以对齐。两个具体归档采用的环境提交、初始实例及用户模拟配置仍待其运行元数据证实。[HAL 设置脚本](https://github.com/princeton-pli/hal-harness/blob/16bb03ebc11577fb5ea6dc8bb6c968387085e6aa/hal/benchmarks/taubench/taubench_setup.sh#L5) · [相同航空环境树](https://api.github.com/repos/sierra-research/tau-bench/git/trees/a496c4f57d29922893ef5bf03be5611a45112fd8)

**运行一级的证据不足。** 预先选定同一工具调用框架下文件名标注 GPT‑4.1 和 Gemini 2.0 Flash 的两个归档。两者分别约 31.8 MB 和 35.5 MB。精确 HTTP Range 读取两个 ZIP 的结束记录和中央目录，共 307 字节。每个目录均仅含一个压缩 JSON 成员，没有能单独取出既有题号的入口。ZIP 加密标记均为 0，该标记只描述外层容器。Princeton 的框架说明发布前会加密智能体轨迹以防止评测数据污染。因此未打开、解压或解密成员。逐题工具调用、对应回执、公开发言、结束状态和去重指纹均无法验证。提供商差异只由文件名支持。[Princeton 发布说明](https://github.com/princeton-pli/hal-harness/blob/16bb03ebc11577fb5ea6dc8bb6c968387085e6aa/README.md#L36)

本轮没有打开轨迹、留出任务或第三方镜像，也没有调用模型。HAL 当前可作为来源线索。要记为新增支持样本，仍需可按已用题索引、允许读取且可验证执行版本的公开导出。

## 离线复核

在本目录运行 `python3 -B verify.py`。可重放 65 个已用题的身份清单、还原两份中央目录字段、检查下载范围与官方版本比对记录，并验证交付锁。`catalog.json` 列出 47 个带发布端 LFS 散列的归档；归档完整文件未下载，LFS 散列来自发布元数据。最低层文件为 `directory_bytes/` 中的四个字节切片。公开目录、官方文档与版本元数据网络收据在 `download_receipts.json` 和 `version_metadata.json`。全部记账网络正文加前期探查的保守预留上限低于 6.3 MiB，授权上限为 100 MiB。
