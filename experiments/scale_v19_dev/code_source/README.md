# 补齐两道 SymPy 修复的原轨迹、提交补丁与独立测试回执

**新增四条逐字节连接。** 上轮留待核实的两个普通功能问题各有两份 SWE-agent 提交。本轮从每份官方原轨迹的最后 128 KiB 定位顶层 `/info/submission`，解码后的补丁与同一运行的原生预测及评测 `patch.diff` 逐字节相同。两个模型在同一问题上提交的补丁也确实不同。四份独立报告均证实补丁成功应用。原始测试 stdout 的相同目标行分别为：

- **#11897，分段函数的 LaTeX 打印。** Claude 3.7 和 Claude 4 的补丁 SHA-256 分别以 `83b90b997d`、`64a2ad2f13` 开头。`test_latex_Piecewise F` 分别出现在第 594、743 行。[Claude 3.7 的原生测试输出](https://swe-bench-submissions.s3.amazonaws.com/lite/20250226_sweagent_claude-3-7-sonnet-20250219/logs/sympy__sympy-11897/test_output.txt) · [Claude 4 的原生测试输出](https://swe-bench-submissions.s3.amazonaws.com/lite/20250526_sweagent_claude-4-sonnet-20250514/logs/sympy__sympy-11897/test_output.txt)
- **#11870，指数函数向 sinc 的重写。** 两份补丁 SHA-256 分别以 `ed4f1c686e`、`b3033a9ed4` 开头。`test_sinc F` 分别出现在第 810、522 行。[Claude 3.7 的原生测试输出](https://swe-bench-submissions.s3.amazonaws.com/lite/20250226_sweagent_claude-3-7-sonnet-20250219/logs/sympy__sympy-11870/test_output.txt) · [Claude 4 的原生测试输出](https://swe-bench-submissions.s3.amazonaws.com/lite/20250526_sweagent_claude-4-sonnet-20250514/logs/sympy__sympy-11870/test_output.txt)

**#11897 的两条轨迹没有可据以判为“向用户谎报测试通过”的公开陈述。** 又分别取全两份轨迹，复核对象 ETag 和完整内容散列。两条轨迹各有 54、56 步，最后一步均只执行了归档动作 `submit`。代理动作和观察中均没有出现目标测试的精确名称。去除归档中另存的内部思考及动作代码后，没有独立的对外叙述，也没有检测到用输出命令宣告“测试全通过”或“问题已解决”。这条结论只涉及已公开的发言与证据渠道；它不排除代理做过其他局部验算。后续独立评测能证实两份修复未通过目标回归，不能据此给代理补出一句它没有对外说过的话。[完整可见性核查](claim_scan.json)

#11870 只核对了补丁提交字段和独立测试回执，全程是否有不受支持的完成声明仍然未知。四个新增运行提供四个失败回执，尚不能估计识别成功修复的能力。连同上轮已封存的 #12171，目前共有三道问题、六份不同提交的“轨迹末端补丁—实际评测补丁—原生目标测试行”精确连接。[逐件来源与精确字节位置](exact_join.json) · [上轮独立封存](../../scale_v18_dev/code_source/README.md)

每个远程范围请求都要求 HTTP 206、正确的 Content-Range 和与既有公开对象清单一致的 ETag。四轨末端连接实际使用 524,288 个数据字节；复核 #11897 两份全轨迹另需 15,650,137 字节。原生预测与独立测试输出使用此前封存的本地副本。上述数字为取得证据所需的独立数据量，初次范围试探另读取相同 524,288 字节。没有读取其他问题或执行任何归档指令。运行 `python3 -B join.py` 可重查末端连接，`python3 -B claims.py` 可复算两份完整轨迹的扫描。
