---
created: 2026-10-07T15:42:15 (UTC +08:00)
tags: []
source: https://du5imhgxabl0d.cloudfront.net/services
author: 
---

# NBA × AWS Service Overview

> ## Excerpt
> AWS service overview — IaC and cloud-resource reference examples for hackathon participants

---
#### 服务介绍

Amazon DynamoDB 是完全托管的无服务器 NoSQL 键值与文档数据库，提供个位数毫秒级读写性能。按需容量模式（On-Demand / PAY\_PER\_REQUEST）根据流量自动扩缩容并按实际读写请求计费，无需预置容量。

#### 关键点

-   按需容量模式（\`PAY\_PER\_REQUEST\`）无需预估 RCU/WCU，按实际请求量计费，适用于流量不可预测的场景。
-   表设计核心是分区键（Partition Key）+ 可选排序键（Sort Key）；分区键决定数据分布，设计不当会导致热分区（hot partition）问题。
-   TTL（Time To Live）可为某个属性设置自动过期，到期后由 DynamoDB 自动删除该项，无需手动清理。
-   本地开发可以用 DynamoDB Local（Docker 镜像）跑离线测试，避免每次改代码都打真实账单。

#### 代码片段 / 命令

创建按需容量表（CLI）

```
aws dynamodb create-table \
  --table-name nba-shots \
  --attribute-definitions \
      AttributeName=gameId,AttributeType=S \
      AttributeName=shotId,AttributeType=S \
  --key-schema \
      AttributeName=gameId,KeyType=HASH \
      AttributeName=shotId,KeyType=RANGE \
  --billing-mode PAY_PER_REQUEST
```

写入一条数据

```
aws dynamodb put-item \
  --table-name nba-shots \
  --item '{
    "gameId": {"S": "2026060501"},
    "shotId": {"S": "s001"},
    "player": {"S": "K. Towns"},
    "shotQuality": {"N": "0.62"}
  }'
```

按分区键查询

```
aws dynamodb query \
  --table-name nba-shots \
  --key-condition-expression "gameId = :g" \
  --expression-attribute-values '{":g": {"S": "2026060501"}}'
```

CDK 定义（aws-cdk-lib）

```
import { RemovalPolicy } from 'aws-cdk-lib';
import * as dynamodb from 'aws-cdk-lib/aws-dynamodb';

new dynamodb.Table(this, 'ShotsTable', {
  partitionKey: { name: 'gameId', type: dynamodb.AttributeType.STRING },
  sortKey: { name: 'shotId', type: dynamodb.AttributeType.STRING },
  billingMode: dynamodb.BillingMode.PAY_PER_REQUEST,
  timeToLiveAttribute: 'expireAt',
  removalPolicy: RemovalPolicy.DESTROY,
});
```

#### 常见坑

使用 \`PROVISIONED\` 模式但未配置 Auto Scaling：流量升高时会触发限流（ThrottlingException）；\`PAY\_PER\_REQUEST\` 模式则按请求量自动适配容量。

把 \`Query\` 和 \`Scan\` 搞混：\`Scan\` 会全表扫描，费用和延迟都高，日常查询应该走 \`Query\`（依赖分区键）。

属性值格式写错：CLI 里 DynamoDB 的 JSON 是『类型化』的（\`{"S": ...}\` / \`{"N": ...}\`），不是普通 JSON，漏写类型会直接报 \`ValidationException\`。

表删除后立刻重建同名表报错：DynamoDB 删除是异步的，需要等 \`describe-table\` 返回 404 再重建。
