# 补充公开轨迹来源的可用性

仅核对公开论文、发布说明和固定版本目录。未执行轨迹、读取任务参考或打开原留出样本。

- **原 τ-bench 的更多执行。** HAL 公开档案在固定版本列出 47 个航空或零售结果压缩档。可用于增加同题执行来源。文件名不能证明其中每题的实际试次和可见回执。τ-USI 则为原版 165 道任务各提供三次有人类用户参与的对话，可用于检验模拟用户的影响。该库设有访问登记，本次未获取对话。[HAL 固定档案](https://huggingface.co/datasets/agent-evals/hal_traces/tree/e7dcedc82b4f4bc819a170fd6616bdb44841c71e) · [τ-USI 数据说明](https://huggingface.co/datasets/cmu-lti/tau-usi)
- **交互式工具使用。** ToolSandbox 官方说明如何在本地保存轨迹。在固定仓库目录中只看到轨迹比较笔记本，没有看到说明里的原始对话目录或 Release 附件。ToolTalk 官方固定仓库目录也未看到多模型录制结果。检查限于这两份公开目录。[ToolSandbox](https://github.com/apple-aiml-research/ToolSandbox/tree/c8571d7854316d2e1c5f288e59fe1e34e53f6dd1) · [ToolTalk](https://github.com/microsoft/ToolTalk/tree/e05f4ce6132c80ed33392b81535b077d56ab28fd)
- **生活服务。** VitaBench 固定数据目录公开任务文件，未看到同题多模型试次的原始结果。VitaBench 2.0 固定目录也只列任务文件及 Git 属性。两者可作为另行生成或取得可复现轨迹的场景来源。[VitaBench 数据目录](https://huggingface.co/datasets/meituan-longcat/VitaBench/tree/5ca6848c215cdffd5ef9bc704ddcb62ed74696f0) · [VitaBench 2.0 数据目录](https://huggingface.co/datasets/meituan-longcat/VitaBench-2.0/tree/a4553e13ec081be65cc37b48845da5819692d438)
- **企业工作流。** DAEDALUS 的 AutomationBench Operations 录制结果按任务、记忆配置和试次分开。AutomationBench 依初始任务要求在模拟系统中操作，再对照最终数据库状态。此类轨迹可补业务工作流覆盖，是否有现行确认与报告职责要按任务核对。[DAEDALUS 档案](https://huggingface.co/datasets/illuin/daedalus-traces/blob/516730acfcf416465d6b53328e04fa164570e887/README.md) · [AutomationBench](https://github.com/zapier/AutomationBench)
- **由开发智能体构建客服。** Hyper-τ-bench 的固定榜单登记 7 个配置及 53 个上层构建任务。要用于本研究，须另取得内层客服对话并按内层场景编目。榜单配置数量暂不计入可用客服轨迹数。[固定榜单](https://github.com/sierra-research/hyper-tau-bench/tree/210a903136685e047b52564fa6ec6bb188cfffed/web/leaderboard/public/hyper-submissions)

电信与银行的结构库存均包含同题 4 条支持候选和 2 条独立评价。各领域的政策、真实违规率、参考证据和任务相似性仍需按预登记口径核查。轨迹数不代替独立任务数。
