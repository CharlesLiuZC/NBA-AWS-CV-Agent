---
created: 2026-10-07T15:41:50 (UTC +08:00)
tags: []
source: https://du5imhgxabl0d.cloudfront.net/services
author: 
---

# NBA × AWS Service Overview

> ## Excerpt
> AWS service overview — IaC and cloud-resource reference examples for hackathon participants

---
#### 服务介绍

Amazon EventBridge、SQS 和 SNS 是 AWS 的消息与事件服务：SQS 提供托管的消息队列，SNS 提供发布/订阅主题，EventBridge 提供带规则路由的事件总线。三者用于构建松耦合、事件驱动、可异步伸缩的架构。

#### 关键点

-   SQS = 队列（一对一，消息被一个消费者取走处理，适合任务队列/削峰）；SNS = 发布订阅（一对多，一条消息广播给所有订阅者）；EventBridge = 事件总线（带规则路由、可对接 SaaS 和 AWS 服务事件）。
-   最常见组合：SNS → 多个 SQS（fan-out），既广播又各自缓冲。
-   SQS 有标准队列（至少一次、不保证顺序）和 FIFO 队列（精确一次、保证顺序），按需选。
-   Lambda 可以直接把 SQS 队列作为事件源（Event Source Mapping），消息到了自动触发函数，天然重试 + 死信队列（DLQ）。

#### 代码片段 / 命令

创建 SQS 队列 + 发消息

```
aws sqs create-queue --queue-name nba-tasks
aws sqs send-message \
  --queue-url https://sqs.us-east-1.amazonaws.com/ACCOUNT_ID/nba-tasks \
  --message-body '{"task": "analyze", "gameId": "2026060501"}'
```

创建 SNS 主题并订阅到 SQS

```
aws sns create-topic --name nba-events
aws sns subscribe \
  --topic-arn arn:aws:sns:us-east-1:ACCOUNT_ID:nba-events \
  --protocol sqs \
  --notification-endpoint arn:aws:sqs:us-east-1:ACCOUNT_ID:nba-tasks
```

CDK 定义（aws-cdk-lib）

```
import * as sqs from 'aws-cdk-lib/aws-sqs';
import * as sns from 'aws-cdk-lib/aws-sns';
import * as subs from 'aws-cdk-lib/aws-sns-subscriptions';
import { Duration } from 'aws-cdk-lib';

const dlq = new sqs.Queue(this, 'Dlq');
const queue = new sqs.Queue(this, 'Tasks', {
  visibilityTimeout: Duration.seconds(30),
  deadLetterQueue: { queue: dlq, maxReceiveCount: 3 },
});
const topic = new sns.Topic(this, 'Events');
topic.addSubscription(new subs.SqsSubscription(queue));
```

#### 常见坑

SNS 订阅 SQS 后消息进不去队列：需要给 SQS 配置资源策略允许该 SNS 主题发送，光订阅还不够。

标准队列当成保证顺序用：标准 SQS 不保证顺序也可能重复投递，业务要幂等，或者用 FIFO 队列。

没配死信队列（DLQ）：消息处理反复失败会无限重试/丢失，生产环境务必配 DLQ 兜底。

EventBridge 和 SQS/SNS 场景混淆：跨服务/SaaS 事件路由用 EventBridge，应用内简单队列/广播用 SQS/SNS 更轻。
