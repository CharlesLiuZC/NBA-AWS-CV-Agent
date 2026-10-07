---
created: 2026-10-07T15:43:08 (UTC +08:00)
tags: []
source: https://du5imhgxabl0d.cloudfront.net/services
author: 
---

# NBA × AWS Service Overview

> ## Excerpt
> AWS service overview — IaC and cloud-resource reference examples for hackathon participants

---
#### 服务介绍

AWS Security Token Service (STS) 用于请求具有有限时效和权限的临时安全凭证，常用于角色扮演（AssumeRole）、跨账号访问和联合身份登录场景。

#### 关键点

-   \`AssumeRole\` 是核心 API：调用者临时『变成』另一个 IAM 角色，拿到该角色的权限，返回的临时凭证（AccessKeyId/SecretAccessKey/SessionToken）默认有效期 1 小时，可配置在 15 分钟到 12 小时之间。
-   角色的信任策略（Trust Policy）决定『谁可以扮演这个角色』，权限策略（Permission Policy）决定『扮演后能做什么』——两者是分开配置的两个独立层面。
-   跨账号访问的典型模式：账号 A 的角色信任策略里把账号 B 设为可信 Principal，账号 B 的用户/角色调用 \`sts:AssumeRole\` 拿到账号 A 角色的临时凭证，无需共享长期密钥。
-   还有 \`AssumeRoleWithWebIdentity\`（联合身份，如 EKS IRSA、移动/Web 应用登录）和 \`GetSessionToken\`（给 IAM 用户自己的凭证加临时 MFA 会话）等变体 API。

#### 代码片段 / 命令

扮演角色获取临时凭证（CLI）

```
aws sts assume-role \
  --role-arn arn:aws:iam::ACCOUNT_ID:role/nba-demo-cross-account-role \
  --role-session-name nba-demo-session \
  --duration-seconds 3600
```

用临时凭证导出环境变量并调用其他服务（CLI）

```
CREDS=$(aws sts assume-role \
  --role-arn arn:aws:iam::ACCOUNT_ID:role/nba-demo-cross-account-role \
  --role-session-name nba-demo-session)

export AWS_ACCESS_KEY_ID=$(echo $CREDS | jq -r .Credentials.AccessKeyId)
export AWS_SECRET_ACCESS_KEY=$(echo $CREDS | jq -r .Credentials.SecretAccessKey)
export AWS_SESSION_TOKEN=$(echo $CREDS | jq -r .Credentials.SessionToken)

aws s3 ls
```

CDK 定义：允许另一账号扮演角色（aws-cdk-lib）

```
import * as iam from 'aws-cdk-lib/aws-iam';

const crossAccountRole = new iam.Role(this, 'CrossAccountRole', {
  assumedBy: new iam.AccountPrincipal('222233334444'), // trusted account B
  maxSessionDuration: Duration.hours(1),
});
crossAccountRole.addToPolicy(new iam.PolicyStatement({
  actions: ['s3:GetObject'],
  resources: ['arn:aws:s3:::nba-demo-bucket/*'],
}));
```

#### 常见坑

只配了信任策略却报 \`AccessDenied\`：\`AssumeRole\` 成功不代表拿到的临时凭证有权限做具体操作，还需要目标角色本身挂了对应的权限策略——信任策略和权限策略缺一不可。

信任策略配置过宽：把 Principal 写成 \`"\*"\` 或忽略 \`sts:ExternalId\` 条件，会让任何人都能扮演该角色，第三方跨账号场景务必加 \`ExternalId\` 防止『混淆代理人』攻击。

临时凭证过期后没有自动刷新：长时间运行的进程如果一次性拿了临时凭证就不再刷新，1 小时后所有调用会开始报 \`ExpiredToken\`，需要在过期前主动重新 \`AssumeRole\`。

角色链（Role Chaining）叠加会话时长限制：通过一个已扮演的角色再去扮演另一个角色时，最长会话时长被限制在 1 小时，无法用 \`--duration-seconds\` 设更长。
