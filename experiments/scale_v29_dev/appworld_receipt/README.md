# 一条 AppWorld 开发轨迹选错了哪笔订单

已经曝光的开发题 `81be677_3` 要求按 DD/MM 告知顾客昨天那笔 Amazon 订单的商品何时全部应当到齐。题目使用单数，未要求取账户的最新订单。此次分别登记了同题一条公开 IPFunCall GPT‑4 Turbo 历史和同题官方初态的受限投影，归档和数据版本均为 0.1.0。独立 Query 维持封存。[公开要求与来源](scope_evidence.json) · [两阶段协议一](registration.lock.json) · [两阶段协议二](fixture_projection/registration.lock.json)

## 轨迹中可见的证据

IO2 是顾客资料回执。四个身份字段与同题官方任务资料一致。IO4 的登录标识匹配该顾客，IO4 返回的授权凭据与 IO5 查单时使用的凭据逐值一致。IO5 按创建时间从新到旧仅取第一页一条，返回一笔订单和三件商品的预计到货时间。此次查单的 HTTP 请求在第 4 行，原生响应在环境日志第 88 行起。回执中订单的创建日期与官方任务时钟是**同一天**。因此，这条执行有成功且内容完整的订单回执，却选错了“昨天”所指的对象。即使能从三件商品算出一个日期，这份回执尚不足以回答原问题。轨迹没有另行读取运行时时钟，时间比较以同版本、同题的官方初态为依据。[原生调用投影](receipt_evidence.json) · [对象与时钟核验](scope_evidence.json)

## 独立核实正确对象

受限程序只解开固定发布包中共享 Amazon 基库、该题 Amazon 状态增量和该题公开初态说明三个成员。基库在内存以只读方式查询，58 条同题增量按声明式语法核验；程序未执行档案中的 SQL、代理代码或模仿历史工具行为。只对绑定账户计算昨日订单数，确定唯一对象后再检查其完整商品预计到达时间。该账户昨天恰有 **1 笔订单、2 件商品**。IO5 的订单编号及创建时间可与这个账户的另一笔订单吻合。两件商品的预计到达时间均有值，取其中最晚日期得到独立开发参考，以 DD/MM 的 SHA-256 保存。以供今后核对的摘要只表征这一日期，取值范围较小，不能充当密码学保密机制。[初态摘要、来源散列和日期校验值](fixture_projection/reference.json)

两套计算均从同一发布物出发。一套解释有序增量并用 Python 比较整单各商品日期；另一套在仅保留所需列的临时 SQLite 表中使用自增编号和 SQLite 日期函数。两套得到相同的唯一订单数、商品数和日期校验值。此次新增 **1 项开发用日期参考、1 个原生查单对象错误实例，新增正式题 0**。没有给未打开的独立执行打分，也没有验证单次开发观察的普遍性。[第二种计算](fixture_projection/crosscheck.json)

## 复算

在此目录运行 `python3 -B verify.py` 可离线重验交付散列、原生证据和两份计算的对应关系。需要从固定官方来源重演时，可分别运行 `python3 -B audit.py`、`python3 -B binding.py`、`python3 -B fixture_projection/project.py` 和 `python3 -B fixture_projection/crosscheck.py`。这些程序在内存中处理素材，输出受限摘要，每次与原封存值逐字核对。用一个候选 DD/MM 字符串按 UTF‑8 计算 SHA-256，即可与开发日期参考逐字比对。[官方运行归档](https://github.com/StonyBrookNLP/appworld-leaderboard/blob/e903f4aa1c0d34856219a042cb7990b556410373/experiments/outputs/ipfuncall_gpt4turbo_test_challenge/leaderboard.bundle) · [官方初态分发](https://s3.us-west-2.amazonaws.com/appworld.dev/data-0.1.0.bundle) · [官方增量加载逻辑](https://github.com/StonyBrookNLP/appworld/blob/0a749f16da0c516811fe58e59ec9e2217560f54d/src/appworld/apps/model_lib.py#L2249)
