---
created: 2026-10-07T15:41:28 (UTC +08:00)
tags: []
source: https://du5imhgxabl0d.cloudfront.net/services
author: 
---

# NBA × AWS Service Overview

> ## Excerpt
> AWS service overview — IaC and cloud-resource reference examples for hackathon participants

---
#### 服务介绍

Amazon Elastic Kubernetes Service (EKS) 是一种全托管的 Kubernetes 服务，负责管理 Kubernetes 控制平面的可用性和可扩展性，让你专注于部署和运行应用。

#### 关键点

-   EKS 只托管控制平面（API Server、etcd 等），数据平面（运行 Pod 的节点）仍需你管理：可选 Managed Node Groups（EC2）、Fargate for EKS（无服务器 Pod）或自建 Karpenter 做节点自动伸缩。
-   身份体系是最容易踩坑的部分：Kubernetes RBAC 和 IAM 是两套独立的权限模型，需要通过 \`aws-auth\` ConfigMap（或新的 EKS Access Entries）把 IAM 身份映射为 Kubernetes 的 用户/组，才能让 \`kubectl\` 命令通过认证。
-   相比 ECS：EKS 是标准 Kubernetes API，能直接用社区的 Helm charts、Operators 和 CI/CD 工具链，代价是概念更多（Pod/Deployment/Service/Ingress）、运维复杂度更高，适合已有 K8s 经验或需要跨云一致性的团队。
-   Pod 间网络由 VPC CNI 插件实现，每个 Pod 会获得一个真实的 VPC IP 地址；子网大小和 ENI 可分配的 IP 数量会直接限制单节点能跑的 Pod 数量。

#### 代码片段 / 命令

创建集群 + 更新 kubeconfig（CLI, eksctl）

```
eksctl create cluster \
  --name nba-demo-cluster \
  --region us-east-1 \
  --nodes 2 \
  --node-type t3.medium

aws eks update-kubeconfig --name nba-demo-cluster --region us-east-1
kubectl get nodes
```

映射 IAM 身份到 Kubernetes RBAC（CLI, eksctl）

```
eksctl create iamidentitymapping \
  --cluster nba-demo-cluster \
  --arn arn:aws:iam::ACCOUNT_ID:role/DevRole \
  --group system:masters \
  --username dev-role
```

CDK 定义（aws-cdk-lib）

```
import * as eks from 'aws-cdk-lib/aws-eks';
import * as ec2 from 'aws-cdk-lib/aws-ec2';

const cluster = new eks.Cluster(this, 'Cluster', {
  version: eks.KubernetesVersion.V1_30,
  vpc,
  defaultCapacity: 2,
  defaultCapacityInstance: ec2.InstanceType.of(ec2.InstanceClass.T3, ec2.InstanceSize.MEDIUM),
});

cluster.awsAuth.addRoleMapping(devRole, {
  groups: ['system:masters'],
});
```

#### 常见坑

aws-auth ConfigMap 配错或被误删：会导致所有 \`kubectl\` 命令返回 \`Unauthorized\`，且很难通过 kubectl 本身修复（因为你已经没权限了）——只能通过创建集群的 IAM 身份（默认拥有 \`system:masters\`）或 EKS Access Entries API 补救。

忘记装 VPC CNI / CoreDNS / kube-proxy 等核心插件（add-ons）：这些不是自动装好的，用 \`eksctl create cluster\` 会带上，但手动建集群（如纯 CDK）需要自己创建 \`eks.CfnAddon\` 或用 \`eksctl utils\` 补装。

子网 IP 不够导致 Pod 调度失败：VPC CNI 给每个 Pod 分配真实 VPC IP，子网太小或 ENI 配额不足会让节点报 \`Insufficient pods\`，需要规划足够大的子网或开启前缀委派（prefix delegation）。

把 EKS 当成免费的：控制平面本身每小时收费（与节点费用分开计算），加上节点、EBS、负载均衡器等费用，成本比单纯 ECS 更容易被低估。
