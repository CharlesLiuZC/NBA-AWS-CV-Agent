---
created: 2026-10-07T15:41:59 (UTC +08:00)
tags: []
source: https://du5imhgxabl0d.cloudfront.net/services
author: 
---

# NBA × AWS Service Overview

> ## Excerpt
> AWS service overview — IaC and cloud-resource reference examples for hackathon participants

---
#### 服务介绍

Amazon Simple Notification Service (SNS) 是一种全托管的发布/订阅消息服务，用于应用间（A2A）和应用到人（A2P）的消息通信。

#### 关键点

-   发布/订阅模型：生产者向 Topic 发布一条消息，Topic 会把这条消息推送给所有订阅者（SQS 队列、Lambda、HTTP(S) 端点、Email、SMS 等），实现一对多广播。
-   与 SQS 的核心区别：SNS 是推模型，消息立即推送给所有订阅者且不落地保存；SQS 是拉模型，消息在队列中缓冲直到被消费者取走。常见组合是 SNS → 多个 SQS（fan-out），既广播又给每个消费者独立的处理缓冲和重试能力。
-   标准 Topic vs FIFO Topic：标准 Topic 尽最大努力保序、吞吐几乎无限；FIFO Topic 严格保证顺序和精确一次投递，但订阅端只能是 SQS FIFO 队列，且吞吐受限，不能直接对接 Lambda/HTTP 端点。
-   消息过滤（Message Filtering）：可以给每个订阅配置过滤策略（Filter Policy），让订阅者只接收满足特定属性条件的消息，避免所有订阅者处理全部消息。

#### 代码片段 / 命令

创建主题 + 订阅 SQS/Email + 发布消息（CLI）

```
aws sns create-topic --name nba-demo-events

aws sns subscribe \
  --topic-arn arn:aws:sns:us-east-1:ACCOUNT_ID:nba-demo-events \
  --protocol sqs \
  --notification-endpoint arn:aws:sqs:us-east-1:ACCOUNT_ID:nba-demo-tasks

aws sns subscribe \
  --topic-arn arn:aws:sns:us-east-1:ACCOUNT_ID:nba-demo-events \
  --protocol email \
  --notification-endpoint coach@example.com

aws sns publish \
  --topic-arn arn:aws:sns:us-east-1:ACCOUNT_ID:nba-demo-events \
  --message '{"event": "game_final", "score": "112-108"}'
```

CDK 定义：SNS Topic fan-out 到 SQS（aws-cdk-lib）

```
import * as sns from 'aws-cdk-lib/aws-sns';
import * as sqs from 'aws-cdk-lib/aws-sqs';
import * as subs from 'aws-cdk-lib/aws-sns-subscriptions';

const topic = new sns.Topic(this, 'GameEvents');
const queue = new sqs.Queue(this, 'GameEventsQueue');

topic.addSubscription(new subs.SqsSubscription(queue, {
  filterPolicy: {
    event: sns.SubscriptionFilter.stringFilter({ allowlist: ['game_final'] }),
  },
}));
```

#### 常见坑

SNS 订阅 SQS 后消息进不去队列：仅仅创建订阅还不够，SQS 需要有资源策略允许对应的 SNS 主题向它发送消息（CDK 的 \`SqsSubscription\` 会自动处理，手动配置时容易漏掉）。

以为标准 Topic 保证消息顺序：标准 Topic 只是尽力保序，高并发下可能乱序或重复投递，业务需要严格顺序时必须用 FIFO Topic + SQS FIFO 队列组合。

FIFO Topic 直接订阅 Lambda 或 HTTP 端点：FIFO Topic 目前只支持 SQS FIFO 队列作为订阅端，试图直接订阅 Lambda/HTTP(S) 会在创建订阅时失败。

把 SNS 当队列用来做异步任务缓冲：SNS 不持久化消息，没有订阅者在线时消息即丢失；需要缓冲/重试能力的场景应该让 SNS 推给 SQS，而不是让消费者直接订阅 SNS。
