---
created: 2026-10-07T15:43:13 (UTC +08:00)
tags: []
source: https://du5imhgxabl0d.cloudfront.net/services
author: 
---

# NBA × AWS Service Overview

> ## Excerpt
> AWS service overview — IaC and cloud-resource reference examples for hackathon participants

---
#### 服务介绍

Amazon CloudWatch 是 AWS 的可观测性服务，收集并可视化日志（Logs）、指标（Metrics）、告警（Alarms）和仪表盘（Dashboards），支持自定义指标与结构化日志，用于监控应用与基础设施的运行状态、性能和可用性。

#### 关键点

-   Lambda / API Gateway 等服务默认就把日志写进 CloudWatch Logs，你要做的是结构化日志（JSON + request id / team id）而不是裸 print。
-   CloudWatch Metrics 有服务自带指标（Lambda 调用数/错误数/时延等），也可以用 EMF（Embedded Metric Format）打自定义业务指标。
-   对关键指标（错误率、时延、DLQ 深度）配 Alarm，超阈值发 SNS 通知。
-   CloudWatch Dashboard 可将多个来源的核心指标汇总到同一视图中集中查看。

#### 代码片段 / 命令

结构化日志（Python，胜过 print）

```
import json, logging
logger = logging.getLogger()
logger.setLevel(logging.INFO)

def handler(event, context):
    logger.info(json.dumps({
        "requestId": context.aws_request_id,
        "teamId": event.get("teamId"),
        "action": "analyze_shot",
    }))
```

建一个错误数告警（CLI）

```
aws cloudwatch put-metric-alarm \
  --alarm-name nba-demo-lambda-errors \
  --namespace AWS/Lambda \
  --metric-name Errors \
  --dimensions Name=FunctionName,Value=nba-demo-hello \
  --statistic Sum --period 300 --threshold 1 \
  --comparison-operator GreaterThanOrEqualToThreshold \
  --evaluation-periods 1 \
  --alarm-actions arn:aws:sns:us-east-1:ACCOUNT_ID:nba-alerts
```

CDK 定义（日志保留 + 告警，aws-cdk-lib）

```
import { Duration } from 'aws-cdk-lib';
import * as logs from 'aws-cdk-lib/aws-logs';
import * as cloudwatch from 'aws-cdk-lib/aws-cloudwatch';

new logs.LogGroup(this, 'Logs', {
  logGroupName: '/aws/lambda/nba-demo-hello',
  retention: logs.RetentionDays.ONE_WEEK,
});

new cloudwatch.Alarm(this, 'Errors', {
  metric: fn.metricErrors({ period: Duration.minutes(5) }),
  threshold: 1,
  evaluationPeriods: 1,
});
```

#### 常见坑

仅用 \`print()\` 输出日志：内容会进入 CloudWatch 但缺少结构，不便于检索和排查；结构化 JSON 日志可按字段查询。

Log Group 默认不设置过期时间，日志会一直保留；配置 retention（如 7/30 天）可让日志按期自动删除。

配了 Alarm 但没有通知动作：Alarm 要挂 SNS/动作，否则报警了也没人知道。

自定义指标打太多维度：高基数维度会让指标费用飙升，控制维度数量。
