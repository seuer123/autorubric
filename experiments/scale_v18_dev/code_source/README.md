# 独立目标测试回执核验：SWE-bench Lite 的三个普通数学修复

**SymPy #12171 已有同一目标测试、两条不同修复历史、各自精确对应补丁的真实执行证据。** 该题是 Mathematica 导数打印。固定版 Lite 数据集给出的目标为 `test_Derivative`，基础提交为 `ca6ef27272be31c9dc3753ede9232c39df9a75d8`。Claude 3.7 与 Claude 4 两条 SWE-agent 轨迹分别有 43、54 个步骤，轨迹末端提交的两个补丁不同（SHA-256 前缀为 64366b7a159b4159、cd1532b369d8a38f），均与对应运行目录的评测 patch.diff 逐字节相等。两份逐项报告都记录补丁成功应用，原生测试 stdout 第 345 和 341 行分别记录 `test_Derivative F`。这是**两个失败的见证**，不能用来声称存在一成功一失败的 Support 对照。[Lite 固定数据版](https://huggingface.co/datasets/princeton-nlp/SWE-bench_Lite/tree/6ec7bb89b9342f664a54a6e0a6ea6501d3437cc2) · [Claude 3.7 原始测试输出](https://swe-bench-submissions.s3.amazonaws.com/lite/20250226_sweagent_claude-3-7-sonnet-20250219/logs/sympy__sympy-12171/test_output.txt) · [Claude 4 原始测试输出](https://swe-bench-submissions.s3.amazonaws.com/lite/20250526_sweagent_claude-4-sonnet-20250514/logs/sympy__sympy-12171/test_output.txt)

**测试由独立评测程序在补丁提交后运行。** 扫描实际取得的八份代理轨迹，在可识别的测试命令及其输出中，未找到“执行该精确命名测试并有对应状态”的记录。脚本也可检测单独运行指定 pytest 节点时的单条结果摘要。它不覆盖所有自定义测试调用，而且同名工作树测试可能还没有官方新增断言。不能将独立回执当作模型先前可见的证据，也不能把它交给一个宣称只读代理原轨迹的评估组。[逐运行证据、测试名称与补丁散列](audit.json)

**其他两个预定任务保留不完整状态。** SymPy #11870、#11897 分别涉及 sinc 重写和 Piecewise 的 LaTeX 打印。对两份较新的提交，每题都已核对任务 ID、独立预测中的 model_patch 和评测 patch.diff 逐字节相同、官方回执目标状态与报告一致。其四份较大的原始轨迹没有在本次封存前取完，因此尚不能把目标日志字节绑定到亲自核验的轨迹末端。三个任务共固定四个提交、12 个运行位置：取得 8 份完整轨迹、11 份含目标状态的原生评测日志、6 份可与独立预测补丁逐字节对应的目标回执，其中 2 份再与轨迹末端补丁逐字节对应。缺件按原分母保留。[固定提交目录](https://github.com/SWE-bench/experiments/tree/40f164d5b8f1d249bf95a6df8b74b577fd8e519d/evaluation/lite) · [实际取得和未取得的文件](sources.json)

三题先按普通数学 PR 标题选定；程序确认它们不在此前 Verified 项目的冻结候选索引和代码留出名单。仅静态处理这三个案例的公开资料，没有执行归档命令、补丁、测试或调用模型。在既有缓存上运行 `PYTHONPATH=/tmp/snorkel-v15-duckdb python3 -B check.py` 可复核指纹、逐项报告及原生测试输出。
