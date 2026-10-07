---
created: 2026-10-07T15:42:02 (UTC +08:00)
tags: []
source: https://du5imhgxabl0d.cloudfront.net/services
author: 
---

# NBA × AWS Service Overview

> ## Excerpt
> AWS service overview — IaC and cloud-resource reference examples for hackathon participants

---
#### 服务介绍

Amazon VPC（Virtual Private Cloud）让你在 AWS 上开辟一块逻辑隔离的虚拟网络，自定义 IP 地址范围、子网、路由表和网关。EC2、RDS、Lambda 等资源都运行在 VPC 里，是几乎所有 AWS 架构的网络底座。

#### 关键点

-   公有子网 vs 私有子网：区别在于路由表是否指向 Internet Gateway（IGW）。公有子网的资源可直接访问公网，私有子网通常经 NAT Gateway 出网。
-   安全组（Security Group）是有状态的实例级防火墙（默认拒绝入站、允许出站）；网络 ACL（NACL）是无状态的子网级防火墙，二者可配合使用。
-   跨多个可用区（AZ）部署子网是高可用的基础：每个 AZ 至少一个子网，资源分散部署才能抵御单 AZ 故障。
-   VPC Endpoint 让 VPC 内资源不走公网就能访问 S3、DynamoDB 等 AWS 服务，既省 NAT 流量费又更安全。

#### 代码片段 / 命令

CDK 定义：一个跨 2 个 AZ、含公有/私有子网的 VPC

```
import * as ec2 from 'aws-cdk-lib/aws-ec2';

const vpc = new ec2.Vpc(this, 'NbaVpc', {
  maxAzs: 2,
  natGateways: 1,
  subnetConfiguration: [
    { name: 'public', subnetType: ec2.SubnetType.PUBLIC, cidrMask: 24 },
    { name: 'private', subnetType: ec2.SubnetType.PRIVATE_WITH_EGRESS, cidrMask: 24 },
  ],
});

// Add a Gateway Endpoint for S3 so private subnets reach S3 without a NAT
vpc.addGatewayEndpoint('S3Endpoint', {
  service: ec2.GatewayVpcEndpointAwsService.S3,
});
```

#### 常见坑

NAT Gateway 按创建后的每小时以及处理的每 GB 数据计费，只要存在就持续产生费用，与是否有流量无关；不再需要时需手动删除。

私有子网里的资源连不上外网：检查路由表有没有指向 NAT Gateway，以及 NAT 本身是否在公有子网里。

安全组和 NACL 搞混：安全组有状态（放行入站自动放行对应出站），NACL 无状态（入站出站要分别配），排查连不通时先看安全组。
