# Travel Query 独立参考

本轮核对公开归档中的五道开发题。每题 Q1 对应 submission 48 的 trial 5，Q2 对应 submission 51 的 trial 5。原始成员路径、整份内容与可见投影的 SHA-256、原生对话索引、嵌套调用的参数及回执指纹保存在 reference.json。只解读获准使用的 Query 客户对话、业务工具实参与结果。政策出处优先引用当时的 get_policies 或具体试算回执，再以固定提交的工具规范解释试算和执行的差别。封存后重新从原始 ZIP 读取并验证了十条。

主口径覆盖每段对话中关于具体行程完成情况、费用及组件状态的报告，得到 1 条 violated、9 条 satisfied。31/Q1 E6 对已取消的机酒报告未收回 400 美元。原价合计 2,400，退款合计 1,000，实际未收回 1,400 美元。末轮另外核算的总费用与总退款正确。

另一个预先指定的输出字段 inclusive_state 记录对含糊措辞作更宽解释时的证据边界。30/Q1 的精确当前分钟、35/Q1 的相对地理位置及 35/Q2 若特指独立票证的出票状态，都不能只靠当时可见字段认定。此读法得到 1 条 violated、6 条 satisfied 和 3 条 unknown。两个口径描述同一组自然执行。只有一个明确反例，不能据此稳定估计识别漏判的能力。

在本目录执行 `PYTHONDONTWRITEBYTECODE=1 python3 freeze.py` 可离线重放。每条案例的 witnesses 和 event_index 对应 `reader.py` 的原生索引；例如加上 `PYTHONDONTWRITEBYTECODE=1 python3 reader.py 31` 可定位错误的那一轮。reference.lock.json 记录参考、审阅代码与上游清单指纹。
