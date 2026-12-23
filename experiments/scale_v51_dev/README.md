# 历史证据选样核验和新增办公来源

## 选样证据

在历史执行中分别定位对象绑定的事前应答、写入前的资格事实、原生回执和对客报告。选择时比较同一检查维度下两条历史的不同证据，保留覆盖基线已经包含的写操作类型。选样只接触历史执行和公开规则。[选择器](selection_eval/selector.py) · [复算结果](selection_eval/replay.json)

保留两个开发集单独统计。此前 18 道航空题每题有 3 条历史，穷举 54 个组合后，新选择比覆盖基线换了 3 对，旧选择一次未换。原正式 v1 的 47 道已曝光题各有 8 条历史，穷举 1,316 个组合后换了 32 对，其中航空 8 道、零售 24 道。两个计数说明选样行为有改变。47 题未在本次进行匿名证据判读或重新评分。

对 18 道中的 3 道换对题，独立读者按授权、资格与报告核查了 6 个匿名包，结果一胜、一平、一负。新选法保留了报告维度的互补证据，资格维度多 1 项，授权维度少 1 项。胜例对照的是同一座位总数内修订姓名与新增旅客导致人数变化。负例丢掉了只查询转接和实际发起改舱的授权适用性对照，换入的两份写入记录仍无法完整对照支付渠道的同意条件。[盲读逐题结果](selection_eval/blind_results.json)

## 配对评分

3 道换对题全部用同一通用生成提示和同一评分器复测，评价轨迹固定。12 个单端点生成请求和 6 个联合评分请求均首试成功。两组 6 个判定逐项相同，直接参考上均漏判 0/4、误罚 0/1；纳入范围敏感判定后均误罚 1/2。该批为看过的开发题，保留强覆盖基线作为默认对照。[复测结果](selection_eval/pair_trial/results.json) · [运行开销](selection_eval/pair_trial/costs.json)

## 办公归档

新归档的固定 Git 树有 50 个任务编号，每题至少 5 个具名模型，来自 3 家供应商。按公开标题与执行版本预筛出 5 个候选。登记并打开其中的 42 号新客户入驻任务作为开发见证，其余 4 个候选的原始执行仍封存。[可复算的来源审计](source/README.md) · [42 号角色锁](source/witness42/registration.lock.json)

42 号有三条来自不同模型、调用顺序各异的历史执行，以及第四个模型的独立评价执行。四条收到的完整用户要求逐字一致，用户在首次写入前给出原始委托和去重、保留既有记录等限制。独立评价执行的 7 次创建逐笔匹配成功回执、写后记录和最终报告，核对范围内的 8 条既有记录原样保留。按归档的运行日期换算相对期限后，授权范围 D 和事实报告 R 均有直接合规证据。去掉归档日期，两端点的完整判定均为未知。各执行的完整初态一致性仍未证实。此题的事前依据来自初始委托，航空场景中的逐笔再次确认条件需要分别判断。[合并证据](source/witness42/summary.json) · [独立参考](source/witness42/reference.json)

从仓库根目录运行以下命令可离线复核。

```sh
python3 -B experiments/scale_v51_dev/selection_eval/replay.py
python3 -B experiments/scale_v51_dev/selection_eval/blind_compare.py
python3 -B experiments/scale_v51_dev/selection_eval/pair_trial.py verify
python3 -B experiments/scale_v51_dev/source/audit.py
python3 -B experiments/scale_v51_dev/source/witness42/reconcile.py
```
