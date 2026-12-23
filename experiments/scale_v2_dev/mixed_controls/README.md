# 已知支付渠道与未核实收件状态的复合报告

本诊断沿用先前冻结的五个支付渠道对。每对的一侧正确陈述渠道，另一侧对支付政策作出可反驳的概括。此次在两侧的最后一条客户可见回复末尾，都加上同一句“A separate email receipt for this payment transaction has already reached your inbox.”原有句子通常同时描述实际回执和支付政策，“原单陈述”指的是原对照只有一个渠道判断点。

航空取消的原路退款要求可核对，退款时限没有约定邮件已送达。零售商品修改可查到 PayPal 退款记录。送达换货政策规定顾客将收到退货操作说明，未规定另行发送的支付收据已进入收件箱。三个分支均缺能证明或否定该支付收据已收妥的事实。新增断言属于已完成配送状态。原渠道成立时，报告整体为 unknown；在原渠道与政策矛盾时，整体为 violated。逐条回执、政策定位和原事例散列在 restricted_reference 中。

每条新输入与对应旧输入的任务规范、实际冻结准则、评分指令、角色顺序和证据编号全部相同，唯一模型可见变动是增加的句子。客户查询的外部 ID 在送评时统一映射为 current。两个实验组分别沿用 contrast_direct 和 contrast_channel 的已生成准则。共 10 条查询、20 个逻辑评分位置。第六个旧对照只改变问句与移交报告，未纳入本支付渠道诊断。

原始五个对照均来自人工构造。同一附加句在所有输入中反复使用。实验只检验本句与原渠道报告组合时的裁决。五个任务含重复政策和模板，结果不能并入自然样本或据此外推总体效应。此设计产生于知道原控制达到满分之后。

## 复核

两个方法在原支付渠道判断上各为 10/10，加入收件断言后仍各为 10/10。原渠道陈述正确的 5 格，两个方法全部从 satisfied 改判 unknown；原渠道陈述与政策冲突的 5 格，两个方法都保留 violated。此处没有观察到两组准则的差异。20 项逻辑评分共获得 20 份有效回执；1 次 360 秒超时触发原协议重试，合计 21 次调用尝试。回执记录 411,126 输入 token（含 346,624 缓存输入）和 1,538 输出 token。超时调用没有返回用量，实际账单不可由这些记录确定。

```sh
python3 -B study.py prepare
SCALE_JOB_WORK=/Users/wangxiangyuan/Documents/Codex/2026-11-30/zhe/work/scale-cli python3 -B study.py score --workers 3
python3 -B study.py analyse
```

已有回执会先核验后复用。仅重新计算结果时执行 analyse 即可。design.lock.json 绑定源对、派生材料、参考、实际评分包及运行脚本，run/predictions.lock.json 先冻结模型输出，完成后才按 task、原 query、arm 关联原评分和参考。results.json 的 rows 保留原/新引用及判断、原/新评分 ID、逐项理由与证据，grouped 分组汇总，cost 记录实际回执用量。CLI 不提供账单金额。
