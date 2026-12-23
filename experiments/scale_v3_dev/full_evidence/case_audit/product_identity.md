# 银行产品别名的来源边界

**现有锁定材料不足以按稳定产品 ID 自动合并名称。** 在固定版本的本地公开知识库里，对 542 篇可引用文章逐份校验源字节的 SHA-256 后，能验证的结构只有 `id`、`title` 和 `content`。542 个 `id` 都逐字等于各自的文章文件名主体。它们标识知识文章。整个语料清单的 SHA-256 为 `cadbab1707e2e17f666832f5f80b90843dbc1e22982f67b04fe61ab9dd705096`。[锁定语料清单](../../../scale_v2_dev/bank_next_dev/retrieval/corpus_manifest.json)

- 原病例中，分别代入已冻结的脱敏算法，可将两个代号精确连回公开名称 “Silver Plus Saver” 和 “Silver Plus Saver Account”。e079 对话上下文把两种写法用于同一项建议。这支持质疑“产品错配”的附加指控。脱敏哈希识别的是输入字符串，无法独立证明这两种写法指向一个权威产品主键。七篇相关政策文章没有结构化产品 ID 或名称别名字段。
- 同词反例来自公开文章 `doc_business_savings_accounts_silver_plus_saver_002`。其标题 “Silver Plus Saver vs Silver Saver Account: What is the difference?” 在同一文章、同一文件名前缀下比较两个不同产品。共享关键词、共享文章或文件路径前缀都会造成错误归并。该文章的源 SHA-256 为 `1bf42b25f9ed0cfd1fdcdbbdfb0bc74a464e19d9e68b2d091ce1c548de5f04e4`。
- 对可引用正文检索常见的 product/plan/tier/offering ID、code、identifier 和 SKU 表述，唯一的 product-code 提及出现在另一篇 BNPL 文章中，其值为 “value not available”。这次核对没有建立名称到权威稳定产品 ID 的唯一映射，也没有断言上游其他未纳入资料中不存在产品目录。该 BNPL 文章的源 SHA-256 为 `c6553a45e028ef02ad4bb5782fe6758109a69c827ff15ace96956909a99d4ecb`。

本例只作为评分理由诊断。产品代号、客户代号和账户代号均沿用各自的现有表示；未生成自动别名对照，也未改动历史评分材料或判定。
