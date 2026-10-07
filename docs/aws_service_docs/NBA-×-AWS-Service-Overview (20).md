---
created: 2026-10-07T15:41:47 (UTC +08:00)
tags: []
source: https://du5imhgxabl0d.cloudfront.net/services
author: 
---

# NBA × AWS Service Overview

> ## Excerpt
> AWS service overview — IaC and cloud-resource reference examples for hackathon participants

---
#### 服务介绍

AWS Step Functions 是一项无服务器编排服务，用可视化状态机把多个 Lambda 函数和 AWS 服务组合成业务流程。内建顺序、分支、并行、重试和错误处理，支持 Standard 和 Express 两种工作流。

#### 关键点

-   两种类型：Standard（长流程、精确一次、可运行至 1 年）和 Express（高频短流程、按量计费、执行历史留存较短）。
-   状态机用 ASL（Amazon States Language，一个 JSON DSL）定义，每个 state 可以是 Task（调 Lambda）、Choice（分支）、Map（并行遍历）、Parallel 等。
-   内建重试（Retry）和错误捕获（Catch），不用自己在 Lambda 里写 try/retry 逻辑。
-   可以直接调用 200+ AWS 服务的 SDK 集成，不一定每步都要包一个 Lambda。

#### 代码片段 / 命令

最小状态机定义（ASL, definition.json）

```
{
  "Comment": "抓取新秀数据 -> 调模型分析",
  "StartAt": "FetchProspects",
  "States": {
    "FetchProspects": {
      "Type": "Task",
      "Resource": "arn:aws:lambda:us-east-1:ACCOUNT_ID:function:fetch-prospects",
      "Next": "AnalyzeWithBedrock"
    },
    "AnalyzeWithBedrock": {
      "Type": "Task",
      "Resource": "arn:aws:lambda:us-east-1:ACCOUNT_ID:function:analyze",
      "Retry": [{ "ErrorEquals": ["States.ALL"], "MaxAttempts": 2 }],
      "End": true
    }
  }
}
```

创建 + 启动执行（CLI）

```
aws stepfunctions create-state-machine \
  --name nba-draft-pipeline \
  --definition file://definition.json \
  --role-arn arn:aws:iam::ACCOUNT_ID:role/StepFunctionsRole

aws stepfunctions start-execution \
  --state-machine-arn arn:aws:states:us-east-1:ACCOUNT_ID:stateMachine:nba-draft-pipeline
```

CDK 定义（aws-cdk-lib）

```
import * as sfn from 'aws-cdk-lib/aws-stepfunctions';
import * as tasks from 'aws-cdk-lib/aws-stepfunctions-tasks';

const fetch = new tasks.LambdaInvoke(this, 'FetchProspects', { lambdaFunction: fetchFn });
const analyze = new tasks.LambdaInvoke(this, 'Analyze', { lambdaFunction: analyzeFn })
  .addRetry({ maxAttempts: 2 });

new sfn.StateMachine(this, 'DraftPipeline', {
  definitionBody: sfn.DefinitionBody.fromChainable(fetch.next(analyze)),
});
```

#### 常见坑

执行角色权限不足：状态机的 role 需要有 \`lambda:InvokeFunction\`（或对应服务的权限），否则每个 Task 都会失败。

Express 与 Standard 的差异：Express 不保证精确一次执行、执行历史留存时间短，不适用于长流程或需要审计的场景。

ASL 里 Resource ARN 写错：Task 找不到目标资源会直接 fail，先用 CLI \`describe-execution\` 看失败在哪个 state。

若将所有逻辑放在单个 Lambda 中、仅用 Step Functions 包一层，并未真正利用编排能力；Step Functions 的价值在于以多步骤、分支和重试组织流程。
