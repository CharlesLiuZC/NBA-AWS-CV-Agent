---
created: 2026-10-07T15:39:57 (UTC +08:00)
tags: []
source: https://du5imhgxabl0d.cloudfront.net/services
author: 
---

# NBA × AWS Service Overview

> ## Excerpt
> AWS service overview — IaC and cloud-resource reference examples for hackathon participants

---
#### 服务介绍

AWS Cloud Development Kit (CDK) 是一个开源框架，允许用 TypeScript、Python、Java、Go 等编程语言定义云基础设施，并通过 AWS CloudFormation 进行部署。它提供 L1/L2/L3 三层构造抽象，支持 diff 预览、一键部署与销毁。

#### 关键点

-   CDK 不是新的资源类型，而是『代码生成 CloudFormation 模板』的工具：\`cdk synth\` 生成模板，\`cdk deploy\` 实际下发变更集并应用。
-   核心概念是 \`App → Stack → Construct\` 三层：一个 \`App\` 可以包含多个 \`Stack\`（对应一个 CloudFormation 堆栈），\`Stack\` 里组合各种 \`Construct\`（L1 贴近原生资源，L2/L3 是更高层的抽象，带了合理默认值）。
-   部署前先跑 \`cdk diff\` 看清楚这次会新增/修改/删除哪些资源，避免『一键部署』变成『一键误删』。
-   \`cdk destroy\` 会依据同一份代码销毁其管理的资源，相比手写清理脚本更不容易遗漏资源。

#### 代码片段 / 命令

初始化项目（TypeScript）

```
mkdir nba-demo-cdk && cd nba-demo-cdk
cdk init app --language typescript
npm install
```

定义一个 DynamoDB 表 + Lambda（lib/nba-demo-cdk-stack.ts）

```
import * as cdk from "aws-cdk-lib";
import * as dynamodb from "aws-cdk-lib/aws-dynamodb";
import * as lambda from "aws-cdk-lib/aws-lambda";

export class NbaDemoCdkStack extends cdk.Stack {
  constructor(scope: cdk.App, id: string, props?: cdk.StackProps) {
    super(scope, id, props);

    const table = new dynamodb.Table(this, "ShotsTable", {
      partitionKey: { name: "gameId", type: dynamodb.AttributeType.STRING },
      sortKey: { name: "shotId", type: dynamodb.AttributeType.STRING },
      billingMode: dynamodb.BillingMode.PAY_PER_REQUEST,
      removalPolicy: cdk.RemovalPolicy.DESTROY, // table is destroyed when the stack is deleted
    });

    const fn = new lambda.Function(this, "HelloFn", {
      runtime: lambda.Runtime.PYTHON_3_12,
      handler: "handler.handler",
      code: lambda.Code.fromAsset("lambda"),
      environment: { TABLE_NAME: table.tableName },
    });

    table.grantReadWriteData(fn);
  }
}
```

预览变更 + 部署 + 销毁

```
cdk bootstrap    # one-time per account/region
cdk diff          # preview what will be created/changed
cdk deploy        # deploy (confirms IAM-related changes)
cdk destroy       # tear down every resource in this stack
```

#### 常见坑

忘记 \`cdk bootstrap\`：新账号/新区域第一次部署会报错要求先 bootstrap，这一步会创建 CDK 自用的 S3 桶和几个基础角色，只需要做一次。

\`RemovalPolicy\` 默认是 \`RETAIN\`：像 DynamoDB 表这类有状态资源，删除 Stack 时默认不会删除资源本身（以防止误删数据）；设为 \`DESTROY\` 时才会随 Stack 一并删除。

改了 Construct 属性却看不到生效：CDK 是声明式的，\`cdk deploy\` 才会真正下发变更，光改代码不 deploy 不会影响线上资源。

将 CDK 管理的资源与在控制台手动修改的资源混用时，CloudFormation 会将其视为漂移（drift），后续 \`cdk deploy\`/\`destroy\` 可能与实际状态不一致；在资源的整个生命周期内通过单一方式管理可避免漂移。
