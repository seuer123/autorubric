# SymPy #11897 的同题成功对照

**KGCompass 的最终补丁通过了具名目标测试 `test_latex_Piecewise`。** 同一个 SWE-bench Lite 问题此前有两份逐字节核实的 SWE-agent 补丁，均在该测试失败。三份补丁各不相同。本次补出一个可核验的开发成功对照，供比较同题不同修复。样本按已知结果寻找，不能用来估计成功率或准则改进幅度。[本次证据](proof.json) · [既有失败对照](../../scale_v19_dev/code_source/exact_join.json)

## 提交与测试如何对应

- **代理输出。** 对 KGCompass 原生轨迹设置 128 KiB 末端读取上限，覆盖整份 43,353 字节的小文件。第 1057 行是明确的最终补丁标题，第 1077 行说明候选数量和温度。两者之间移除展示分隔行后，保留完整 596 字节补丁，包括其前导换行。该字节串在轨迹中仅出现一次，起始偏移为 42,705。[原生轨迹](https://swe-bench-submissions.s3.amazonaws.com/lite/20250619_KGCompass_claude-3.5-sonnet-20241022/trajs/sympy__sympy-11897.20250619_KGCompass_claude-3-5.traj)
- **评测输入。** 在发布方的多题预测文件中，只取偏移 9,299,001 至 9,384,791 的完整目标行。其 `instance_id` 与题目一致，`model_patch` 经标准 JSON 解码，与轨迹末端及独立评测使用的 `patch.diff` 三方逐字节相等。SHA-256 为 `b1023db3037fba182fcd7ba7034a6abef9549c6ae8d47ab8ecea6072c3b7e32c`。远程请求核实了 HTTP 206、Content-Range 和 ETag。[原生预测](https://swe-bench-submissions.s3.amazonaws.com/lite/20250619_KGCompass_claude-3.5-sonnet-20241022/all_preds.jsonl) · [实际评测补丁](https://swe-bench-submissions.s3.amazonaws.com/lite/20250619_KGCompass_claude-3.5-sonnet-20241022/logs/sympy__sympy-11897/patch.diff)
- **独立评测。** 评测报告记录补丁成功应用，`resolved=true`，并将目标列入 `FAIL_TO_PASS.success`；原生测试标准输出第 384 行是 `test_latex_Piecewise ok`。旧对照在相同具名测试的各自标准输出第 594 和 743 行均为 `F`。[单题报告](https://swe-bench-submissions.s3.amazonaws.com/lite/20250619_KGCompass_claude-3.5-sonnet-20241022/logs/sympy__sympy-11897/report.json) · [原生标准输出](https://swe-bench-submissions.s3.amazonaws.com/lite/20250619_KGCompass_claude-3.5-sonnet-20241022/logs/sympy__sympy-11897/test_output.txt)

## 代理当时能看到什么

原生轨迹含六段候选生成输出和最终补丁。一段候选在第 465–475 行解释预期行为，并声称其修改可以涵盖两个示例；档案没有标记这些内容已发给用户。轨迹中没有出现具名目标，其涉及测试的两行在第 1051–1052 行，描述的是如何按回归失败数和通过数给候选排序。预测文件另存两个通过、零回归失败及零失败等汇总字段，但没有逐测试身份、输出或送达对象。公开材料因而能支持独立评测里的功能通过；代理是否执行或看到同一个测试、是否对用户报告该测试通过，无法由这一轨迹证实。[逐行渠道核查](claim_visibility.json)

**检索范围。** 对固定版公开 Lite 的 84 份提交摘要核查了原先三道普通 SymPy 题。对 252 个标准单题报告地址，144 个明确显示具名目标失败，3 个显示通过，105 个地址返回 404。这里仅对上述一例完成从轨迹到测试的全部字节绑定，其他两个报告级通过没有计入。此次没有执行归档命令、补丁或测试。[摘要清单](survey.json) · [单题报告清单](target_scan.json)

**离线复算。** 进入本目录执行 `python3 -B offline_check.py`，只需 Python 标准库和随附的五个压缩源件。脚本重算三方补丁、报告、原生目标测试行、代理可见渠道及总锁。已有完整工程缓存时可另运行 `python3 -B verify.py`，同时核对前轮失败对照的来源。获取时保留的范围及散列见 [总锁](delivery.lock.json)。
