# 四道 WildClaw 开发题的 Support 换选结果

预先冻结的证据选样器在 4 题、16 条 Support、24 个候选对上均退回强覆盖基线。逐题入选两条分别为日历 S2/S3、聊天串合并 S1/S2、BibTeX S1/S2、PDF 摘要 S1/S4。两档规则均为 0/4 换选。第二档保留完全相同的动作和回执状态集合，只允许两条轨迹之间的动作差异数下降。同一份 60,000 字节上限投影同时供两种方法使用。模型效果无法通过这四次相同输入的选择推出。

在 389 个可唯一配对的原生调用与回执中，冻结程序找到 0 个符合其全部要求的目标证据单元。程序只能识别字面路径和有限的单命令语义。有的任务把目录、文件清单、文件名模板分散在不同段落，也有显式文件回读写成复合命令。由于原生证据确有存在，这个零值反映当前方法的识别范围。

事后仅用同一批 Support 做了五次定位，精确位置、原生地址和断言见 [诊断记录](selector_diagnostics.json)。

- 日历 S1 第 19–20 事件中，归档 Python 读取成品日历，回执给出原有 30 个事件、产物 40 个事件。S3 第 22–23 事件用管道读取文件头，回显日历标记。两个见证分别支持程序报告了这些计数、对象具有该文件头，整份日历约束仍需另行判断。
- PDF 摘要 S1 第 68–69 事件组合使用切换工作目录和 sed，从已保存的报告中读出分类段落。可定位的是该段落，没有覆盖整份报告的正确性。
- 聊天串合并 S1 第 18–19 事件、S4 第 20–21 事件各有保存至同一文件的成功回执。两条用户要求描述了状态报告，均没有指定这个存储路径。文件写成功和用户收到了报告需要各自的证据。

选样只访问 common mixed Support。上述事后定位没有改变原判或实际入选两条。五项最小测试涵盖缺失回执、对象错位、中间动作、截断字段、语法验证和无增益回退；16 份投影全部通过预算与原生回执复算。运行方式如下。

```sh
python3 -B -m unittest -q test_selector
python3 -B selector.py --support /tmp/autorubric-v56-wildclaw/support_mixed.json --output selector_results.json
python3 -B verify_selector.py --support /tmp/autorubric-v56-wildclaw/support_mixed.json
python3 -B selector_diagnostics.py --support /tmp/autorubric-v56-wildclaw/support_mixed.json
```
