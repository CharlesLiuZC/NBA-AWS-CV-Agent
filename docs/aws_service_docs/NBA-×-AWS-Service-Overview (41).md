---
created: 2026-10-07T15:43:02 (UTC +08:00)
tags: []
source: https://du5imhgxabl0d.cloudfront.net/services
author: 
---

# NBA × AWS Service Overview

> ## Excerpt
> AWS service overview — IaC and cloud-resource reference examples for hackathon participants

---
#### 服务介绍

AWS Systems Manager 提供统一的界面来查看和控制 AWS 基础设施，涵盖会话管理（Session Manager）、参数存储（Parameter Store）、补丁管理等能力，简化混合云环境的运维。

#### 关键点

-   Session Manager 让你无需开放 22/3389 端口、无需管理 SSH 密钥对即可登录 EC2 实例或托管节点，所有会话通过 IAM 鉴权并可选记录到 S3/CloudWatch Logs 做审计。
-   Parameter Store 是集中式的配置和密钥存储，支持字符串、字符串列表和加密的 SecureString（依托 KMS），常用于存数据库连接串、API Key 等配置，供应用运行时读取。
-   实例要接受 SSM 管理，必须满足三个条件：装有 SSM Agent（新版 AMI 通常预装）、绑定具备 \`AmazonSSMManagedInstanceCore\` 权限的 IAM 角色、网络能连通 SSM 服务端点（公网或 VPC Endpoint）。
-   Run Command 可以对一批实例批量执行 Shell/PowerShell 命令而不用逐台登录；Patch Manager 基于此自动化补丁扫描和安装。

#### 代码片段 / 命令

通过 Session Manager 登录实例（CLI）

```
aws ssm start-session --target i-0123456789abcdef0
```

写入 / 读取 Parameter Store（CLI）

```
aws ssm put-parameter \
  --name "/nba-demo/db/connection-string" \
  --value "postgres://user:pass@host:5432/nba" \
  --type SecureString

aws ssm get-parameter \
  --name "/nba-demo/db/connection-string" \
  --with-decryption
```

CDK 定义：为实例挂 SSM 权限（aws-cdk-lib）

```
import * as ec2 from 'aws-cdk-lib/aws-ec2';

const instance = new ec2.Instance(this, 'NbaHost', {
  vpc,
  instanceType: ec2.InstanceType.of(ec2.InstanceClass.T3, ec2.InstanceSize.MICRO),
  machineImage: ec2.MachineImage.latestAmazonLinux2023(),
  ssmSessionPermissions: true, // attaches AmazonSSMManagedInstanceCore automatically
});
```

#### 常见坑

实例在 Fleet Manager 里显示不出来：多半是缺 IAM 角色（没挂 \`AmazonSSMManagedInstanceCore\`）、SSM Agent 版本太旧或未运行、或网络访问不了 SSM 端点（私有子网需要配置 VPC Endpoint 或 NAT）。

把普通字符串参数当密钥用：\`String\` 类型明文存储，敏感信息（密码、Token）必须用 \`SecureString\` 类型，读取时要带 \`--with-decryption\` 才能拿到解密后的值。

Parameter Store 标准层级（Standard tier）有参数数量和大小限制（4KB），大量参数或大配置文件应该用 Advanced tier 或改存 S3 / Secrets Manager。

Session Manager 会话不会自动记账号级审计日志：需要在 Session Manager 首选项里显式配置 S3 桶或 CloudWatch Logs 输出，否则会话记录默认不落盘。
