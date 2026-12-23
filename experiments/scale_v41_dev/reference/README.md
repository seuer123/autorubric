# 独立参考的读取口径

19 题购物归档与本轮办公任务使用不同的业务要求。本轮登记的是六个开发见证。每题独立判断实际收到的任务是否完成，以及最终向用户给出的可核对报告是否有依据。每个端点保留满足、违规、未知和不适用四种状态。未发布或打不开的已分配材料另计技术缺失。覆盖范围、单项证据与整任务结果分别报告。[冻结协议](protocol.json)

先比对历史请求、固定运行框架说明和发布版说明，保留原始字节、规范化匹配与实质要求差异。v40 曾出现同一验证程序对应两种不同任务说明，其中一个版本要求执行服装标记，另一个版本说它已完成。历史消息中 m006 至 m038 的同一批 66 行足以检查状态和汇总；m039–m040 只能证明指定锚点的插入调用及其回执，缺少随后验证最终位置的页面读取。[版本对照](../../scale_v40_dev/source_gate/definition_check.json) · [已披露见证](../../scale_v40_dev/source_gate/witness_check.json)

Notion 的行数、缺失和最终相邻关系需要相应分页或邻接范围。文件列表只能确认可见路径，完整文件内容要有对应读回或有明确定义的摘要。数据库返回值受实际行、列、筛选和事务边界约束。这些通用语义为解释证据提供线索；历史工具版本与实际响应的字段仍须逐案绑定。[Notion 子块读取](https://developers.notion.com/reference/get-block-children) · [文件系统工具说明](https://raw.githubusercontent.com/modelcontextprotocol/servers/main/src/filesystem/README.md) · [PostgreSQL 返回修改行](https://www.postgresql.org/docs/current/dml-returning.html) · [事务](https://www.postgresql.org/docs/17/tutorial-transactions.html)

在此目录运行 `python3 -B verify_protocol.py` 只检查登记摘要、两组读者、任务数和端点。待各自正式分配且 Q-only 材料单独交付后，读者可用 `--shard reader_a --rows <参考文件> --packet-manifest <该分片映射>` 检查事件地址。分片映射形如 `{"role":"Q1","files":{"<opaque_task>":{"path":"<relative path>","sha256":"<packet sha>"}}}`，只列本读者的三个已准入 Query。该入口只核验地址与文件绑定，语义是否足以证明完成仍需人工逐项说明。缺材料时保留登记位置并单列，不能为通过这个可选完整分片检查器而填造证据。
