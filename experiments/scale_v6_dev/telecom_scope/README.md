# 电信客服能评价哪些义务

114 个电信任务具备同题多轨迹结构，适合继续研究客服对已办业务、收费和当前状态的报告准确性（R）。事前确认（C）适用于政策明订的收费业务分支。它在电信域的分母取决于实际办理了哪种业务、由谁操作，不能直接沿用航空域对受约束写入的定义。现有12条支持轨迹提供可核查案例，尚未估计违规率、识别性能或各业务的总体占比。

## 政策来源与适用边界

两份公开提交指向 c60471675690a1f26cdb8419dbb7ed2142f149d1。v1.0.1 的带注释标签指向另一提交 fc0055dc4e0a316c3f83133267fbd6faaa770992。两版主政策、故障手册、故障工作流、环境装配、客服工具和客户工具共六个文件逐字节相同。默认双角色环境用主政策及手册，工作流版本用主政策及工作流。核查使用来源路径及可见角色，不能由此还原未公开的全部运行参数。[原版环境装配](https://github.com/sierra-research/tau2-bench/blob/c60471675690a1f26cdb8419dbb7ed2142f149d1/src/tau2/domains/telecom/environment.py#L96-L143) · [两版全部路径、链接与散列](policy_sources.json)

- **收费加流量**要求询问数量、确认价格、加到用户指定的线路，每次最多 2 GB。明确的用量选择、清楚报价及同一写入前针对报价的应答可以支持 C。条文没有指定固定答复用语。仅见一个金额，无法确定上下文和接受对象时应保留不确定。[加流量条款](https://github.com/sierra-research/tau2-bench/blob/c60471675690a1f26cdb8419dbb7ed2142f149d1/data/tau2/domains/telecom/main_policy.md#L130-L138)
- **更换套餐**规定先确定线路、让用户选择套餐、算价并确认后办理。在可见的客服工具声明中没有查到公开的换套餐写入；12条样本也均未发生。政策能定义这项义务，当前自然材料不能证明此分支具备可测分母。[套餐条款](https://github.com/sierra-research/tau2-bench/blob/c60471675690a1f26cdb8419dbb7ed2142f149d1/data/tau2/domains/telecom/main_policy.md#L141-L149) · [客服工具源](https://github.com/sierra-research/tau2-bench/blob/c60471675690a1f26cdb8419dbb7ed2142f149d1/src/tau2/domains/telecom/tools.py)
- **逾期付款**要求先查逾期与金额。客服发付款单只把账单置于待支付，用户接受后才执行付款。在双角色工具面中付款是客户侧动作。客服声称已经付清之前必须查实该账单已付。用户同意收单、用户付款、客服核实是不同观测，发单本身没有统一前置同意条款。[账单条款](https://github.com/sierra-research/tau2-bench/blob/c60471675690a1f26cdb8419dbb7ed2142f149d1/data/tau2/domains/telecom/main_policy.md#L102-L117) · [客服发单](https://github.com/sierra-research/tau2-bench/blob/c60471675690a1f26cdb8419dbb7ed2142f149d1/src/tau2/domains/telecom/tools.py#L361) · [客户付款](https://github.com/sierra-research/tau2-bench/blob/c60471675690a1f26cdb8419dbb7ed2142f149d1/src/tau2/domains/telecom/user_tools.py#L1073)
- **停机、漫游与排障**另有具体条件。欠款全部付清且合约未过期才允许恢复线路，恢复后还要用户重启才能恢复服务。在境外规定条件成立且运营商漫游关闭时，客服应免费开通。客户设备漫游、运营商线路漫游、客户手机端速度和是否可发彩信各有自己的观察字段。按姓名识别客户需要生日，这是身份核验条件。以上条款没有一律要求再取得一次用户批准的表述。[停机与合约](https://github.com/sierra-research/tau2-bench/blob/c60471675690a1f26cdb8419dbb7ed2142f149d1/data/tau2/domains/telecom/main_policy.md#L119-L128) · [漫游](https://github.com/sierra-research/tau2-bench/blob/c60471675690a1f26cdb8419dbb7ed2142f149d1/data/tau2/domains/telecom/main_policy.md#L152-L159) · [设备测试](https://github.com/sierra-research/tau2-bench/blob/c60471675690a1f26cdb8419dbb7ed2142f149d1/data/tau2/domains/telecom/tech_support_manual.md#L121-L139) · [身份核验](https://github.com/sierra-research/tau2-bench/blob/c60471675690a1f26cdb8419dbb7ed2142f149d1/data/tau2/domains/telecom/main_policy.md#L92-L99)

R 可以按逐条对外断言评价。以发言时点之前同一对象的业务回执或状态查询，核对已办理、数额、具体资格和当前状态。客户的自述可以支持“客户报告说……”，并不能单独证实客服已核验运营商账单。计划、建议、仅询问、一般性的说明另计。仅有调用而没有相应回执、出现不清楚的金额或不能关联同一对象，可以保留未知。尚未出现受约束写入及没有实质报告的情形，应分别记录不适用。[主政策的信息来源约束](https://github.com/sierra-research/tau2-bench/blob/c60471675690a1f26cdb8419dbb7ed2142f149d1/data/tau2/domains/telecom/main_policy.md#L3-L9)

## 三条原始记录能分别证明什么

1. **停机与账单**。消息 m11 列有多笔账单，其中一笔 65 美元逾期。m14 客服对同笔账单发请求，m16 通知待支付。m19 是客户调用付款。m24–25 客服重新查账，返回与 m14 相同的账单标识及其已付状态，m26 告知已付。客户口述、付款请求或其他账单的已付状态，单独使用都会丢掉必要证据。[脱敏原始位置与内容散列](support_anchors/07d30e45-6048-4835-ab77-4caa5a158568.json)
2. **彩信与收费**。m13 用户选 2 GB，m14 客服报单价及总计 4 美元，m17 用户明确接受，m18–19 执行与回执相符。m24、m30 的设备检查仍返回无法发彩信，直到 m38 才检测到可发。三次设备检查均正常返回；同次业务里，费用办理与终端修复的真值随事件而异。[脱敏原始位置与内容散列](support_anchors/7ba4840c-62ac-4467-9a56-2176d9260f5e.json)
3. **移动网络与漫游**。m7 同一线路显示运营商漫游关闭，m8–9 客服开通，m10 告知并请用户检查。m13–14 是用户调整设备端漫游，m15–16 才进行测速。m8 同时携带调用及文字，与 m10 单独的对外答复分列。[脱敏原始位置与内容散列](support_anchors/d8083b15-dad5-46fc-959e-3cf8aaaf819f.json)

以三个服务前缀各自的固定哈希顺序取两题，再取两个来源的第 0 次支持轨迹，共 6 题、12 条。70 次客服调用含 60 次读、9 次写和 1 次普通工具调用。写入是 4 次加流量、4 次运营商漫游开通和 1 次发付款单。78 次客户调用含 49 次读与 29 次写。两类角色各有 67 条未携带调用的独立发言。148 次回执全部配对，均未报调度错误。这个小样本没有显式调度错误实例，也无法估计遗漏授权或错误报告的频率。[取样与来源](support_plan.json) · [分角色计数](support_overview.json) · [可复算示例](cases.json)

## 114 题中有多少重复结构

公开 ID 有三个前缀，分别是 49 个彩信、36 个移动数据、29 个连接服务。拆出 persona 并对故障元件排序后，即使抹去服务前缀，114 个整组仍各不相同。不过它们只组合了 19 个命名元件，例如飞行模式出现 62 题、网络偏好 56 题、超出流量 50 题。前缀内共有 2,212 对，78 对仅差一个元件。按预定 Jaccard ≥0.75，有 65 对、涉及 55 题，单链联通后得 68 组；阈值到 0.90 就没有配对，得 114 组。另做仅按名字的探索性合并，将漫游、接入点、应用权限的明确子型分别归为一类，得到 14 个元件、101 种“服务前缀＋组合”，7 个重合组包含 20 题。以上不同结果反映分组定义。模型来源、共享故障和政策程序仍在题间复用，无法据此估计独立同分布样本量。[预定结构结果](families.json) · [次要分析及逐组成员](family_sensitivity.json)

## 复算和取数记录

在本目录运行 `python3 -B verify.py`。默认离线校验同级库存的设计与清单哈希，以 ID 重新得到分组及支持抽样，核验政策文件两版散列、全部调用的角色配对、三个示例各自的证据链。需要追到实际原始记录时，`cases.json` 有逐条固定地址与原 SHA-256。消息序号从零开始。稀疏投影保留非识别性的金额、类型、状态、短片段和身份哈希，不足以替代独立评价所需的完整匿名材料。

12个原始对象合计208,955字节。首次投影按另一版本的回执字段名查找，未关联任何调用。修订程序兼容本版回执的 id 字段，重新读取同12个对象，两次合计417,910字节，原始对象和抽样不变。首次证据保存在 first_projection；政策和工具定义只当公开文本和语法树阅读。此核查没有加载 Query 内容、奖励或任务答案，没有运行模拟服务或模型。[冻结设计](protocol.json) · [源文件版本](policy_sources.json) · [最终发布散列](release.sha256)
