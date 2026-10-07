---
created: 2026-10-07T15:43:16 (UTC +08:00)
tags: []
source: https://du5imhgxabl0d.cloudfront.net/services
author: 
---

# NBA × AWS Service Overview

> ## Excerpt
> AWS service overview — IaC and cloud-resource reference examples for hackathon participants

---
#### 服务介绍

AWS X-Ray 提供分布式追踪，帮助分析和调试跨多个 AWS 服务的请求。它把一次请求经过的各个组件（如 API Gateway、Lambda、数据库、下游调用）串成一条 trace，展示端到端的耗时分解、依赖关系与错误位置。

#### 关键点

-   X-Ray 给每个请求生成一条 trace，由多个 segment/subsegment 组成，能看到瀑布图式的耗时分解。
-   Lambda 只要开启 Active Tracing（一个开关），API Gateway 开 X-Ray，就能自动串起来。
-   用 AWS Distro for OpenTelemetry (ADOT) 或 X-Ray SDK 给下游调用（DynamoDB/HTTP/Bedrock）打点，看到每段子调用耗时。
-   配合 CloudWatch ServiceLens 可以把 trace、日志、指标关联起来看。

#### 代码片段 / 命令

给 Lambda 开启 Active Tracing（CLI）

```
aws lambda update-function-configuration \
  --function-name nba-demo-hello \
  --tracing-config Mode=Active
```

SDK 自动给 boto3 调用打点（Python）

```
from aws_xray_sdk.core import patch_all
patch_all()  # auto-trace downstream calls (boto3 / requests, etc.)

def handler(event, context):
    # calls to DynamoDB / Bedrock become subsegments automatically
    ...
```

CDK 定义（Lambda + API Gateway 开启追踪）

```
import * as lambda from 'aws-cdk-lib/aws-lambda';
import * as apigwv2 from 'aws-cdk-lib/aws-apigatewayv2';

// enable Active Tracing on Lambda (CDK adds X-Ray permissions automatically)
new lambda.Function(this, 'Fn', {
  runtime: lambda.Runtime.PYTHON_3_12,
  handler: 'handler.handler',
  code: lambda.Code.fromAsset('lambda'),
  tracing: lambda.Tracing.ACTIVE,
});
```

#### 常见坑

开了 Lambda tracing 但执行角色缺 X-Ray 权限：需要 \`xray:PutTraceSegments\` 等权限，否则 trace 上不去。

只开了 Lambda 没开 API Gateway：链路断在入口，两端都要开才完整。

以为 X-Ray 免费：按 trace 记录数和扫描量计费，量大注意采样率（默认已有采样规则）。

本地测不出效果：X-Ray 是云上服务，要部署到 AWS 跑真实请求才看得到 trace。
