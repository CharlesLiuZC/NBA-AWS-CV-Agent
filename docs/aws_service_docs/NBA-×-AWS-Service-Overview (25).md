---
created: 2026-10-07T15:42:05 (UTC +08:00)
tags: []
source: https://du5imhgxabl0d.cloudfront.net/services
author: 
---

# NBA × AWS Service Overview

> ## Excerpt
> AWS service overview — IaC and cloud-resource reference examples for hackathon participants

---
#### 服务介绍

Elastic Load Balancing 自动把进入的流量分发到多个目标（EC2、容器、IP、Lambda），并做健康检查、自动剔除故障实例。它是横向扩展和高可用架构的关键组件。

#### 关键点

-   三种类型：ALB（应用层 / HTTP(S)，支持基于路径和主机的路由）、NLB（网络层 / TCP-UDP，超高性能低延迟）、GWLB（网关层，串接第三方网络设备）。Web 应用绝大多数用 ALB。
-   健康检查（Health Check）决定流量是否发给某个目标：检查失败的目标会被自动摘除，恢复后自动加回。
-   ALB 通过监听器（Listener）+ 规则（Rule）+ 目标组（Target Group）三层组合来路由，可以按 URL 路径把不同请求发到不同后端。
-   ELB 通常和 Auto Scaling 组一起用：负载均衡分发流量，Auto Scaling 按需增减实例，二者配合实现弹性伸缩。

#### 代码片段 / 命令

CDK 定义：面向公网的 ALB + 目标组

```
import * as elbv2 from 'aws-cdk-lib/aws-elasticloadbalancingv2';

const lb = new elbv2.ApplicationLoadBalancer(this, 'NbaAlb', {
  vpc,
  internetFacing: true,
});

const listener = lb.addListener('HttpListener', { port: 80 });
listener.addTargets('AppTargets', {
  port: 8080,
  targets: [asg], // an Auto Scaling group, or EC2/IP targets
  healthCheck: { path: '/health' },
});
```

#### 常见坑

健康检查路径配错：目标一直被判为 unhealthy，流量进不来，先确认后端真的在该路径返回 200。

安全组没放行：ALB 的安全组要允许来自客户端的入站，后端实例的安全组要允许来自 ALB 的入站，两段都要通。

ALB 至少要跨 2 个可用区的子网：只给一个 AZ 的子网会创建失败，这是 ALB 高可用的硬性要求。
