# 同预算的轨迹证据保留与选样检验

复用 v55 已曝光的日历、聊天整理、BibTeX 和 PDF 摘要四道开发题。每题四条候选历史和一条独立评价执行。基准作者评分、私有推理和其他任务的执行正文不进入模型材料。研究问题分为压缩后还能核实哪些结果，以及在所有方法都使用同一批压缩历史时，候选选样是否比强覆盖获得更多证据。[实验口径](protocol.json) · [来源与独立分项](../../scale_v55_dev/wildclaw_support/README.md)

## 投影和请求边界

对每条历史使用 60,000 字节上限，每条评价执行使用 120,000 字节上限。前缀方式按原始顺序填入。分段方式保留原始事件地址、调用与回执的关联，再分配用户要求、实际送达的末次回复、开头与末尾的原文，以及任务文字明确命名的文件附近片段。片段保留原文 UTF-8 字节位置，空缺显式标出。两种投影共用格式、上限和模型包封装。[投影实现](projector.py)

两模式下，24 个历史配对都能进入 160,000 字节的请求上限，加入候选指引后最大 122,098 字节。独立评分包按两条准则的最坏 JSON 序列化边界计算，最大 136,241 字节。分段方式保留了历史 778/778 个和评价 162/162 个事件地址。前缀方式分别保留 299/778、78/162 个。分段方式在相同上限内实际容纳的原文字节较少，保留的事件位置更多。事件地址本身不等于内容保全。[请求逐项预检](prompt_preflight.json) · [前处理量与 CPU 记录](preflight_costs.json)

## 独立证据核验

按事先锚定且可回查原字节的核心证据，120,000 字节下，分段方式保留了 6/6 个满足项、1/1 个字段不符项，以及 4/4 个参考仍未知的范围线索。前缀方式分别保留 4/6、0/1 和 2/4。前缀损失集中在 BibTeX 末段的实际文件名、清单与回执链接，以及 PDF 摘要末段的产物核查。按更严的每个原引用事件全文无损口径，分段方式分别保留 6/6、0/1 和 2/4。即便核心反证足以核对 BibTeX 字段，部分外围文字依然超出预算。60,000 与 90,000 字节的敏感性分析保留同样的核心证据数量。[独立复核与敏感性](retention_results.json)

## 同一投影下的选样

只将 16 条共用的分段历史交给选择器，穷举 24 个配对。按原冻结规则，严格候选与保留覆盖集合的放宽规则均为 0/4 换选。已定位到复合 shell 写法和未给出字面输出路径的情形，超出了冻结的保守证据识别范围。其余来源允许的工件条件还需独立核实。[选样及事后诊断](selector_report.md) · [未读题目录核验](remaining_inventory.md)

随后仅用已曝光的开发历史试验受限的复合命令识别，恢复了两条原先漏识别的文件回读。两条历史都已被强覆盖选中，24 个历史配对复算仍为 0/4 换选。下一批按目录列出的五道任务已经固定来源版本和独立角色，每家厂商轮任一次 Query。五题的正文、执行与评分尚未读取，整个预留批次仍待验证历史可比性、端点证据和选样差异。[复合命令开发结果](../../scale_v57_dev/compound_readback/README.md) · [下一批预留身份](next_transfer_reservation.json)

## 固定准则的配对评分

对同一四条已曝光的评价执行，固定七条分项准则、请求封装和 gpt-6.2-astra 评分器，只切换前缀与分段投影。评分前封存全部八个逻辑位置。日历和聊天两题的两种投影分别完全相同，各复用一份评分请求。六次实际评分均首试通过。两种投影各自四个计划位置的提示总量均为 321,128 字节。去重后实际用量为 277,390 个输入 token（含缓存 104,704 个）和 1,057 个输出 token。没有生成准则调用。[输入封存](projection_score/input.lock.json) · [预测及费用](projection_score/results.json)

分段方式判对 6/6 个符合项、1/1 个已知字段不符项。前缀方式判对 4/6 和 0/1，其余三项全部弃判。两种方式都未把符合项判为违规。改进来自可见的 BibTeX 终态清单和副本校验，以及 PDF 摘要后段的交付数量核验。BibTeX 不符项检查的是历史请求中的标识要求，范围限于字段格式。开发题和已知分项用于诊断证据呈现，四题整项完成度、候选选样的独立增益与新题效果还待检验。[逐项预测](projection_score/results.json)

## 复算

前两条命令仅重取已登记的 20 个开发轨迹对象，缓存已存在时直接校验。随后命令从同一缓存重建投影、字节台账，并可复算 Support 和 Query 的两项独立核验。运行对象的评分元数据始终逐字节跳过。所有归档工具动作保持为文本。

```sh
python3 -B ingest.py /tmp/autorubric-v56-wildclaw support
python3 -B ingest.py /tmp/autorubric-v56-wildclaw query
python3 -B preflight.py /tmp/autorubric-v56-wildclaw
python3 -B retention.py --mode mixed --cache /tmp/autorubric-v56-wildclaw/query_cache.json --packets /tmp/autorubric-v56-wildclaw/query_mixed.json
python3 -B retention.py --mode prefix --cache /tmp/autorubric-v56-wildclaw/query_cache.json --packets /tmp/autorubric-v56-wildclaw/query_prefix.json
python3 -B verify_selector.py --support /tmp/autorubric-v56-wildclaw/support_mixed.json
python3 -B remaining_inventory.py
python3 -B score_development.py /tmp/autorubric-v56-wildclaw verify
python3 -B reserve_next.py
```
