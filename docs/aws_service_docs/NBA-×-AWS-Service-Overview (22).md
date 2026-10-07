---
created: 2026-10-07T15:41:56 (UTC +08:00)
tags: []
source: https://du5imhgxabl0d.cloudfront.net/services
author: 
---

# NBA × AWS Service Overview

> ## Excerpt
> AWS service overview — IaC and cloud-resource reference examples for hackathon participants

---
#### 服务介绍

Amazon Simple Queue Service (SQS) 是一种全托管的消息队列服务，用于解耦和扩展微服务、分布式系统及无服务器应用。

#### 关键点

-   两种队列类型：标准队列（Standard，至少一次投递、尽力保序、几乎无限吞吐）和 FIFO 队列（严格保序、精确一次处理、吞吐受限，队列名需以 \`.fifo\` 结尾）。
-   与 SNS 的核心区别：SQS 是拉模型的点对点队列，一条消息只会被一个消费者取走处理，适合任务分发/削峰填谷；SNS 是推模型的发布订阅，一条消息会推送给所有订阅者，适合广播通知。
-   可见性超时（Visibility Timeout）：消费者取到消息后，该消息会在超时时间内对其他消费者“隐藏”；如果消费者处理时间超过这个值但还没调用 \`DeleteMessage\`，消息会重新可见并被别的消费者取走，造成重复处理。
-   Lambda 可以直接把 SQS 队列配置为事件源（Event Source Mapping），消息到达自动触发函数批量处理，天然支持重试和死信队列（DLQ），是最常见的无服务器消费模式。

#### 代码片段 / 命令

创建队列 + 发送/接收/删除消息（CLI）

```
aws sqs create-queue \
  --queue-name nba-demo-tasks \
  --attributes VisibilityTimeout=30

aws sqs send-message \
  --queue-url https://sqs.us-east-1.amazonaws.com/ACCOUNT_ID/nba-demo-tasks \
  --message-body '{"task": "analyze", "gameId": "2026060501"}'

aws sqs receive-message \
  --queue-url https://sqs.us-east-1.amazonaws.com/ACCOUNT_ID/nba-demo-tasks \
  --wait-time-seconds 10

# after processing, delete using the ReceiptHandle returned above
aws sqs delete-message \
  --queue-url https://sqs.us-east-1.amazonaws.com/ACCOUNT_ID/nba-demo-tasks \
  --receipt-handle RECEIPT_HANDLE
```

CDK 定义：带死信队列的 SQS（aws-cdk-lib）

```
import * as sqs from 'aws-cdk-lib/aws-sqs';
import { Duration } from 'aws-cdk-lib';

const dlq = new sqs.Queue(this, 'Dlq');

const queue = new sqs.Queue(this, 'Tasks', {
  visibilityTimeout: Duration.seconds(30),
  deadLetterQueue: { queue: dlq, maxReceiveCount: 3 },
});
```

#### 常见坑

可见性超时设太短：消费者还没处理完消息就“重新可见”，被另一个消费者取走重复处理；超时时间应该大于消费者预期的最长处理时间（Lambda 场景要大于函数超时时间）。

标准队列当成保证顺序/精确一次来用：标准队列不保证顺序，也可能重复投递（at-least-once），业务逻辑必须支持幂等；真正需要严格顺序和精确一次时要用 FIFO 队列。

没配死信队列（DLQ）：处理反复失败的“毒消息”会一直重试消耗资源，甚至阻塞队列，生产环境应配置 \`maxReceiveCount\` 和 DLQ 兜底。

FIFO 队列的吞吐限制：不开启高吞吐模式时每个 MessageGroupId 每秒最多 300 条（含批处理最多 3000 条），且同一 MessageGroupId 内消息严格顺序处理，误用会拖慢整体处理速度。
