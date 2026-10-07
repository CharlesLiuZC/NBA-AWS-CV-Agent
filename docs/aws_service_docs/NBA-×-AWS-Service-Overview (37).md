---
created: 2026-10-07T15:42:48 (UTC +08:00)
tags: []
source: https://du5imhgxabl0d.cloudfront.net/services
author: 
---

# NBA × AWS Service Overview

> ## Excerpt
> AWS service overview — IaC and cloud-resource reference examples for hackathon participants

---
#### 服务介绍

AWS Secrets Manager 与 AWS Systems Manager Parameter Store 用于集中存储和管理密钥与配置。Secrets Manager 支持密钥自动轮换与细粒度访问控制，Parameter Store 提供分层的参数存储（含加密的 SecureString），运行时按需检索，避免在代码中硬编码敏感信息。

#### 关键点

-   Secrets Manager：专为密钥设计，支持自动轮换、细粒度权限，按密钥数收费；SSM Parameter Store：通用配置存储，SecureString 类型也能存密钥，标准参数免费。
-   非敏感配置可使用 SSM 标准参数（标准参数不额外收费）；数据库密码、第三方 API Key 等敏感值使用 Secrets Manager 或 SSM SecureString。
-   代码里只存『密钥的名字』，运行时用 SDK 拉取真实值，绝不把值写进源码或提交到 git。
-   配合 IAM 最小权限：只给函数读它自己需要的那个 secret 的权限。

#### 代码片段 / 命令

存入 + 读取密钥（CLI）

```
# store
aws secretsmanager create-secret \
  --name nba-demo/balldontlie-key \
  --secret-string '{"apiKey":"xxxxxxxx"}'

# read
aws secretsmanager get-secret-value \
  --secret-id nba-demo/balldontlie-key \
  --query SecretString --output text
```

在 Lambda/代码里运行时拉取（Python）

```
import boto3, json

sm = boto3.client("secretsmanager", region_name="us-east-1")
secret = json.loads(
    sm.get_secret_value(SecretId="nba-demo/balldontlie-key")["SecretString"]
)
api_key = secret["apiKey"]  # the plaintext key never appears in source
```

CDK 定义（aws-cdk-lib）

```
import * as sm from 'aws-cdk-lib/aws-secretsmanager';

const secret = new sm.Secret(this, 'ApiKey', {
  secretName: 'nba-demo/balldontlie-key',
});
// grant the function read access to just this secret (least privilege)
secret.grantRead(fn);
```

#### 常见坑

将 .env、access key 或密码提交进 git 会造成凭证泄露；应通过 .gitignore 排除，并使用 Secrets Manager 管理这些凭证。

给了函数 \`secretsmanager:\*\` 的宽权限：应只允许 \`GetSecretValue\` 且限定到具体 secret ARN。

每次调用都拉密钥：Secrets Manager 按调用计费且有延迟，函数里缓存到内存/复用连接。

轮换后代码还用旧值缓存：开了自动轮换要处理缓存失效。
