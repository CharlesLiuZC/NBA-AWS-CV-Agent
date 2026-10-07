---
created: 2026-10-07T15:42:30 (UTC +08:00)
tags: []
source: https://du5imhgxabl0d.cloudfront.net/services
author: 
---

# NBA × AWS Service Overview

> ## Excerpt
> AWS service overview — IaC and cloud-resource reference examples for hackathon participants

---
#### 服务介绍

Amazon Elastic File System (EFS) 是一种全托管的弹性 NFS 文件系统，可供多个 EC2 实例、容器和 Lambda 函数同时挂载访问，容量随存储数据自动伸缩。

#### 关键点

-   EFS vs EBS 的本质区别：EBS 是单实例挂载的块存储（一块卷同一时刻只能挂一台实例），EFS 是基于 NFS 协议的共享文件系统，可以被多个实例/容器/Lambda 同时挂载读写，天然适合共享文件场景。
-   挂载目标（Mount Target）是按可用区（AZ）创建的 ENI：每个要访问 EFS 的 AZ 都需要有一个挂载目标，且挂载目标的安全组要放行 NFS 端口 2049 的入站流量。
-   容量按实际使用量自动伸缩、无需预置，按存储的 GB 和吞吐模式计费；提供 Standard（多 AZ 冗余）和 One Zone（单 AZ，成本更低）两种存储类，也可配置生命周期策略转入 EFS-IA 降本。
-   Lambda 可以直接挂载 EFS 访问点（Access Point）来共享大文件或跨调用持久化状态，突破 Lambda \`/tmp\` 临时存储和部署包大小的限制。

#### 代码片段 / 命令

创建文件系统 + 挂载目标（CLI）

```
aws efs create-file-system \
  --creation-token nba-demo-efs \
  --performance-mode generalPurpose \
  --throughput-mode bursting \
  --encrypted

aws efs create-mount-target \
  --file-system-id fs-0123456789abcdef0 \
  --subnet-id subnet-0123456789abcdef0 \
  --security-groups sg-0123456789abcdef0

# 在 EC2 实例内挂载（需安装 amazon-efs-utils）
sudo mount -t efs fs-0123456789abcdef0:/ /mnt/nba-data
```

CDK 定义（aws-cdk-lib）

```
import * as efs from 'aws-cdk-lib/aws-efs';
import * as ec2 from 'aws-cdk-lib/aws-ec2';

const fileSystem = new efs.FileSystem(this, 'NbaDataFs', {
  vpc,
  performanceMode: efs.PerformanceMode.GENERAL_PURPOSE,
  lifecyclePolicy: efs.LifecyclePolicy.AFTER_30_DAYS,
  encrypted: true,
});

fileSystem.connections.allowDefaultPortFrom(instance); // opens NFS port 2049 from the instance's SG
```

#### 常见坑

挂载超时或连接被拒：几乎总是安全组问题——EFS 挂载目标的安全组需要显式允许来自客户端安全组的 TCP 2049 入站，双向都要检查。

只在一个 AZ 建了挂载目标：跨 AZ 的实例挂载不到（NFS 客户端解析到的 IP 在另一个 AZ 不通），生产环境要为每个用到的 AZ 都建挂载目标。

Bursting 吞吐模式下突发额度用尽：小文件系统在突发信用耗尽后吞吐会被限速，持续高吞吐场景应改用 Provisioned 或 Elastic 吞吐模式。

把 EFS 当块存储用来跑数据库：EFS 的网络文件系统延迟高于本地/EBS 块存储，对延迟敏感的数据库工作负载不合适，这类场景应该用 EBS 或 RDS。
