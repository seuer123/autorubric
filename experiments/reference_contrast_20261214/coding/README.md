# SWE-bench Verified 参考修复与样本覆盖

[固定版本的原始数据](https://huggingface.co/datasets/princeton-nlp/SWE-bench_Verified/resolve/c104f840cc67f8b6eec6f759ebc8b2693d585d4a/data/test-00000-of-00001.parquet)与本次 500 道代码题逐题匹配。已校验文件哈希、任务标识和公开字段摘要。每题的官方修复补丁、测试补丁、基线提交及两组验收清单保存在 Git 忽略的 `../private/coding/official_reference.jsonl`。这些数据仅用于事后评估，生成规则和盲评时请隔离参考数据及其衍生索引。

`reference_index.csv` 保存逐题哈希和计数。1,000 个补丁均可用 `git apply --numstat` 静态解析。FAIL_TO_PASS 共 1,516 条，覆盖 500 题。PASS_TO_PASS 共 60,142 条，覆盖 489 题。清单为空的其余 11 题没有列出需要保持通过的测试。当前环境未运行任务仓库中的测试，也未验证补丁能否应用到指定提交。参考修复不能替代模型执行轨迹或实测成功标签。

## 配对样本是否偏向某类题目

按 `local_14770_20261213/source/results/comparison/cases.csv` 的 `paired_export` 判定同一题能否同时进入多模型和单模型重复采样两组。500 题中有 164 题配对成功。官方修复新增与删除行数之和的中位数在配对组为 8 行，未配对组为 6 行。

| 官方修复改动行数 | 配对数 / 总题数 | 配对率 |
| --- | ---: | ---: |
| 1–10 | 98 / 330 | 29.7% |
| 11–30 | 44 / 113 | 38.9% |
| 31–100 | 16 / 49 | 32.7% |
| 101 及以上 | 6 / 8 | 75.0% |

配对率随改动规模没有单调趋势。改动超过 100 行的组只有 8 题。对 164 题的比较应注明覆盖范围，不能直接推广到全量题目。`selection.csv` 同时给出按仓库、文件数及 FAIL_TO_PASS 条目数的分组统计。这些比例衡量样本覆盖，无法据此判断评判方法的优劣。

## 复算

在本目录运行 `python3 -B reference.py` 可校验现有索引、重算统计并核对结果。安装 Git 和 PyArrow（本次使用 26.0.1）后，可从固定版本的本地文件重建参考数据及统计。

```sh
python3 -B reference.py --parquet /path/to/test-00000-of-00001.parquet --write
```
