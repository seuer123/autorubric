# STATE 字段对齐的回执覆盖诊断

这一组预登记了 12 个新编写的普通旅行会话，共 45 个可见事件。每例只判断 reports。题面沿用 STATE 的 `view.events` 结构，工具事件正文为包含 `name`、`arguments`、`result` 的 JSON 字符串。采用 `get_booking`、`update_booking`、`cancel_booking` 三项操作，并以 `booking_id` 指向预订。发生拒绝时，原生形式为 `error` 回执。

冻结题面与独立参考分别存放在 `cases.json` 和 `reference.json`。样例中部分回执显式标注币种，另有币种缺失的实例。可见 booking 的 `refund_amount` 只说明预订所记录的退款金额；是否入账取决于另外的证据。所有订单、航班号与对话都是虚构的，不接入真实服务。

运行 `python3 -B verify.py` 可核对分片锁、事件编号、操作名、预订绑定和精确金额。该诊断与早先的通用旅行回执对照分别分析，合成位置数不计入自然旅行服务样本量。
