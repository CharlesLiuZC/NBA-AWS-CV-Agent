---
created: 2026-10-07T15:42:08 (UTC +08:00)
tags: []
source: https://du5imhgxabl0d.cloudfront.net/services
author: 
---

# NBA × AWS Service Overview

> ## Excerpt
> AWS service overview — IaC and cloud-resource reference examples for hackathon participants

---
#### 服务介绍

Amazon CloudFront 是 AWS 的内容分发网络（CDN），把网站、API、视频等内容缓存到全球边缘节点，让用户就近访问，降低延迟、减轻源站压力。常见组合是 S3 静态托管 + CloudFront 分发。

#### 关键点

-   源站（Origin）可以是 S3、ALB、API Gateway 或任意 HTTP 服务器；CloudFront 在边缘缓存响应，命中缓存时不回源。
-   Origin Access Control (OAC) 让 S3 桶只接受来自指定 CloudFront 分发的请求、不对公网开放，从而由 CloudFront 作为唯一访问入口。
-   改了源站内容但用户看到的还是旧的：因为边缘还缓存着旧版本，需要创建缓存失效（Invalidation）或用带版本号的文件名。
-   CloudFront 免费提供 HTTPS 和 AWS 证书（ACM），还能挂 WAF 做边缘防护。

#### 代码片段 / 命令

CDK 定义：私有 S3 + CloudFront（OAC）

```
import * as s3 from 'aws-cdk-lib/aws-s3';
import * as cloudfront from 'aws-cdk-lib/aws-cloudfront';
import * as origins from 'aws-cdk-lib/aws-cloudfront-origins';

const bucket = new s3.Bucket(this, 'SiteBucket', {
  blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
});

new cloudfront.Distribution(this, 'SiteCdn', {
  defaultRootObject: 'index.html',
  defaultBehavior: {
    origin: origins.S3BucketOrigin.withOriginAccessControl(bucket),
    viewerProtocolPolicy: cloudfront.ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
  },
});
```

更新内容后让缓存失效（CLI）

```
aws cloudfront create-invalidation \
  --distribution-id EXXXXXXXXXXXXX \
  --paths "/*"
```

#### 常见坑

内容更新后不失效缓存：用户会长时间看到旧版本，部署静态站后记得对改动路径（或 /\*）做 invalidation。

将 S3 桶设为公有会使内容可被公网直接访问、绕过 CloudFront；使用私有桶 + OAC 时，仅 CloudFront 可读取源桶。

SPA 刷新子路径 404：静态站点要把 403/404 错误响应重定向到 /index.html，否则前端路由的深链接会挂。
