# 复现说明

## 只核对数值

在本目录使用 Python 3.11 或更高版本。只依赖标准库，不需要原始对话、模型权重或网络。不要启用 `-O`，校验使用 Python 断言。

```sh
python3 -B -m unittest -v test_analysis
python3 -B recheck.py
```

前者检查混淆矩阵、AUROC 并列项、精确配对检验、Holm 校正、按族拟合阈值、缺失支持和回归判据。后者从逐题表重算主结果、换选项结果及阈值诊断，检查支持覆盖和按族抽样区间。复算验证统计流程，无法替代原始证据核查。

## 从原始数据复跑

以下命令针对新的本地目录副本。使用 Apple Silicon 上的 macOS，MLX 环境用 Python 3.13.4，测试环境为 3.11.3 和 3.9.6。原始轨迹、对话、模型、补丁、测试日志和复核页面只保存在 Git 忽略的本机目录。若本机已有缓存，推理和测试会跳过完成的作业。更换输入、提示、模型或测试条件时在独立副本中重建，不沿用原缓存。

1. 依照[上游实验说明](../trajectories_v1_20261214/README.md)准备 trajectories-v1、逐条索引、盲评文本和客服及网页验收表。按[参考构建记录](../reference_contrast_20261214/)准备代码任务的官方参考、网页模板及客服动作表。上游全部原始文件保留在各自的 `private/`。本轮不需要上轮的模型投票。
2. 按 `plan.csv` 中的同题五加五支持及留出角色构造输入。核对本地生成的计划与提交版相同。模型版本固定在 `get_model.py`，下载的文件与 `model.json` 中的摘要逐一匹配。下列命令在本目录执行。

```sh
mkdir -p private/build
chmod 700 private
python3 -B prepare.py
git diff --exit-code -- plan.csv
python3.13 -m venv private/env
private/env/bin/python -m pip install -r requirements-mlx.txt
python3 -B get_model.py
private/env/bin/python -Bu counterbalance.py
```

`counterbalance.py` 同时计算原 Yes/No 主判定和两种 A/B 排列。使用同一题内的相同前缀缓存，每次分支后退回原始长度。若已有 `infer.py` 的主判定则重算核对，不覆盖旧票。首轮已有的 56 份主判定按此路径重放。运行耗时和缓存标记会改变逐文件摘要，复跑时应优先比较输入摘要、准则内容、分差和决定。不同硬件或计算库可能产生数值差异。

3. 代码验收可与模型判分同时进行。下面使用完整历史中的各题固定提交。本次抓取 Django main 的头提交为 `56b3b1bf02099ec86c6a4ef7ed17dd674689cedd`，实际构建使用每行 `base`。测试通过 macOS 沙箱运行，无法建立限制时停止。不要在未隔离环境里直接执行归档中的命令或补丁。

```sh
git clone --bare --single-branch --branch main https://github.com/django/django.git private/build/django.git
python3.11 -m venv private/dj
private/dj/bin/python -m pip install -r requirements-tests.txt
python3.9 -m venv private/dj39
private/dj39/bin/python -m pip install -r requirements-retry.txt
python3 -Bu django_eval.py
python3 -Bu retry_tests.py
python3 -Bu resolve_names.py
python3 -Bu support_tests.py
```

每个版本都由 Git 归档生成，统一禁用版本号的 Git 时间查询，使用 SQLite、单进程、85 秒上限。先应用官方测试补丁，再按相同目标测试原版、官方修复和候选修复。候选只取 `django/**`，避免改写验收测试。空补丁继承已复现的原版失败。非空补丁若没有可应用的实现改动，按实际应用及测试结果处理。

原版至少复现一个失败，所有目标都有可识别结果，官方修复须通过全部目标。候选若仍有目标失败则未通过。若目标全通过，另核对抽中的 PASS_TO_PASS 对照。按名称散列稳定选至多 20 条可定位方法，按模块运行时还会命中其他条目，仅保留原版与修复均通过的控制项。目标或必要对照缺失时不判通过。没有可用控制项的题只能依据目标测试判定。

`django.csv` 是第一轮。仅对未解决且未遮罩的题用另一 Python 环境及解析后的测试名重试，得到 `django_second.csv`。针对仍不可判且方法名重复的测试，在 3.11 上修正调用后重试，得到 `django_final.csv`。各阶段只补全缺失判定，不改已有通过或失败。支持补丁使用同题验收环境和对照，按题复用相同非空补丁的结果。已核验对照的任务中，空补丁直接沿用原版失败。支持标签仅供事后分析。

4. 等模型和测试全部完成后汇总。中间可用 `python3 -Bu report.py --watch` 查看临时结果。它每分钟刷新一次，主判定和对调选项都齐备且有代码标签表后自动退出。命令行最终复算如下。

```sh
python3 -B report.py
python3 -B diagnose.py
python3 -B selection_check.py
python3 -B audit.py
python3 -B review.py
python3 -B recheck.py
```

`audit.py` 检查发布包散列、入选的每个作业内容、角色及模型、每题九条独立支持、输入字段、判定方向及代码对照。`hashes.csv` 用于本机取证。`review.py` 在 `private/review.html` 生成含对话的离线页面，供授权复核者查看。

## 表格约定

- `direct` 为直接判断，`A` 为五模型各一次，`B` 为单模型五次。`target=1` 表示留出执行通过参考检查，方法列为评委预测。逐题 `reference` 字段是验收原因或规则名。`strict` 按各域独立定义。主表的分差是 Yes 减 No 的 logit。
- `scores.csv` 的 `tp/tn/fp/fn` 分别表示正确放行、正确拒绝、漏判失败、误罚成功。比率为百分数，空白表示该项分母为零。平均词元为逻辑输入长度，生成准则的成本含输入和输出，未扣除前缀缓存。
- `differences.csv` 按 a 减 b 报告，`wins/losses` 表示仅前者或仅后者判对。差值和区间均为百分点。主分析对三域两种准则各自与直接组的六个检验作 Holm 校正，其他行不混入这六个比较。
- `counter_*` 是更换问法并对调选项的诊断，该表沿用原始输入成本字段，只用其判定和分差做比较。`calibrated_*` 利用其他族的标签校准阈值，阈值详见 `thresholds.csv`，不含首批 16 题。
- `selection_by_task.csv` 的 A/B 只表示支持中是否同时出现通过与失败。`sensitivity.csv` 中 all、strict、all_known 比较覆盖，accuracy 比较评分准确率。按族区间每次以族为单位有放回抽样同样多的族，保留族内全部任务，按题重新计算差值。族数少或分歧极少时区间不稳定。
