---
created: 2026-10-07T15:43:19 (UTC +08:00)
tags: []
source: https://du5imhgxabl0d.cloudfront.net/services
author: 
---

# NBA × AWS Service Overview

> ## Excerpt
> AWS service overview — IaC and cloud-resource reference examples for hackathon participants

---
#### 服务介绍

成本意识设计（Cost-Aware Design）指在架构与运维中主动控制和归因成本，常见做法包括：使用按量付费与无服务器选项、为资源添加成本分摊标签（Cost Allocation Tags）、为数据配置生命周期与自动过期，并用 AWS Budgets 设置预算告警。

#### 关键点

-   架构层面可影响成本的选项：DynamoDB 按需容量、Lambda/Fargate、Aurora Serverless v2、S3 生命周期规则、Spot 实例。
-   给所有资源打 Cost Allocation Tags（如 \`Team\` / \`Project\` / \`Owner\`），在 Cost Explorer 里就能按维度看花销、按队归因。
-   给有生命周期的数据配自动清理：DynamoDB TTL、S3 生命周期转 IA/Glacier、CloudWatch Logs retention。
-   AWS Budgets 可设置预算阈值，当花费超过阈值时通过邮件或 SNS 发送告警通知。

#### 代码片段 / 命令

给资源打成本分摊标签 + DynamoDB 开 TTL

```
# tag a resource (Lambda as an example)
aws lambda tag-resource \
  --resource arn:aws:lambda:us-east-1:ACCOUNT_ID:function:nba-demo-hello \
  --tags Team=team01,Project=nba-demo,Owner=alice

# enable DynamoDB TTL so temporary data expires automatically
aws dynamodb update-time-to-live \
  --table-name nba-shots \
  --time-to-live-specification "Enabled=true, AttributeName=expireAt"
```

建一个预算告警（CLI 骨架）

```
aws budgets create-budget \
  --account-id ACCOUNT_ID \
  --budget '{"BudgetName":"nba-demo","BudgetLimit":{"Amount":"50","Unit":"USD"},"TimeUnit":"MONTHLY","BudgetType":"COST"}'
```

CDK 定义（全栈打标签 + Budget，aws-cdk-lib）

```
import { Tags } from 'aws-cdk-lib';
import * as budgets from 'aws-cdk-lib/aws-budgets';

// apply cost-allocation tags to every resource in the stack
Tags.of(this).add('Project', 'nba-demo');
Tags.of(this).add('Team', 'team01');

new budgets.CfnBudget(this, 'Budget', {
  budget: {
    budgetName: 'nba-demo',
    budgetType: 'COST',
    timeUnit: 'MONTHLY',
    budgetLimit: { amount: 50, unit: 'USD' },
  },
});
```

#### 常见坑

标签要在账单里生效，得先在 Billing 控制台『激活』这些 Cost Allocation Tags，打了不激活看不到。

TTL 属性存的是 Unix 时间戳（秒），格式写错不会过期。

成本控制体现在实际的 IaC/配置中，例如已配置的 TTL、日志 retention 和成本分摊标签，而非仅在文档中描述。

常驻端点、NAT 网关、闲置的 Aurora 等资源只要存在就持续计费；不再使用时应及时删除，并可用 Budget 告警监控花费。
