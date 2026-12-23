# 复合命令读回与实际换选

这次事后开发检验修复了 v56 已经发现的两条正例。分别是日历 S3 的原生日历头回读（位置 22→23，d69e51a8→8a12c02f），以及 PDF 摘要 S1 的分类段落回读（位置 68→69，95f43971→ce5f81e3）。二者均在同一份 60,000 字节上限的 Support 投影内。程序精确绑定字面目标路径、调用 ID、匹配的非错误回执和保留首行摘要。日历只证明文件头出现，PDF 只证明该段落被读取。此处未使用原始长日志，也没有打开 Query、模型判断或参考标签。

4 题 × 4 条 Support、共 24 个两两组合全部复算。新增见证覆盖 2 题、2 条 Support。强覆盖基线本来就选中了这两条：日历 S2/S3，PDF 摘要 S1/S4。聊天串合并和 BibTeX 均沿用 S1/S2。严格规则和预先定好的同覆盖集合放宽规则均为 **0/4 换选**。将命令拼写细分为新类别会夸大覆盖增益，本轮只给“读到目标内容”一个证据类别。

可供严格选择的并列组合（含基线）逐题为日历 1、聊天串合并 2、BibTeX 1、PDF 摘要 1。只固定覆盖集合时分别有 3、2、1、1 对。所有 4 题的基线对都已覆盖该题全部候选可提供的此类证据。日历 S1 通过带自定义函数、循环和多次读盘的 Python 程序报告事件数，超出本次可静态绑定的语义；未把程序自述的计数视作独立终态。

这批数据支持“能恢复部分证据”的结论。下一步若继续研究换选效果，宜先在独立的新任务上冻结同样的角色和证据定义，统计基线未选中的 Support 是否独有可核验分支，以及是否有保持基线覆盖的替代对；如果这种机会没有出现，直接报告来源分母即可。

## 复算

从当前目录运行以下命令。后一个命令仅接受 v56 同一份 Support 投影及其原散列。

```sh
python3 -B -m unittest -q test_recover
python3 -B recover.py --support /tmp/autorubric-v56-wildclaw/support_mixed.json --output results.json
```

[冻结规则](protocol.json) · [每题六对与原生凭证](results.json) · [v56 诊断](/Users/wangxiangyuan/Desktop/autorubric/experiments/scale_v56_dev/wildclaw_projection/selector_diagnostics.json)
