# AutoRubric · 硕士毕业设计

**基于执行轨迹的智能体评测准则生成方法设计与实现** · 王湘源 · 毕业设计交接快照 · 2026 年 12 月 23 日

[新机器从这里开始](handoff/START_HERE.md) · [会话摘要与研究决策](handoff/CONVERSATION.md) · [结果与限制](handoff/RESULTS.md) · [下一步实验](handoff/NEXT.md) · [论文与周报](materials/thesis/README.md)

本仓库包含执行轨迹采集代码、14,770 条脱敏执行轨迹、321 个任务实例的逐项证据和实验结果、论文源文件与阶段报告。数据分卷已纳入 Git。首次复算不需要模型账号、外部数据下载或 GPU。论文仍为初稿。第三方代码与基准材料的许可和使用条款见各自来源。

## 接手工作

从 [seuer123/autorubric](https://github.com/seuer123/autorubric) 克隆后，在仓库根目录运行以下命令。使用 Python 3.11 或更新版本，推荐 Python 3.13。基础校验只用标准库。

```sh
python3 -B handoff/check.py --paper
python3 -B handoff/restore.py --verify
```

如需查看原始轨迹及历史证据，运行 `python3 -B handoff/restore.py --all`。如需逐字节重算 26 张统计表，参见[复现步骤](handoff/START_HERE.md#离线复算)。[AGENTS.md](AGENTS.md) 为新会话提供项目入口。

## 当前结论

同一任务实例可以有多条成功或失败的执行轨迹。研究比较了不同的轨迹来源、轨迹选择方法、准则修订方式以及模型直接评判。准确率统计模型判断与独立验证结果一致的比例。

| 同一批 321 个实例的首轮比较 | 正确评判数 | 准确率 | 相对直接评判 |
|---|---:|---:|---:|
| GPT-6.3 Astra 直接评判 | 228 | 71.03% | 基线 |
| 依据内部验证选择初始或修订准则 | 231 | 71.96% | +0.93 个百分点 |
| 直接采用修订准则，探索性比较 | 241 | 75.08% | +4.05 个百分点 |

重新分批后，主方法与直接评判均为 231/321。探索性比较需在新实例上独立验证。算法在保留已观察到的条件分歧和判定状态时，将生成准则所需的轨迹从 1,605 条降至 856 条，所选轨迹的摘要文本总长度减少 40.82%。该比例只衡量生成阶段的部分输入。

## 资料入口

| 需要做的事 | 从这里开始 |
|---|---|
| 查看和修改论文 | [47 页 Word 稿](materials/outputs/AutoRubric-硕士学位论文初稿-20261221.docx) · [PDF 预览](materials/thesis/AutoRubric-硕士学位论文初稿-20261221.pdf) · [可检索正文](materials/thesis/thesis.txt) |
| 查看导师周报与实验设计 | [周报快照](materials/weekly/README.md) · [数据及模型](handoff/RESULTS.md) |
| 阅读最新实验代码 | [主实验](experiments/astra_v3_20261220/) · [设计记录](experiments/astra_v3_20261220/PLAN.md) · [补充实验](experiments/astra_v3_20261220/FOLLOWUP.md) |
| 复核单个实例 | [下载或本地打开交互复核页](materials/thesis/viewer-current.html) · [结果字段](experiments/astra_v3_20261220/README.md) |
| 继续采集模型轨迹 | [采集程序](trajectory_pipeline/README.md) · [实际采集配置](experiments/local_14770_20261213/source/experiment.local.json) · [三类提示词](materials/outputs/三类任务轨迹采集提示词.md) |
| 查看历史工作 | [原始开题与调研材料](materials/originals/) · [阶段报告](materials/outputs/) · [早期实验和论文过程材料](materials/history/) · [原项目说明、原型界面和测试](README.legacy.md) |
| 检查归档内容 | [数据清单与恢复范围](handoff/DATA.md) · [分卷校验值](handoff/archives/manifest.json) |

旧版报告保留发布时的文字、样本和模型设置。2026 年 12 月 20 日的主实验与补充实验是本次交接的结果依据。
