---
created: 2026-10-07T15:40:35 (UTC +08:00)
tags: []
source: https://du5imhgxabl0d.cloudfront.net/services
author: 
---

# NBA × AWS Service Overview

> ## Excerpt
> AWS service overview — IaC and cloud-resource reference examples for hackathon participants

---
#### 服务介绍

Amazon Bedrock Knowledge Bases 是一项完全托管的 RAG（检索增强生成）能力，自动完成文档摄取、切块、向量化和存储，让基础模型能基于你的私有数据源（存于 S3 等）生成有依据的回答，并可返回引用来源。

#### 关键点

-   RAG 三步：文档切块 → 向量化存入向量库 → 查询时先检索相关片段再拼进 prompt 给大模型。Bedrock KB 把这一套托管了。
-   数据源通常放 S3，Bedrock KB 自动切块、调用 embedding 模型、写入向量库（可选 OpenSearch Serverless / Aurora pgvector 等）。
-   查询用 \`retrieve\`（只取片段）或 \`retrieve\_and\_generate\`（取片段 + 直接生成答案）两个 API。
-   Knowledge Bases 支持多种向量存储，其中 OpenSearch Serverless 可由 Knowledge Base 自动创建和管理。

#### 代码片段 / 命令

检索 + 生成（retrieve\_and\_generate）

```
import boto3

client = boto3.client("bedrock-agent-runtime", region_name="us-east-1")

resp = client.retrieve_and_generate(
    input={"text": "2026 年榜眼最可能被哪支球队选中？依据是什么？"},
    retrieveAndGenerateConfiguration={
        "type": "KNOWLEDGE_BASE",
        "knowledgeBaseConfiguration": {
            "knowledgeBaseId": "KB123456",
            "modelArn": "arn:aws:bedrock:us-east-1::foundation-model/global.anthropic.claude-sonnet-4-6",
        },
    },
)
print(resp["output"]["text"])
```

CDK 定义（aws-cdk-lib L1）

```
import * as bedrock from 'aws-cdk-lib/aws-bedrock';

new bedrock.CfnKnowledgeBase(this, 'Kb', {
  name: 'nba-kb',
  roleArn: kbRole.roleArn,
  knowledgeBaseConfiguration: {
    type: 'VECTOR',
    vectorKnowledgeBaseConfiguration: {
      embeddingModelArn:
        'arn:aws:bedrock:us-east-1::foundation-model/amazon.titan-embed-text-v2:0',
    },
  },
  storageConfiguration: {
    type: 'OPENSEARCH_SERVERLESS',
    opensearchServerlessConfiguration: { /* collectionArn, fieldMapping... */ },
  },
});
```

#### 常见坑

数据源同步没触发：往 S3 传了文档后要触发 KB 的 ingestion job，否则检索不到新内容。

以为 RAG 能记住对话：KB 只负责检索知识，多轮对话上下文要你自己维护（或配合 AgentCore Memory）。

切块粒度不合理：块太大检索不精准、太小丢上下文，先用默认策略，效果不好再调。

RAG 的实际生效依赖运行时对知识库的检索（retrieve）调用，仅有文档描述而无检索调用不构成 RAG 流程。
