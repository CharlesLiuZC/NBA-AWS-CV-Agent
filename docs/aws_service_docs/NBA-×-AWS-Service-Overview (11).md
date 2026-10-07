---
created: 2026-10-07T15:41:14 (UTC +08:00)
tags: []
source: https://du5imhgxabl0d.cloudfront.net/services
author: 
---

# NBA × AWS Service Overview

> ## Excerpt
> AWS service overview — IaC and cloud-resource reference examples for hackathon participants

---
#### 服务介绍

Amazon Comprehend 使用自然语言处理（NLP）技术从文本中挖掘洞察，如情感分析、实体识别、关键短语提取和语言检测，无需机器学习经验。

#### 关键点

-   核心同步 API 包括 \`DetectSentiment\`（情感分析：POSITIVE/NEGATIVE/NEUTRAL/MIXED）、\`DetectEntities\`（实体识别：人名/地点/组织等）、\`DetectKeyPhrases\`（关键短语）、\`DetectDominantLanguage\`（语言检测）。
-   单次同步调用的文本长度上限约为 5000 字节（UTF-8），批量处理大量文档需要用 \`BatchDetectSentiment\` 等 Batch API（单次最多 25 条）或异步的 Analysis Job。
-   支持自定义分类（Custom Classification）和自定义实体识别（Custom Entity Recognition），可以针对业务专属类别（如球评情绪细分、球队/球员专属实体）训练专属模型。
-   Comprehend Medical 是面向医疗文本的独立变体（识别诊断、药物、剂量等），与通用 Comprehend 是不同的 API 端点。

#### 代码片段 / 命令

情感分析（CLI）

```
aws comprehend detect-sentiment \
  --text "湖人队这场比赛打得太精彩了，压哨三分绝杀！" \
  --language-code zh
```

实体识别（CLI）

```
aws comprehend detect-entities \
  --text "LeBron James scored 35 points against the Warriors." \
  --language-code en
```

#### 常见坑

文本超过单次请求长度上限：约 5000 字节的限制会导致长评论、长文章直接被截断或报错，长文本要先分段或改用异步 Job。

\`LanguageCode\` 传错或漏传：多数 Detect API 必须显式指定语言代码（\`DetectDominantLanguage\` 除外），传错语言会导致实体/情感识别结果不准确。

大批量文本逐条调用同步 API：会撞到请求速率限制（TPS Quota），批量场景应该用 \`BatchDetectSentiment\` 等 Batch API 或提交异步分析任务，减少调用次数。

混合情感文本按单一标签处理：一段话里既有正面又有负面评价时，情感分析结果会是 \`MIXED\`，业务逻辑要单独处理这个分支而不是只处理 POSITIVE/NEGATIVE。
