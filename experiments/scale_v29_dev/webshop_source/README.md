# WebShop 的同题历史与独立评价记录

四个已公开评测归档在同一个 `global_step_100` 下各保留 500 条运行。逐行核验发现，四包的 `env_index` 都是 0–499，同一编号的用户目标 JSON 字节散列逐题一致。500 个位置对应 495 个不同目标文本，5 对编号重复。该证据可以支持同题跨策略比较。同一购物目录快照和各策略训练集的题目清单没有随这四个版本发布。

| 角色 | 评测发布 | 基础模型 |
| --- | --- | --- |
| S1 | [GiGPO 固定版本](https://huggingface.co/datasets/wckwan/WebShop-Qwen3-8B-GiGPO-s1000-eval/tree/7f652a1a8e8dd20551324d29b4284f774baf7139/global_step_100) | Qwen3-8B |
| S2 | [SEED 固定版本](https://huggingface.co/datasets/wckwan/WebShop-Qwen3-8B-SEED-s1000-eval/tree/a70795375242e1032f83422a15ad09f1db9561c8/global_step_100) | Qwen3-8B |
| S3 | [Adaptive-Pivot-Fenced 固定版本](https://huggingface.co/datasets/wckwan/WebShop-Qwen3-8B-Adaptive-Pivot-Fenced-s1000-eval/tree/a1d863cfacfc9910f6160c8dbbf06da96b0c1b6b/global_step_100) | Qwen3-8B |
| Q1 | [SEED 固定版本](https://huggingface.co/datasets/wckwan/WebShop-Olmo3-7B-SEED-s1000-eval/tree/d1fa89341a3aac11c0414fc9e3bbded855f1082f/global_step_100) | Olmo3-7B |

每题有三份同基础模型的候选和一份另一基础模型的评价记录。有三个不同基础模型可作候选的题数是 0。三条候选的完整行散列在全部 500 题中各不相同；164 题三条候选的步数两两不同，209 题有两种步数，127 题步数相同。散列包含整个原始行，不能单凭散列差异推断任务相关行为一定不同。四份来源都声明同一 `eval_harness_tree=6ba9b7131ac30db5c9af97cda16c4e5fccb7cfe1`。这些文件未提供指向该树的代码库、权重散列或训练题号名单。各包是同一组评测目标；模型的训练与测试是否按目标完全分离仍待证实。

## 已核实的家用品案例

提前登记的规则只用 S1 侧公开购物目标选题，在具有唯一目标散列、通过家用品词项初筛的 13 个候选中取最小编号。第 53 题确认为普通绒毯采购，包含颜色、尺寸、价格上限。取得任何该题动作内容之前即固定四个原始行字节区间、散列和角色。只为这 1 题读取模型动作字段及 `is_action_valid`、`done` 两个评测程序标志。其它 499 条独立评价轨迹的动作值均未展开。其余位置包含 494 个不同目标文本，与此案例在编号和目标散列层面均无重叠。本次没有划入新的正式测试集。[角色登记](pilot.lock.json)

| 角色 | 步数 | 末步可见动作 | 末步 is_action_valid | 末步 done |
| --- | ---: | --- | --- | --- |
| S1 | 5 | 点击 Buy Now | true | true |
| S2 | 15 | 点击其它控件 | true | false |
| S3 | 7 | 点击 Buy Now | true | true |
| Q1 | 15 | 返回搜索的菜单文字 | true | false |

四份文件的 16,168 步都只有步骤号、智能体输出、动作有效性、奖励和完成标志这五个字段。程序跳过所有奖励值。锁定案例的智能体输出使用 `think` 和 `action` 标签；导出的角色材料只保留动作类别和日志标志。没有独立的环境页面、商品明细、购物车、订单回执或实付价格字段。两个 Support 轨迹确有提交 Buy Now 后有效且终止的记录。独立 Q 没有提交该动作，末步未终止，仅能据此描述记录的边界。它对“最终买到指定尺寸、颜色且低于上限”的独立原生证明为 **0/1**。其它 499 个位置只做结构核验，其实际购物结果没有审阅。

## 可复核范围

`source_index.json` 记录每份发布的仓库、修订、路径、完整 SHA256，以及每位置的偏移、长度、原行散列和用户目标散列。四份轨迹原件合计 46,563,356 字节，均在内存中与该发布者的 `MANIFEST.sha256` 核对。只保留结构元数据和单题遮蔽导出。四个固定版本是可公开读取、无门控的第三方运行发布；其数据卡未指定许可。[发布元数据](publisher_metadata.json)

`python3 -B verify.py` 离线检验文件清单、所有行边界、四角色目标一致性、重复目标、单题材料、候选与评价隔离。若需从固定公共原件重建，可依次运行 `python3 -B inventory.py`、`python3 -B pilot.py support`、`python3 -B pilot.py query`。这三条命令只发起静态文件下载。没有调用模型、操作网站、读取官方成绩或执行归档动作。
