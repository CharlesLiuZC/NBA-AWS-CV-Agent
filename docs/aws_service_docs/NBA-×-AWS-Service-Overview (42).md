---
created: 2026-10-07T15:43:05 (UTC +08:00)
tags: []
source: https://du5imhgxabl0d.cloudfront.net/services
author: 
---

# NBA × AWS Service Overview

> ## Excerpt
> AWS service overview — IaC and cloud-resource reference examples for hackathon participants

---
#### 服务介绍

Amazon Elastic Container Registry (ECR) 是一种全托管的容器镜像仓库服务，用于安全存储、管理和部署 Docker 镜像，并与 ECS、EKS 等编排服务无缝集成。

#### 关键点

-   标准流程：\`docker build\` 打镜像 → \`docker tag\` 打上 ECR 仓库地址标签 → \`docker push\` 推送；拉取时先用 \`get-login-password\` 获取临时登录令牌，再 \`docker login\` 认证。
-   ECR 登录令牌通过 \`aws ecr get-login-password\` 获取，有效期 12 小时，过期后需要重新获取，不能长期复用。
-   生命周期策略（Lifecycle Policy）可以按规则自动清理旧镜像（如只保留最近 10 个标记为 \`prod\` 的镜像），避免仓库无限增长导致存储成本上升。
-   跨账号访问需要在仓库上配置资源策略（Repository Policy），授予其他账号 \`ecr:GetDownloadUrlForLayer\`、\`ecr:BatchGetImage\` 等拉取权限，而不是共享 IAM 用户凭证。

#### 代码片段 / 命令

登录 + 构建 + 推送镜像（CLI + Docker）

```
aws ecr get-login-password --region us-east-1 \
  | docker login --username AWS --password-stdin ACCOUNT_ID.dkr.ecr.us-east-1.amazonaws.com

aws ecr create-repository --repository-name nba-demo-app

docker build -t nba-demo-app .
docker tag nba-demo-app:latest ACCOUNT_ID.dkr.ecr.us-east-1.amazonaws.com/nba-demo-app:latest
docker push ACCOUNT_ID.dkr.ecr.us-east-1.amazonaws.com/nba-demo-app:latest
```

配置生命周期策略（CLI）

```
aws ecr put-lifecycle-policy \
  --repository-name nba-demo-app \
  --lifecycle-policy-text '{
    "rules": [{
      "rulePriority": 1,
      "selection": {"tagStatus": "untagged", "countType": "sinceImagePushed", "countUnit": "days", "countNumber": 14},
      "action": {"type": "expire"}
    }]
  }'
```

CDK 定义（aws-cdk-lib）

```
import * as ecr from 'aws-cdk-lib/aws-ecr';

const repo = new ecr.Repository(this, 'NbaDemoApp', {
  repositoryName: 'nba-demo-app',
  imageScanOnPush: true,
});
repo.addLifecycleRule({ maxImageCount: 10, tagStatus: ecr.TagStatus.TAGGED, tagPrefixList: ['prod'] });
```

#### 常见坑

登录令牌过期后继续用旧的 push/pull：\`get-login-password\` 拿到的令牌 12 小时后失效，CI/CD 流水线里要在每次构建时重新登录，而不是复用缓存的凭证。

跨账号拉取镜像报 \`AccessDenied\`：只配了对方账号的 IAM 权限但没在 ECR 仓库上配置 Repository Policy（或反过来），两边都要配置才能跨账号拉取成功。

镜像标签当成不可变版本号用：\`latest\` 或任意标签可以被覆盖推送，生产部署应该用不可变的镜像摘要（digest）或语义化版本标签固定引用，避免『同一个 tag 指向了不同镜像』的问题。

没配生命周期策略导致镜像无限堆积：镜像存储按 GB 计费，长期运行的仓库如果不清理旧镜像，存储成本会持续增长。
