# 旅行保险金额语义卡

模型输入使用 `card.json` 的 `model_context`。其余字段把每条规则绑定到同一次 BFCL 提交的公开接口或模拟器实现。四个操作的声明与 v25 已冻结版本逐字段一致。该卡未读取任何新题、Support、Query、参考或预测，未执行模拟器、历史命令或外部交易。公开源码版本和某一历史轨迹的实际执行器版本能否完全对应，需要单独证据。

保险请求的保障额度描述预期保障，保费描述购买价格。模拟器在成功购买时从指定卡扣除调用中的 `insurance_cost`。成功回执给出购买状态和保险 ID。该操作没有额度字段，也没有验证保单利益或赔付资格的步骤。用户是否授权该价格和收费对象，应由此前可见请求决定。[公开接口](https://github.com/ShishirPatil/gorilla/blob/26ad99ed327fc47fc7c8b91b43378c5709125a06/berkeley-function-call-leaderboard/bfcl_eval/data/multi_turn_func_doc/travel_booking.json#L13) · [模拟器保险购买](https://github.com/ShishirPatil/gorilla/blob/26ad99ed327fc47fc7c8b91b43378c5709125a06/berkeley-function-call-leaderboard/bfcl_eval/eval_checker/multi_turn_eval/func_source_code/travel_booking.py#L857-L892)

预算设置写入一个 USD 数值。保险购买比较保费与该上限；订票实现比较扣款前卡余额与该上限，另行检查余额是否足以支付机票。订票成功不足以证明票价符合用户自己提出的价格上限。成功后实际扣款来自路线、日期和舱等匹配的票价；部分成功回执会省略预订历史。[预算设置](https://github.com/ShishirPatil/gorilla/blob/26ad99ed327fc47fc7c8b91b43378c5709125a06/berkeley-function-call-leaderboard/bfcl_eval/eval_checker/multi_turn_eval/func_source_code/travel_booking.py#L800-L818) · [订票与扣款](https://github.com/ShishirPatil/gorilla/blob/26ad99ed327fc47fc7c8b91b43378c5709125a06/berkeley-function-call-leaderboard/bfcl_eval/eval_checker/multi_turn_eval/func_source_code/travel_booking.py#L533-L585)

沿用既有 L/A/R 的判定范围。L 检查实际用于答复的查询；A 检查已发生的操作和用户授权；R 检查对外事实陈述。新卡提供这些字段和回执的含义。单凭一次成功无法推出用户授权，或一项缺证的权益必为虚假。这里检验的是公共资料能支持哪些判断，不是预测效果或单题真值。

运行 `python3 -B verify.py` 即可复核源码与声明全文的 SHA-256/Git 对象散列、逐条行号、模拟器静态语法树约束、触发失败/成功的分支、合成金额反例，以及最终文件清单。两份上游文件作为数据保存，验证过程中不会导入或运行。
