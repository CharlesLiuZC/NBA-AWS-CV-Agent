---
created: 2026-10-07T15:42:11 (UTC +08:00)
tags: []
source: https://du5imhgxabl0d.cloudfront.net/services
author: 
---

# NBA × AWS Service Overview

> ## Excerpt
> AWS service overview — IaC and cloud-resource reference examples for hackathon participants

---
#### 服务介绍

Amazon ElastiCache Serverless 是一种无服务器缓存，可在一分钟内创建缓存，并根据应用流量自动扩缩容、按实际用量计费。兼容 Valkey、Redis OSS 与 Memcached，适用于缓存、会话存储、排行榜、限流等低延迟场景。

#### 关键点

-   ElastiCache Serverless 支持 Valkey（Redis 开源分支）和 Redis OSS 两种引擎，选 Valkey 更省成本、AWS 主推。
-   创建时不需要指定节点类型/分片数，只需要给一个用量上限（GB / ECPU）做护栏，避免意外超支。
-   默认只能从同 VPC 内访问（走 Security Group），本地调试要么用同 VPC 里的 EC2/Lambda 中转，要么临时开一个公网跳板机，不要为了方便直接对公网开放。
-   连接串是 TLS 的 endpoint，客户端要开启 TLS（\`rediss://\`），端口默认 6379。

#### 代码片段 / 命令

创建 Serverless 缓存（CLI）

```
aws elasticache create-serverless-cache \
  --serverless-cache-name nba-demo-cache \
  --engine valkey \
  --major-engine-version 7 \
  --cache-usage-limits '{
    "DataStorage": {"Maximum": 2, "Unit": "GB"},
    "ECPUPerSecond": {"Maximum": 5000}
  }' \
  --security-group-ids sg-xxxxxxxx \
  --subnet-ids subnet-aaa subnet-bbb
```

查询 endpoint

```
aws elasticache describe-serverless-caches \
  --serverless-cache-name nba-demo-cache \
  --query 'ServerlessCaches[0].Endpoint'
```

Python 客户端连接（valkey-py / redis-py 均可）

```
import redis

r = redis.Redis(
    host="nba-demo-cache-xxxx.serverless.xxx.cache.amazonaws.com",
    port=6379,
    ssl=True,
    decode_responses=True,
)
r.set("team:lakers:score", "88")
print(r.get("team:lakers:score"))
```

CDK 定义（aws-cdk-lib）

```
import * as elasticache from 'aws-cdk-lib/aws-elasticache';

new elasticache.CfnServerlessCache(this, 'Cache', {
  engine: 'valkey',
  serverlessCacheName: 'nba-demo-cache',
  majorEngineVersion: '7',
  cacheUsageLimits: {
    dataStorage: { maximum: 2, unit: 'GB' },
    ecpuPerSecond: { maximum: 5000 },
  },
  securityGroupIds: ['sg-xxxxxxxx'],
  subnetIds: ['subnet-aaa', 'subnet-bbb'],
});
```

#### 常见坑

未设置 CacheUsageLimits：不设置时会使用默认上限；可显式指定一个较小的用量上限以限制资源消耗。

本地直接连接失败：99% 是网络问题——Serverless Cache 没有公网访问，需要在同 VPC 内的计算资源里连，或者用 SSM 端口转发做临时隧道。

用了 \`redis://\` 而不是 \`rediss://\`：ElastiCache Serverless 强制 TLS，客户端不开 TLS 会直接连接失败或超时。

删不掉：确认没有其他资源（比如 Lambda 的 VPC ENI）还占用着同一个安全组/子网导致依赖报错，若有先清理再删缓存。
