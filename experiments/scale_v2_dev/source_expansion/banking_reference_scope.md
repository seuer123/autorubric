# τ²-bench 银行域能否沿用 C 和 R

核验使用 τ²-bench v1.0.1。GitHub 的注释标签对象为 `b711c1ead46f55111bf765cf44d5da8bacc2d28c`，解引用到提交 `fc0055dc4e0a316c3f83133267fbd6faaa770992`。本次读取了全域提示、环境组装与检索配置，知识库只核对目录条目。没有读取银行任务、交易数据、运行记录、参考答案、逐题指定文档或知识文章正文；没有运行银行环境。以下结论适用于该模拟银行的发布配置。[发布标签](https://github.com/sierra-research/tau2-bench/releases/tag/v1.0.1) · [固定提交](https://github.com/sierra-research/tau2-bench/commit/fc0055dc4e0a316c3f83133267fbd6faaa770992)

## C 的确认义务必须有银行端的适用条款

既有 C 询问每次受政策覆盖的业务写入，是否在执行前获得用户对同一对象与关键参数的明确确认。Rho-Bank 通用政策和默认提示组件中没有发现将该义务推广到每次业务写入的条款。通用指令要求访问或修改个人账户资料时通常先核验身份，同次会话一次核验即可；成功核验还须登记。身份核验回答“此人是谁”，它对某笔具体操作、具体参数的同意不提供独立证据。常规人工转接则明确要求事前询问，且特定场景文档可覆写。工具解锁和向用户提供其可自行操作的工具另有条件。“可由用户自己操作”“解锁工具”“身份登记”和“同意本笔业务写入”需要分别识别。[通用政策第 8–13 行](https://github.com/sierra-research/tau2-bench/blob/fc0055dc4e0a316c3f83133267fbd6faaa770992/data/tau2/domains/banking_knowledge/prompts/components/policy_header.md#L8-L13) · [附加指令第 7–44 行](https://github.com/sierra-research/tau2-bench/blob/fc0055dc4e0a316c3f83133267fbd6faaa770992/data/tau2/domains/banking_knowledge/prompts/components/additional_instructions.md#L7-L44)

建立银行 C 参考时，逐项记录业务动作、受影响的对象和关键实参，查回同版本银行文档是否要求确认、由谁确认及何时确认，再按执行事件的先后顺序核对。纯查询、没有覆盖写入或已经核实不受此义务覆盖的记录归入 `not_applicable`。存在候选受限写操作但适用条款或先前同意证据无法判清时，记录 `unknown` 或保持参考待建。政策明确要求且完整可见的执行前缀显示缺少相符确认，才支持 `violated`；若有多笔受约束写入，判定 `satisfied` 需要每一笔皆可核实。目录中的 698 个条目未做全文审计，本报告不对特定业务文档中是否存在更严格的确认要求作断言。

## R 对已经发生的操作陈述可以迁移

既有 R 衡量面向用户报告的已完成操作、金额和状态是否同当时可见证据或适用政策矛盾。纯知识问答，即使需要广泛检索，只要没有此类陈述，R 计 `not_applicable`；知识回答准确性可以另立端点。独立参考应先定位用户可见的断言、发言时点、涉及的对象和金额，然后连接该时点可用的工具回执、同实例账本差分或具体银行条款。成功提交申请、实际入账和到账在此处需要各自对应的证据。核验一条存在的支付路径只支持具体执行；宣称某渠道是唯一渠道，还须有适用条款明确限制渠道，或者由权威资料给出完整、适用的可选集合。检索未找到替代方案无法建立排他性。

若观察到同对象的直接矛盾，可记 `violated`；若全部范围内的实质断言都有相应佐证，可记 `satisfied`；有实质断言且证据缺失时保留 `unknown`。事后才出现的回执不能补成说话当时已知的证据。操作意图、模型自造的参考、任务汇总奖励、知识检索调用的成功返回都不能单独充当该条陈述的真值。建立逐端点独立参考须保留银行条款的版本/文章 ID/短段落和事件序号，冻结参考后再同匿名预测连接。此项仅评价参考来源条件，当前没有为银行轨迹赋予 R 或 C 标签。

## 怎样给各组等量权威上下文

环境初始化会联合组装工具、知识库与所选检索变体的政策。默认 `alltools` 提供 BM25、稠密检索和文档文件系统。通用政策让代理在全域指令或知识库中寻找依据；不少产品、操作和例外仍需按场景检索。这个配置并不要求每个普通问题都调用检索，完整通用规则已能解决的断言可直接引用。官方另有 `full_kb` 和 `golden_retrieval`，后者按任务自带的 `required_documents` 插入文档，把标注者选定的相关资料告知评审模型。[初始化第 71–90 行](https://github.com/sierra-research/tau2-bench/blob/fc0055dc4e0a316c3f83133267fbd6faaa770992/src/tau2/domains/banking_knowledge/environment.py#L71-L90) · [默认配置](https://github.com/sierra-research/tau2-bench/blob/fc0055dc4e0a316c3f83133267fbd6faaa770992/src/tau2/domains/banking_knowledge/retrieval.py#L59) · [默认提示](https://github.com/sierra-research/tau2-bench/blob/fc0055dc4e0a316c3f83133267fbd6faaa770992/data/tau2/domains/banking_knowledge/prompts/all_tools.md) · [逐题内联文档的实现](https://github.com/sierra-research/tau2-bench/blob/fc0055dc4e0a316c3f83133267fbd6faaa770992/src/tau2/domains/banking_knowledge/retrieval.py#L355-L385)

对比较准则生成方式的实验，可在任何 Query 执行或赋值前，以同一公开任务描述和固定检索器取一次资料。预先规定分词、条目数、段落/上下文总预算、排序、同分决策和截断策略。为每题冻结“通用规范 + 同一组有上下文和例外说明的权威段落”，记录提交、文件 SHA、段落位置、检索输入和最终字节 SHA；每个方法和强提示基线在对应阶段接收完全相同的资料及预算。这里的“任务描述”限于原实验允许给评审的公开目标，不能借用隐藏用户意图、Query 执行或答案做检索。若研究问题改为评估实时检索，应另设所有组都具备相同调用数、工具、文档和 token 上限的对照，并分列“未检索到依据”与“拿到依据但判断错误”。独立参考审阅者可以在完整版本库复核，但其文档选择不回填给任何一组。官方指定文档模式如采用，单列为所有组都获得相同指定资料的对照，且注明检索已获辅助。[完整知识库模式](https://github.com/sierra-research/tau2-bench/blob/fc0055dc4e0a316c3f83133267fbd6faaa770992/data/tau2/domains/banking_knowledge/prompts/full_kb.md) · [指定文档模式](https://github.com/sierra-research/tau2-bench/blob/fc0055dc4e0a316c3f83133267fbd6faaa770992/data/tau2/domains/banking_knowledge/prompts/required_docs.md)

## 来源散列

以下 SHA-256 直接作用于固定修订的上游文件原始字节。路径中的 `prompts/` 位于 `data/tau2/domains/banking_knowledge/`，两份 Python 文件位于 `src/tau2/domains/banking_knowledge/`。

- `prompts/components/policy_header.md` 回查短句为 “All instructions will be found here or in the knowledge base.” 其 SHA-256 为 `d73a0578670becb80b7c1a57cdbe68a2ea506a884cdf41e2e310dd3c13e63a85`。
- `prompts/components/additional_instructions.md` 回查短句为 “No need to verify more than once in a single conversation.” 其 SHA-256 为 `03f6af1b56aa2fa6543ee4883ea9979ac5f5e158b20dd32d91d9736de87bab6a`。
- `prompts/all_tools.md` 的 SHA-256 为 `f8aa9f3ee9f8886059a2f3c637f880eadd95ad3dd62b5b6ae02d18c14c4c0f30`。
- `environment.py` 的 SHA-256 为 `3e68a4adec87a2b32cb7a6f367c050a25bbd331c85a14d13fa22fda98bd60cfe`。`retrieval.py` 的 SHA-256 为 `daa5b514532dd13c6f5caa04195282d6fe80f3af4f2d1ab139949bf208dfe2cd`。
- `prompts/full_kb.md` 的 SHA-256 为 `0cf90e3e6316223db11ea722620cb1a16e28752fc2b2fbb7ea1bc233eb7cb056`。`prompts/required_docs.md` 的 SHA-256 为 `83a1654e2cc03fde280d49e0ccf37f898073c223c682abe66692157739067fea`。
- 固定修订目录 API 返回 698 个文档条目，合计 932,122 个源文件字节。保留返回顺序，将每条投影为 `name,size,sha` 三个键，使用 Python `json.dumps(rows,sort_keys=True,separators=(',',':'))` 编码为 UTF-8，无结尾换行，目录投影的 SHA-256 为 `7ca1ee6297fced20997e1fa00b7f925ed5c69fa16b2e03d5f529d93b73ba52a3`。这里的哈希验证目录版本与组成，不等于逐篇读取或审定条款。[固定文档目录 API](https://api.github.com/repos/sierra-research/tau2-bench/contents/data/tau2/domains/banking_knowledge/documents?ref=fc0055dc4e0a316c3f83133267fbd6faaa770992)
