---
created: 2026-10-07T15:41:33 (UTC +08:00)
tags: []
source: https://du5imhgxabl0d.cloudfront.net/services
author: 
---

# NBA × AWS Service Overview

> ## Excerpt
> AWS service overview — IaC and cloud-resource reference examples for hackathon participants

---
#### 服务介绍

Amazon Lightsail 是一种易于使用的云平台，为构建网站或应用所需的计算、存储、网络能力提供简化的一站式套餐，适合入门场景。

#### 关键点

-   本质是包装过的 EC2 + EBS + 弹性 IP，但把计费和配置打包成固定月费套餐（如 $5/月含 1 vCPU/1GB内存/40GB存储/固定流量），不用像 EC2 一样分别配置和分别计费。
-   提供预置好的应用模板（如 WordPress、Node.js、LAMP）和一键式实例创建，几分钟内即可有一台跑起来的服务器，非常适合个人项目、小型网站、演示环境。
-   与 EC2 的边界：Lightsail 配置选项少、不支持精细的实例类型/网络拓扑定制（如自定义 VPC 子网划分、Placement Group）；需要弹性伸缩、复杂网络架构或与其他 AWS 服务深度集成时应该用 EC2。
-   Lightsail 也提供容器服务（Lightsail Containers）和托管数据库，可以运行容器化应用而不需要接触 ECS/EKS 的复杂概念，是更轻量的容器托管选择。

#### 代码片段 / 命令

创建实例 + 分配静态 IP（CLI）

```
aws lightsail create-instances \
  --instance-names nba-demo-site \
  --availability-zone us-east-1a \
  --blueprint-id amazon_linux_2023 \
  --bundle-id nano_3_0

aws lightsail allocate-static-ip --static-ip-name nba-demo-ip
aws lightsail attach-static-ip \
  --static-ip-name nba-demo-ip \
  --instance-name nba-demo-site
```

打开防火墙端口（CLI）

```
aws lightsail put-instance-public-ports \
  --instance-name nba-demo-site \
  --port-infos fromPort=80,toPort=80,protocol=tcp
```

#### 常见坑

以为 Lightsail 和 EC2 共享安全组：Lightsail 实例用的是独立的“实例防火墙”概念，不是 VPC 安全组，端口开放需要用 \`put-instance-public-ports\` 而不是 EC2 的安全组 API。

流量套餐超出后的费用：每个套餐档位包含固定的数据传输额度，超出后按 GB 计费，长期高流量网站容易超出预期而产生额外费用。

把 Lightsail 当成生产级、高可用架构的基础：Lightsail 实例默认是单可用区、无自动伸缩，需要高可用/弹性伸缩时应迁移到 EC2 + Auto Scaling Group + ALB，而不是在 Lightsail 上硬堆。
