# Hyper-τ 零售任务的数据资格

**新目录中有 10 个发布方标为新增的零售 ID，本次核实可组成三条历史执行加一条独立执行的新客服任务为 0。** Sierra 的普通 τ³ 零售仓库当前提交与 v8 已审计版本相同。v8 对 114 个零售 ID 核实了 77 个有四条历史、两条独立执行的结构，场景谱系与旧任务重叠，已确证的独立新场景为 0。[τ³ 固定版本](https://github.com/sierra-research/tau2-bench/tree/eb922f20204e3ed2e639699c87c6844f294d48e2) · [原跨版本审计](../../scale_v8_dev/airline_retail_inventory/README.md)

Hyper-τ 的新零售目录列出 114–123。先排除与旧保留题重号的 114，在 115–123 中按预定散列选择 120。只检视其作者描述的业务类别，核实为已交付商品换货。完整公共政策与任务说明能绑定到同一不可变发布版本。仅凭新增 ID 和更换政策无法证成新的独立家族。其余 9 个新 ID、38 个旧保留 ID 的正文均未调阅。排除编号见完整清单。[案例登记](registration.lock.json) · [排除清单](export_shape.json) · [官方新增目录](https://github.com/sierra-research/hyper-tau-bench/blob/210a903136685e047b52564fa6ec6bb188cfffed/data/tau2/domains/retail_plus/new_tasks_source.json) · [零售政策](https://github.com/sierra-research/hyper-tau-bench/blob/210a903136685e047b52564fa6ec6bb188cfffed/data/tau2/domains/retail_plus/policy.md)

官方构建轨迹目录含 53 份外层开发执行、53 份配套资料和 1 份清单，其中 6 个外层槽位属于零售。7 个排行榜提交公布的是构建者、设置和指标，公开顶层字段未提供可定位到内层客服的多模型执行档。固定审计的第一个零售外层样例 `rel007` 中，`eval_tasks` 有 134 行，其中题 120 占 1 行。全部行只有两个标量。官方渲染源码第 533 行将其分别解释为任务 ID 和奖励。审计只读行的形状和 ID；奖励值不参与选样或判定。外层的代码构建调用、工具输出与顾客服务链条是不同的事件来源。[公开构建清单](https://github.com/sierra-research/hyper-tau-bench/blob/210a903136685e047b52564fa6ec6bb188cfffed/web/leaderboard/public/build-trajectories/manifest.json) · [官方字段解释](https://github.com/sierra-research/hyper-tau-bench/blob/210a903136685e047b52564fa6ec6bb188cfffed/web/leaderboard/src/components/BuildTrajectories.jsx#L533) · [模型提交字段核对](public_contract.json)

官方文档说明完整顾客对话由实际运行保存到 `data/simulations/hyper_tau/`。固定仓库完整树的该路径下有 0 个已发布文件。要让题 120 具备实验资格，最小新增材料是同一业务任务、同一初态和政策下至少三条候选、另有一条独立执行，每条要标明实际客服模型、试次、顾客侧对话、业务对象对应的原生工具调用和回执。开发者模型名和任务级奖励无法重建这些字段。此结论限于所查仓库、官方榜单和固定样例；其他渠道是否保存内层日志仍未证实。[官方运行产物说明](https://github.com/sierra-research/hyper-tau-bench/blob/210a903136685e047b52564fa6ec6bb188cfffed/README.md#L99) · [发布物散列与目录统计](evidence.json)

在此目录运行 `python3 -B verify.py` 可离线复查交付与历史保护清单。重新核对固定官方发布物可依次执行 `catalog.py`、`export_shape.py` 和 `public_contract.py`。全过程没有启动模拟器或模型，没有执行历史操作。
