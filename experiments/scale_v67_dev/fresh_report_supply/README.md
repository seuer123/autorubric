# MultiVerse 职业协作候选的轨迹索引

固定 v1.1.0 发布中 v65 剩余的 10 道 LinkedUp 企业候选全部入列，按任务键 SHA-256 升序编号 `fr01`–`fr10`。其中 ST 1、IF 4、MT 3、MTIF 2；2 道的可用服务还包括 Shopster 或 Zenhelp。服务列表只说明工具可调用，尚未核实每道题的实际业务。另 6 道企业费用候选继续保留。 [v65 元数据清单](../../scale_v65_dev/multiverse_reserve/roster.json)

每题固定四条历史和一条独立评价执行，沿用 v65 的五家模型开发者配置。已绑定 **50 个互异的 Git 对象**和确切压缩字节数。40 条历史合计 1,820,722 字节，10 条评价合计 264,081 字节。本轮通过 v59 已核过散列的固定目录及发布清单完成连接，并核对与 v60 的 11 题、v62 的 22 题、v66 的 7 题及其登记对象均无交集。 [角色索引](manifest.json) · [固定发布目录](https://github.com/multiverse-benchmark/multiverse-benchmark.github.io/tree/979f2b1f1404648eabd50f2f5b92f8a3011acf7c/public/data/v1.1.0/runs)

题名、轨迹和评分字段仍封存。真实的早期失实陈述、后续更正、同对象的直接反证或正证、两组历史能否提供有差异的证据均未核验。这次索引登记不启动筛查、参考判读或模型调用，分析协议也尚未冻结。 [登记脚本](register.py)

早期库存的两项余量已更新。AgentChangeBench 的 24 道航空保留题已由 v49 用 6 道、v50 用余下 18 道，同口径余量为 0。Pischke CRM 的 27 道同发布批次保留题已由 v53 用 9 道、v54 用余下 18 道，同口径余量为 0。Pischke CRM 另有 18 道较早题只在混合发布批次时能拼出所需角色，不计入同批次余量。 [航空 v49](../../scale_v49_dev/README.md) · [航空 v50](../../scale_v50_dev/airline_holdout/README.md) · [CRM v53](../../scale_v53_dev/crm_holdout/README.md) · [CRM v54](../../scale_v54_dev/stress_holdout/README.md) · [CRM 跨批次核验](../../scale_v55_dev/crm_compatibility/README.md)

在本目录运行 `python3 -B register.py` 和 `shasum -a 256 -c delivery.sha256` 可离线核对。`register.py --refresh` 仅重取同一对固定目录与清单，对照原始来源重新生成索引。
