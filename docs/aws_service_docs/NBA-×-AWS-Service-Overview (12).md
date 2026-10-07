---
created: 2026-10-07T15:41:18 (UTC +08:00)
tags: []
source: https://du5imhgxabl0d.cloudfront.net/services
author: 
---

# NBA × AWS Service Overview

> ## Excerpt
> AWS service overview — IaC and cloud-resource reference examples for hackathon participants

---
#### 服务介绍

Amazon EC2（Elastic Compute Cloud）提供可伸缩的虚拟服务器，你可以自选实例规格、操作系统镜像（AMI）、存储和网络。相比 Lambda/容器，EC2 给你对运行环境的完全控制，适合需要常驻进程、特殊软件栈或 GPU 的工作负载。

#### 关键点

-   实例类型决定 CPU/内存/网络配比：通用型（t/m 系列）、计算优化（c 系列）、内存优化（r 系列）、GPU（g/p 系列），按工作负载特征选择。
-   AMI（Amazon Machine Image）是实例的模板：预装了操作系统和软件。Amazon Linux 2023、Ubuntu 都有官方 AMI。
-   SSM Session Manager 可在不开放 22 端口、不管理密钥对的情况下登录实例，通过 IAM 授权并记录会话审计日志。
-   多种计费模式：按需（On-Demand）即用即付、Spot 适合可中断的工作负载、预留实例（RI）与 Savings Plans 面向长期稳定容量。

#### 代码片段 / 命令

CDK 定义：私有子网里的一台 EC2（用 SSM 登录）

```
import * as ec2 from 'aws-cdk-lib/aws-ec2';

new ec2.Instance(this, 'NbaHost', {
  vpc,
  vpcSubnets: { subnetType: ec2.SubnetType.PRIVATE_WITH_EGRESS },
  instanceType: ec2.InstanceType.of(ec2.InstanceClass.T3, ec2.InstanceSize.MICRO),
  machineImage: ec2.MachineImage.latestAmazonLinux2023(),
  ssmSessionPermissions: true, // allow login via Session Manager, no need to open port 22
});
```

#### 常见坑

EC2 按实例运行时长计费，实例处于 running 状态即持续产生费用；不再使用时可 stop（停止计算费用，EBS 卷仍计费）或 terminate（终止并释放）。

安全组默认不放行入站：新建实例连不上，多半是安全组没放行对应端口（或该用 SSM 而不是 SSH）。

实例存储（instance store）是临时存储，实例停止或终止后数据即丢失；需要持久保留的数据存放在 EBS 卷或 S3 中。
