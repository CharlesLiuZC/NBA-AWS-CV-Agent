---
created: 2026-10-07T15:42:26 (UTC +08:00)
tags: []
source: https://du5imhgxabl0d.cloudfront.net/services
author: 
---

# NBA × AWS Service Overview

> ## Excerpt
> AWS service overview — IaC and cloud-resource reference examples for hackathon participants

---
#### 服务介绍

Amazon Simple Storage Service (S3) 是一种对象存储服务，提供业界领先的可扩展性、数据可用性、安全性和性能，可存储和检索任意规模的数据。

#### 关键点

-   S3 存的是对象（key + value + 元数据），没有传统文件系统的目录结构，Console 里看到的『文件夹』其实是 key 里的斜杠前缀，本质是扁平命名空间。
-   存储类型分级（Storage Class）按访问频率付费：S3 Standard（频繁访问）、Standard-IA/One Zone-IA（低频访问）、Glacier 系列（归档，取回有延迟），可用生命周期规则（Lifecycle）自动流转降本。
-   一致性模型是强一致：写入成功后，任何后续的 GET/LIST 都能立刻读到最新数据，不再有 S3 早期版本的『最终一致性』延迟问题。
-   适用场景很广：静态网站托管、数据湖/大数据分析的底层存储、Lambda 处理管道的输入输出、跨区域灾备（S3 Cross-Region Replication）等，是几乎所有 AWS 架构的默认存储层。

#### 代码片段 / 命令

创建桶 + 开启版本控制与默认加密（CLI）

```
aws s3api create-bucket \
  --bucket nba-demo-assets-ACCOUNT_ID \
  --region us-east-1

aws s3api put-bucket-versioning \
  --bucket nba-demo-assets-ACCOUNT_ID \
  --versioning-configuration Status=Enabled

aws s3api put-bucket-encryption \
  --bucket nba-demo-assets-ACCOUNT_ID \
  --server-side-encryption-configuration '{
    "Rules": [{"ApplyServerSideEncryptionByDefault": {"SSEAlgorithm": "aws:kms"}}]
  }'

aws s3 cp ./highlight.mp4 s3://nba-demo-assets-ACCOUNT_ID/videos/highlight.mp4
```

CDK 定义（aws-cdk-lib）

```
import * as s3 from 'aws-cdk-lib/aws-s3';
import { RemovalPolicy, Duration } from 'aws-cdk-lib';

new s3.Bucket(this, 'AssetsBucket', {
  versioned: true,
  encryption: s3.BucketEncryption.S3_MANAGED,
  blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
  lifecycleRules: [
    { transitions: [{ storageClass: s3.StorageClass.INFREQUENT_ACCESS, transitionAfter: Duration.days(30) }] },
  ],
  removalPolicy: RemovalPolicy.RETAIN,
});
```

#### 常见坑

默认不开启版本控制（Versioning）：误删或误覆盖的对象无法恢复，重要数据的桶建议一开始就开启版本控制。

默认加密不是强制项（虽然新桶已默认开启 SSE-S3），如需用自己的 KMS Key 管理加密，要显式配置 Bucket Key 策略，否则每次请求都会额外调用 KMS 产生费用。

Block Public Access 被误关：公开访问设置在账户和桶两级都存在，误关其中一层加上桶策略配置不当，很容易造成数据意外公开。

桶名全局唯一且创建后基本不可改：命名冲突、区域选错都要重建桶再迁移数据，规划命名规范时要提前考虑。
