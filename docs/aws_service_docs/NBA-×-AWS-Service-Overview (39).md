---
created: 2026-10-07T15:42:55 (UTC +08:00)
tags: []
source: https://du5imhgxabl0d.cloudfront.net/services
author: 
---

# NBA × AWS Service Overview

> ## Excerpt
> AWS service overview — IaC and cloud-resource reference examples for hackathon participants

---
#### 服务介绍

AWS Identity and Access Management (IAM) 用于安全地控制对 AWS 服务和资源的访问。最小权限原则指仅授予完成任务所必需的权限，其常见做法包括：收窄策略中的 Action 与 Resource 范围、使用 IAM 角色获取临时凭证而非长期访问密钥、避免使用通配的 \`\*\` 权限。

#### 关键点

-   IAM Role 面向 Lambda/EC2 等服务提供临时凭证，服务间调用通过角色信任关系授权，无需分发和存储长期 Access Key。
-   策略里 \`Action\` 和 \`Resource\` 都要收窄：别写 \`"Action": "s3:\*"\` / \`"Resource": "\*"\`，写具体到 \`s3:GetObject\` + 具体 bucket ARN。
-   用 IAM Access Analyzer / 策略模拟器检查是否过宽；CDK 的 \`grantRead()\` 等方法会自动生成最小权限策略。
-   硬编码凭证或使用通配 \`\*\` 的宽泛策略会显著扩大权限暴露面，与最小权限原则相悖。

#### 代码片段 / 命令

最小权限策略示例（只读一个具体桶）

```
{
  "Version": "2012-10-17",
  "Statement": [{
    "Effect": "Allow",
    "Action": ["s3:GetObject"],
    "Resource": "arn:aws:s3:::nba-demo/*"
  }]
}
```

CDK 里用 grant 方法自动生成最小权限

```
// grant this Lambda read access to just this table; CDK narrows action + resource
table.grantReadData(fn);
bucket.grantRead(fn);
```

#### 常见坑

使用 \`AdministratorAccess\` / \`"\*"\` 会授予远超实际需要的权限，扩大安全风险。

分发长期 Access Key 会带来凭证泄露风险；能使用 IAM Role 的场景通过角色获取临时凭证，且不应将 key 提交进 git。

策略写太死导致函数跑不起来：先按最小给，遇到 AccessDenied 看报错缺哪个 action 再精确补，而不是直接放开成 \`\*\`。

最小权限体现在 IAM 策略文件或 CDK 代码中实际授予的 action 与 resource 范围，而非仅在文档中声明。
