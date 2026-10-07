---
created: 2026-10-07T15:42:52 (UTC +08:00)
tags: []
source: https://du5imhgxabl0d.cloudfront.net/services
author: 
---

# NBA × AWS Service Overview

> ## Excerpt
> AWS service overview — IaC and cloud-resource reference examples for hackathon participants

---
#### 服务介绍

Amazon Cognito 为 Web 和移动应用提供托管的身份认证、授权和用户管理。User Pool 是用户目录，负责注册、登录、MFA 并签发 JWT；Identity Pool 用身份令牌换取访问 AWS 资源的临时凭证。支持社交登录与 SAML/OIDC 企业身份联合。

#### 关键点

-   User Pool = 用户目录（注册/登录/MFA/找回密码，发 JWT）；Identity Pool = 用 JWT 换临时 AWS 凭证访问 AWS 资源。多数 web app 先用 User Pool。
-   登录成功后 Cognito 发 ID Token / Access Token（JWT），前端带着它调后端，API Gateway 可以直接配 Cognito Authorizer 自动校验。
-   用户密码由 Cognito 托管并以哈希形式存储，应用和管理员都无法读取明文密码。
-   支持社交登录（Google 等）和企业 SSO（SAML/OIDC），也提供内置的 User Pool 用户目录。

#### 代码片段 / 命令

创建 User Pool + App Client（CLI）

```
aws cognito-idp create-user-pool --pool-name nba-demo-users

aws cognito-idp create-user-pool-client \
  --user-pool-id us-east-1_xxxxxxx \
  --client-name nba-web \
  --no-generate-secret \
  --explicit-auth-flows ALLOW_USER_PASSWORD_AUTH ALLOW_REFRESH_TOKEN_AUTH
```

API Gateway 挂 Cognito Authorizer 后，前端带 token 调用

```
curl https://<api-id>.execute-api.us-east-1.amazonaws.com/me \
  -H "Authorization: Bearer <ID_TOKEN>"
```

CDK 定义（aws-cdk-lib）

```
import * as cognito from 'aws-cdk-lib/aws-cognito';

const userPool = new cognito.UserPool(this, 'UserPool', {
  selfSignUpEnabled: true,
  signInAliases: { email: true },
  passwordPolicy: { minLength: 8, requireDigits: true },
});
userPool.addClient('WebClient', {
  authFlows: { userPassword: true },
  generateSecret: false,
});
```

#### 常见坑

App Client 生成了 secret 却在纯前端用：SPA/前端应用要用 \`--no-generate-secret\`，带 secret 的 client 只能用在有后端的场景。

自行实现 JWT 校验容易遗漏签名或过期校验；可使用 API Gateway 的 Cognito Authorizer 或成熟库完成校验。

把 Access Token 和 ID Token 用混：校验用户身份用 ID Token，授权访问资源看 Access Token 的 scope。

MFA 与密码策略保持默认：User Pool 支持配置密码复杂度要求和多因素认证（MFA），可按需启用。
