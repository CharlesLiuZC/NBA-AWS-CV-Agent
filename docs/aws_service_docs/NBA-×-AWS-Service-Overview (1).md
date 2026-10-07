---
created: 2026-10-07T15:40:09 (UTC +08:00)
tags: []
source: https://du5imhgxabl0d.cloudfront.net/services
author: 
---

# NBA × AWS Service Overview

> ## Excerpt
> AWS service overview — IaC and cloud-resource reference examples for hackathon participants

---
#### 服务介绍

AWS CLI 是操作 AWS 服务的统一命令行工具，通过命令创建、查询和删除各类云资源。命令可复现、可版本控制、可写入脚本，是最基础的一种基础设施即代码（IaC）方式，也是理解 CDK / CloudFormation 的起点。

#### 关键点

-   IaC 的本质不是某个具体工具，而是『资源的创建过程可以被重复执行、被版本控制』。CLI 脚本就是最朴素的 IaC，CDK/CloudFormation 只是加了声明式和状态管理。
-   几乎所有 \`create-\*\` 命令都有对应的 \`describe-\*\`/\`list-\*\`（查询）和 \`delete-\*\`（销毁），养成『创建后立刻查询确认』的习惯。
-   善用 \`--query\`（JMESPath）和 \`--output table/json\` 从命令输出里精确取值，写脚本串联多个步骤时非常关键（比如取到刚创建资源的 ARN 传给下一条命令）。
-   云资源在存续期间会持续计费；不再需要时应删除。可编写配套的清理脚本或为资源打 tag，以便批量识别和清理。

#### 代码片段 / 命令

创建 S3 桶 + 上传文件

```
aws s3 mb s3://nba-demo-bucket-$(date +%s)
aws s3 cp ./data.json s3://nba-demo-bucket-xxxx/data.json
aws s3 ls s3://nba-demo-bucket-xxxx/
```

创建 EC2 实例（最小可用）

```
aws ec2 run-instances \
  --image-id ami-xxxxxxxx \
  --instance-type t3.micro \
  --key-name my-keypair \
  --security-group-ids sg-xxxxxxxx \
  --subnet-id subnet-xxxxxxxx \
  --tag-specifications 'ResourceType=instance,Tags=[{Key=Project,Value=nba-demo}]'
```

用 tag 批量查询并清理演示资源

```
aws resourcegroupstaggingapi get-resources \
  --tag-filters Key=Project,Values=nba-demo \
  --query 'ResourceTagMappingList[].ResourceARN'

aws ec2 terminate-instances --instance-ids i-xxxxxxxxxxxxxxxxx
```

CDK 定义（等价的 S3 桶，aws-cdk-lib）

```
import { RemovalPolicy } from 'aws-cdk-lib';
import * as s3 from 'aws-cdk-lib/aws-s3';

new s3.Bucket(this, 'Bucket', {
  blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
  encryption: s3.BucketEncryption.S3_MANAGED,
  enforceSSL: true,
  versioned: true,
  removalPolicy: RemovalPolicy.RETAIN,
});
```

#### 常见坑

S3 桶名全局唯一：不能和任何 AWS 账号下的已有桶名重复，建议加时间戳或随机后缀，命名冲突是新手最常踩的坑。

为资源统一打 \`Project=xxx\` 等标签后，可通过 Resource Groups Tagging API 按标签批量查询和管理这些资源。

EC2 忘记配安全组入站规则：实例能创建成功但连不上，检查安全组是否开放了对应端口（如 22/SSH、80/HTTP）。

命令报 \`UnauthorizedOperation\` / \`AccessDenied\`：先用 \`aws sts get-caller-identity\` 确认当前用什么身份在操作，再检查该身份的 IAM 权限，而不是反复重试命令本身。
