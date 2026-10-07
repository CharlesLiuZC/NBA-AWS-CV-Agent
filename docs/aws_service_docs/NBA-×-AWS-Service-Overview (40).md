---
created: 2026-10-07T15:42:58 (UTC +08:00)
tags: []
source: https://du5imhgxabl0d.cloudfront.net/services
author: 
---

# NBA × AWS Service Overview

> ## Excerpt
> AWS service overview — IaC and cloud-resource reference examples for hackathon participants

---
#### 服务介绍

AWS CloudFormation 让你使用模板文件以声明式方式描述和配置 AWS 资源，实现基础设施的版本控制、可重复部署和跨账号/区域的一致性管理。

#### 关键点

-   核心概念是 Stack：一个 Stack 对应一份模板创建出的一整组资源，作为一个整体统一创建、更新、删除，删除 Stack 默认会删除其管理的所有资源。
-   更新 Stack 前可以先生成 Change Set（变更集），预览这次更新会新增/修改/删除哪些资源，确认无误后再执行，避免直接更新带来的意外影响。
-   CDK（Cloud Development Kit）本质上是 CloudFormation 的上层封装：用 TypeScript/Python 等编程语言写基础设施代码，\`cdk synth\` 编译成 CloudFormation 模板，再交给 CloudFormation 部署。
-   \`aws cloudformation deploy\` 是对『创建/更新 Change Set + 执行』的封装：如果 Stack 不存在会创建，存在则生成变更集并执行，适合脚本化和 CI/CD 场景。

#### 代码片段 / 命令

部署模板（CLI，自动创建或更新）

```
aws cloudformation deploy \
  --template-file template.yaml \
  --stack-name nba-demo-stack \
  --capabilities CAPABILITY_IAM \
  --parameter-overrides Environment=dev
```

生成 + 预览 Change Set（CLI）

```
aws cloudformation create-change-set \
  --stack-name nba-demo-stack \
  --template-body file://template.yaml \
  --change-set-name preview-001

aws cloudformation describe-change-set \
  --stack-name nba-demo-stack \
  --change-set-name preview-001
```

检测配置漂移（CLI）

```
aws cloudformation detect-stack-drift --stack-name nba-demo-stack
aws cloudformation describe-stack-resource-drifts --stack-name nba-demo-stack
```

CDK 部署（等价效果，aws-cdk-lib）

```
import * as s3 from 'aws-cdk-lib/aws-s3';
import { Stack, StackProps } from 'aws-cdk-lib';
import { Construct } from 'constructs';

export class NbaDemoStack extends Stack {
  constructor(scope: Construct, id: string, props?: StackProps) {
    super(scope, id, props);
    new s3.Bucket(this, 'DemoBucket', { versioned: true });
  }
}
// deploy with: cdk deploy NbaDemoStack
```

#### 常见坑

手动改了 Stack 管理的资源（配置漂移）：控制台或 CLI 直接改了 CloudFormation 创建的资源，会导致实际状态和模板不一致，下次更新可能覆盖手动改动或报错，定期跑 \`detect-stack-drift\` 检查。

Stack 卡在 \`UPDATE\_ROLLBACK\_FAILED\` 或 \`DELETE\_FAILED\`：通常是某个资源有外部依赖（如 S3 桶非空无法删除、ENI 被占用），需要先手动清理阻塞资源再继续操作。

创建涉及 IAM 资源的 Stack 忘记加 \`--capabilities\`：模板里有 IAM Role/Policy 等资源时必须显式传 \`CAPABILITY\_IAM\` 或 \`CAPABILITY\_NAMED\_IAM\`，否则部署会被拒绝。

直接更新 Stack 而不看 Change Set：某些更新会触发资源替换（如改了不可变属性），意味着先删除再创建，可能造成数据丢失或短暂中断，重要资源更新前务必先看 Change Set 的 \`Replacement\` 字段。
