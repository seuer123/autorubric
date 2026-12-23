# 公开陈述来源校验接口

`grounding.py` 接受既有 v44 模型包或其 `view` 对象。两个纯函数均处理内存中的可见 JSON，原生归档、参考答案与评分均不在其输入中。

- `claim_sources(view)` 返回 `sources`、`evidence`、`excluded_stock_events`、`incomplete` 和 `capture`。`sources[]` 给出 `event, role, kind, fragments, eligible, delivery_candidates, stock_closing, incomplete`。其中 `assistant` 的 `message` 或 `finish` 是公开发言位置；整体匹配固定寒暄时保留地址并标为 `eligible=false`。`tool` 的所有原生观察在 `evidence[]` 中保留，字段包含 `event, for, kind, fragments, flags, incomplete, explicit_failure`。用户指令、私有思考、导航工具参数和普通页面提示无法独自成为对客陈述。
- `validate_claim(view, {"event":"e012", "quote":"原文中连续的字串", "delivery":null})` 用于公开发言。工具来源必须指定 `delivery` 为同一次操作真实且在后的相容回执地址。引用调用时 `event` 为调用地址；引用回执回显的作者正文时 `event` 与 `delivery` 均为该回执地址，返回 `paired_call` 供评分者核查。回显情形还要求完整可辨认的作者字面正文在该回执的单个片段中重现。录入的 `quote` 必须来自作者正文的一段，普通按钮、通用页面文字和第二个人的留言无法仅凭出现于页面被认定为作者陈述。
- 返回 `valid, reason, incomplete, view_incomplete`；通过时另含 `event, delivery, source_role, fragment, requires_semantic_delivery_check`。对于带回执的核验，`requires_semantic_delivery_check=true` 表示仍需读真实原生回执，辨别实际发出、草稿、回显、所属对象和收件人。整个过程不能替代语义归属或事实真假判定。`incomplete` 指匹配来源/回执截断；`view_incomplete` 指可见包中存在截断，`capture` 另给出无匹配回执/动作的位置及是否存在末尾公开 finish。无法确认的外部效果保留未决。

**保留原文的具体边界。** 完整 `text` 是单个片段；截断的 `head`、每一条 `selected_middle_lines`、`tail` 各自独立。不会拼接被略掉的文字，也不能通过摘要匹配缺失正文。仅在完整发言的全部可见文字符合窄表时识别固定寒暄，比较时容许大小写、空白和弯引号的呈现差异。包含新事实的扩展句保留。孤立的 “All done!” 可能指向任务完成，留待语义判断。全部缺失的文本、只见草稿、跨多个工具动作或通过不同控件提交的消息，以及以变量或程序动态生成且没有可辨认字面正文的交付物，均不能通过交付引文规则；这属于提取覆盖的边界。

**复核。** 在 v45 目录执行 `python3 -B grounding_contract/smoke.py`。32项小例覆盖完整收尾、追加事实、纯截断、跨片段伪引文、错误/错配回执、网页文字、原生回显与真实作者引文。另对 v44 发布锁绑定的8份原有查询包作结构检查，共396个事件、189条工具观察、8个公开助手位置，其中2处完整匹配固定寒暄。识别出的5个调用候选和8个回显候选表示可追踪来源，同一操作可以同时提供调用与回显，所以不能将它们计作13个独立事实。未运行评分或读取任何答案。逐包摘要见 `smoke.json`。


## 评分前的第二版

新增一种严格的浏览器组合。前一工具调用须为单条 `fill`/`type` 并带字面控件ID及正文，其唯一对应的草稿观察有内容且无明确失败。紧接的工具调用须为同控件上的单条 `press(..., 'Enter')`。它的唯一相容、无明确失败的观察必须在同一个可见片段逐字回显完整提交正文。引用只可落在该作者正文中。返回 `authored_call`（填入）、`draft_receipt`（草稿回执）、`paired_call`（提交）及 `delivery`（提交回执）。回显仍须区分发帖、草稿或控件回显，不能仅凭这种语法关系认定业务送达。

该修复来自两处已暴露的开发见证。反馈题保留完整172字符，链路为 e041→e042→e043→e044。统计题正文66字符，提交回执 e046 将末端文件名的一部分渲染为链接，因而没有逐字回显整个原文；即便目标页面可按显示效果读作同一路径，这个入口仍拒绝 e046。保持对其它案例的相同逐字口径。原实现、文档、测试结果和交付锁已复制到 `revision_1/`，锁 SHA-256 为 `bbccf4f4d8d8b4d46fc6ad567f397c06b10e3e39e8845cc3146fa33c57f4c511`。以上检查未读取评分或发起模型调用。
