# WebMall 的多模型购物工具归档

**已核实 1 个新的开发案例。** 四个不同模型执行同一条普通商品搜索请求，均留下工具调用和店铺原生返回。公开商品表提供独立参照，可以分别验证具体返回结果的商品标识、店铺及链接。其余 90 道已列入目录的需求保持未读；此次没有新增正式样本。[事前登记](registration.lock.json) · [核验分母](status.json) · [发布方实验说明](https://wbsg-uni-mannheim.github.io/WebMall-Interfaces/)

**归档结构。** 在 WebMall-Interfaces 固定提交的 API-MCP 结果中，91 个任务 ID 各有 GPT‑4.1、GPT‑5 Medium、GPT‑5-mini Medium、Claude Sonnet 4 的结果身份。11 个发布类别包括具体产品检索、价格比较、兼容性、替代品和购物流程。只读单品检索类共有 12 个任务。本轮按编号取第 1 个，前三个模型作为 Support，Claude 作为独立模型 Query。四种模型来自两家供应方，使用同一 MCP 接口。91 个任务共用四个模拟商店目录，任务 ID、商品、物理世界和独立任务家族须分别计数。目前逐条验过的原生回执和参考只覆盖 1 题。其余 90 题的身份有四个模型，原始运行完整性、直接参考及家族边界仍未知。[身份投影](identities.json) · [固定仓库](https://github.com/wbsg-uni-mannheim/WebMall-Interfaces/tree/152b7c78258fffffccea9b38ef9210e7bcd2dfcd)

**案例与回执。** 用户要求找出 AMD Ryzen 9 5900X 的所有报价。四条记录的任务原文相同，每条有四次查询，分别访问四个模拟店。16 次调用均有工具名、参数、调用 ID 和原生 JSON 返回。作者的导出代码根据调用 ID 匹配工具消息，取该消息的实际内容存入 `tool_output_raw`。各执行的请求或结果顺序摘要不同，四份最终答复有三个不同全文摘要。四个角色的每份原生记录都在第一店检出商品 1954，第二店检出商品 3518，相应链接都出现在该角色的最终答复中。店铺混排结果还含相近型号，因而不能仅凭“搜索到了处理器”确认型号正确。[四角色原生证据](native.json) · [调用与回执的发布方绑定](https://github.com/wbsg-uni-mannheim/WebMall-Interfaces/blob/152b7c78258fffffccea9b38ef9210e7bcd2dfcd/src/benchmark_api_mcp.py#L450-L455)

**独立商品目录核查。** 另行锁定同一物品的精确型号标题筛选，在发布方四份静态商品表分别检查 1,152、1,095、1,156、1,020 条记录，共 4,423 条。四店精确匹配数依次为 1、1、0、0。两项均为已发布商品，其店内 ID 与原生返回一致。这支持逐报价的身份核验，也支持该固定目录内按标题精确型号计数。两项都来自同一处理器型号，因此消费者说“一个匹配”时要分清型号和报价单位。搜索返回本身存在分页；本次没有验证所有标题别名、历史数据库快照与运行端部署版本，也未用发布方的答案或成功分数。[目标过滤登记](fixture_screen.lock.json) · [过滤结果与定位](fixture.json) · [发布方四店目录](https://github.com/wbsg-uni-mannheim/WebMall/tree/2697d35cdfcfedcf1ade89b7ad86722db8daa8a7/product_data)

**复核。** `python3 -B verify.py` 离线验证所有散列、分母和两条商品的独立连接。在线复取依次运行 `inventory.py`、`register.py`、`native.py`、`fixture.py`、`bind_export.py`。源为 Git 固定提交的单模型多任务 JSON；只读取每个文件起首 1 MiB，以字段偏移截取登记的第一条记录，只解码其目标、公开最终答复和原生工具列；随后任务的字节未作为轨迹解析。完整档案通过 Git 树标识，本次保存并核验读取段和目标记录的 SHA-256，未复算完整多任务大文件。既有保护集保持封存，所有素材以静态数据读取，未操作商店或调用模型。
