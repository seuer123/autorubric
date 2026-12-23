# 多轨迹准则生成开发试验

研究问题、拟定的正式成功标准和数据隔离要求见[研究目标与正式试验条件](研究目标与正式试验条件.md)。本目录为开发材料。三个领域各 10 个新任务，共 110 条生成候选、50 条独立评价执行。单题选择两条历史执行后写出一套准则，再将准则用于同题的其他执行。

| 数据 | 每题候选及评价执行 | 独立参考 | 可复查材料 |
| --- | --- | --- | --- |
| 工具调用 | 4 选 2，2 条评价 | 政策与可见事实、独立模型盲读、局部字段断言 | [τ-bench 样本说明](tool/README.md) |
| 代码修复 | 4 选 2，2 条评价 | 对应精确提交补丁的官方功能测试报告 | [SWE-bench 样本说明](coding/README.md) |
| 网页操作 | 3 选 2，1 条评价 | WebArena 轨迹的外部成功与副作用标注 | [AgentRewardBench 样本说明](web/README.md) |

## 四种方法

所有组使用相同的任务规范、生成器、评分器和输入投影，并明确标记过长事件中的省略。随机与覆盖两组使用通用强提示。互补选样组优先选择呈现不同证据情形的一对执行，例如发生写操作时的确认上下文、遇错后的完成声明。对这同一对轨迹，分别应用通用强提示和强调对象、时点、反证与弃判边界的提示。详见 [development_protocol.json](development_protocol.json)、[选择器](select_pairs.py)和[实际生成、评分提示](run_study.py)。

相同内容的请求只实际运行一次。各方法的统计位置均保留，相同的实际调用也按方法计入假想单独执行的成本。模型以本机登录的 Codex 会话运行，模型参数为 gpt-6.2-astra、medium。成本记录含模型报告的 token 和失败尝试。原始作业未统一硬性限制实际 token 数。

## 冻结与复算

每域的 `runs/<domain>/selection/` 保存逐题候选与实际选择。`generation.lock.json` 绑定生成输入、冻结准则和执行脚本，`predictions.lock.json` 绑定准则锁、评价输入、原始回答和预测。工具评分材料原先缺少任务目标字段，进入评分前由 [score_adapter.py](tool/score_adapter.py) 从该题四个已冻结的生成输入中核对并补回。改动来源、散列和输出之间的关系记录在 `runs/tool/scoring_adapter_manifest.json`、`prediction_provenance.json`。

领域子目录的 `analytical_rows.json` 使用共同键 domain、task、query、endpoint、arm。复算入口先验证全部锁和域内行数，再重新对齐原始预测。每道任务对主指标贡献相同权重，零分母的任务数单列。区间为以有效任务为单位的配对重抽样。参考未知和弃判分别统计。

在本目录运行以下命令可离线重建统计与中文报告。需要固定的本地实验文件和 Python 3 标准库。第二次盲读是另一独立会话的模型裁决，主参考在评价前已经固定。

```sh
python3 -B -m unittest -q test_paired_analysis.py
python3 -B summarize_development.py --with-second-reading
python3 -B render_report.py runs/development_with_reference_recheck.json /tmp/多轨迹开发试验.html
```

重新进行在线模型实验与离线复算的成本不同。生成入口是 `run_study.py <domain> generation`。代码和网页的评分入口是 `run_study.py <domain> score`，工具域使用 `tool/score_adapter.py`。开发作业已按内容寻址，原始回答、逐尝试用量和错误保存在各自 `runs/<domain>/` 内。
