# 论文与周报

论文题目为《基于执行轨迹的智能体评测准则生成方法设计与实现》，现有版本为论文初稿。2026 年 12 月 23 日读取了原飞书文档。论文修订版本为 43，周报修订版本为 38。以后云端可能继续更新。

| 材料 | 用途 |
|---|---|
| [Word 初稿，12 月 21 日](../outputs/AutoRubric-硕士学位论文初稿-20261221.docx) | 直接编辑的 47 页文稿，保留公式、可编辑图表和目录 |
| [PDF 快照](AutoRubric-硕士学位论文初稿-20261221.pdf) | 查看当时版式 |
| [可搜索正文](thesis.txt) 与 [结构化源文件](thesis.xml) | 便于 Codex 查找段落、表格和引用。XML 保留单元格、公式和图像相对路径 |
| [321 个实例复核界面](viewer-current.html) | 在本地浏览器打开，切换任务、历史轨迹和选择策略。图中“候选条件”和“分歧选择”等术语已统一 |
| [飞书论文](https://qcna8j4xdtyo.feishu.cn/docx/TD1gd11ISoUwSvxg7ezcXDa9nbc) | 原文档，需使用有权限的账户 |
| [周报离线快照](../weekly/README.md) · [飞书周报](https://my.feishu.cn/wiki/FirXwLNzdikZFTkyfw0c6oZNnmc?from=from_copylink) | 给导师查看的简要进展、两组轨迹设计、模型分工、结果和下周计划 |
| [10 月至 12 月初的开题材料和阶段稿](../originals/) · [输出归档](../outputs/) | 对照论证变化，避免把旧数据当作当前结论 |

## 复核与重建

在仓库根目录运行 `python3 -B handoff/check.py --paper` 可检查论文中的数字与统计表是否一致。主实验结果可离线复算。当前论文有 23 张表、5 张图、19 个公式与 20 项文献和数据来源。

如需重建这份 Word 快照，在仓库根目录建立独立环境，随后从本目录运行 Word 脚本。初稿文件不会被覆盖。

```sh
python3 -m venv .venv-paper
.venv-paper/bin/python -m pip install -r materials/thesis/build-source/requirements.txt
cd materials/thesis
../../.venv-paper/bin/python -B build-source/word.py
../../.venv-paper/bin/python -B build-source/verify_word.py
```

新文件位于 `rebuilt/AutoRubric.docx`。`math.docx` 保存现有 19 个公式的 Word 数学对象。若修改数学表达式，需同步 `thesis-formulas.json` 和 `thesis.xml`，并在安装 Pandoc 后用 `python3 -B build-source/mathcheck.py thesis` 生成新数学对象。`chart-data.json` 与 `outcome-fig.json` 是图表数据，配套图片和 SVG 位于本目录。`build-source` 含图表、复核和排版脚本。

当前校验将重建文档与已有的 PDF、目录页码和实验快照对照。它不负责将新稿渲染为 PDF。若在 Word 或飞书中另行修改，XML、图表和 PDF 不会自动更新。新机器的字体和办公软件可能改变分页。修订后须更新目录并重新导出 PDF，确认公式、图号、表号和脚注。
