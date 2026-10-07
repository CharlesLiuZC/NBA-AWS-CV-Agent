---
created: 2026-10-07T15:41:11 (UTC +08:00)
tags: []
source: https://du5imhgxabl0d.cloudfront.net/services
author: 
---

# NBA × AWS Service Overview

> ## Excerpt
> AWS service overview — IaC and cloud-resource reference examples for hackathon participants

---
#### 服务介绍

Amazon Textract 使用机器学习自动从扫描文档中提取文本、手写内容和数据，包括表格与表单结构，无需人工录入或复杂的 OCR 规则配置。

#### 关键点

-   \`DetectDocumentText\` 只提取原始文本行/词，不识别结构；要提取表格和表单键值对必须用 \`AnalyzeDocument\` 并指定 \`FeatureTypes\`（\`TABLES\`、\`FORMS\`、\`SIGNATURES\`、\`LAYOUT\`）。
-   同步 API（单页图片/PDF，直传字节流或 S3）适合实时场景；多页 PDF 或大文件需要用异步 API（\`StartDocumentTextDetection\`/\`StartDocumentAnalysis\`）并轮询或用 SNS 通知。
-   还提供专项分析 API：\`AnalyzeExpense\`（发票/收据结构化字段）、\`AnalyzeID\`（身份证件字段），比通用 OCR 更精准地识别特定文档类型。
-   输出以 Block 树结构组织（PAGE → LINE → WORD，或 TABLE → CELL），每个 Block 带置信度分数和几何坐标（BoundingBox），需要按结构遍历而不是当作纯文本。

#### 代码片段 / 命令

纯文本检测（CLI，本地文件）

```
aws textract detect-document-text \
  --document '{"Bytes": "'"$(base64 -i box-score.png)"'"}'
```

表格与表单结构分析（CLI，S3 对象）

```
aws textract analyze-document \
  --document '{"S3Object": {"Bucket": "nba-demo-docs", "Name": "stat-sheet.pdf"}}' \
  --feature-types '["TABLES", "FORMS"]'
```

#### 常见坑

想提取表格却用了 \`DetectDocumentText\`：这个 API 只返回文本行，没有表格/表单结构信息，提取表格数据必须换成 \`AnalyzeDocument\` 加 \`TABLES\` feature。

同步 API 处理多页 PDF：同步接口只处理单页（图片或单页 PDF），多页文档必须用异步的 \`StartDocumentAnalysis\`，否则会报错或只处理第一页。

忽略置信度分数直接信任结果：手写体、低分辨率扫描件的识别置信度可能很低，生产流程应该检查 \`Confidence\` 字段并对低分结果做人工复核或二次校验。

输入图片倾斜或分辨率不足：Textract 对文档质量敏感，扫描件倾斜、模糊或光照不均都会明显降低提取准确率。
