---
created: 2026-10-07T15:41:25 (UTC +08:00)
tags: []
source: https://du5imhgxabl0d.cloudfront.net/services
author: 
---

# NBA × AWS Service Overview

> ## Excerpt
> AWS service overview — IaC and cloud-resource reference examples for hackathon participants

---
#### 服务介绍

Amazon Elastic Container Service (ECS) 是一种全托管的容器编排服务，用于运行、停止和管理集群上的 Docker 容器，支持 EC2 或 Fargate 无服务器两种启动方式。

#### 关键点

-   启动类型二选一：Fargate 是无服务器，按任务的 vCPU/内存计费，无需管理底层主机；EC2 launch type 需要自己维护实例（Auto Scaling Group + ECS 代理），适合需要更细粒度成本控制或特殊实例类型（如 GPU）的场景。
-   核心概念层级：Cluster（逻辑分组）→ Task Definition（描述容器镜像/CPU/内存/端口的模板）→ Service（保持指定数量的 Task 常驻运行，可挂 ALB 做负载均衡）→ Task（Task Definition 的一次运行实例）。
-   相比 EKS：ECS 是 AWS 专有的编排模型，概念更少、上手更快，不需要理解 Kubernetes 的 Pod/Deployment/Service 等抽象；EKS 则是标准 Kubernetes，适合已有 K8s 生态或需要跨云可移植性的团队。
-   服务发现和负载均衡：Service 可以直接关联 Application Load Balancer（ALB）做七层路由，也可以用 ECS Service Connect 做服务间的内部通信。

#### 代码片段 / 命令

创建集群 + 注册 Fargate 任务定义（CLI）

```
aws ecs create-cluster --cluster-name nba-demo-cluster

aws ecs register-task-definition \
  --family nba-demo-task \
  --requires-compatibilities FARGATE \
  --network-mode awsvpc \
  --cpu 256 \
  --memory 512 \
  --execution-role-arn arn:aws:iam::ACCOUNT_ID:role/ecsTaskExecutionRole \
  --container-definitions '[{
    "name": "web",
    "image": "public.ecr.aws/nginx/nginx:latest",
    "portMappings": [{"containerPort": 80, "protocol": "tcp"}]
  }]'
```

创建 Fargate Service（CLI）

```
aws ecs create-service \
  --cluster nba-demo-cluster \
  --service-name nba-demo-service \
  --task-definition nba-demo-task \
  --desired-count 2 \
  --launch-type FARGATE \
  --network-configuration '{
    "awsvpcConfiguration": {
      "subnets": ["subnet-XXXX"],
      "securityGroups": ["sg-XXXX"],
      "assignPublicIp": "ENABLED"
    }
  }'
```

CDK 定义（aws-cdk-lib）

```
import * as ecs from 'aws-cdk-lib/aws-ecs';
import * as ecsPatterns from 'aws-cdk-lib/aws-ecs-patterns';

const cluster = new ecs.Cluster(this, 'Cluster', { vpc });

new ecsPatterns.ApplicationLoadBalancedFargateService(this, 'Service', {
  cluster,
  cpu: 256,
  memoryLimitMiB: 512,
  desiredCount: 2,
  taskImageOptions: {
    image: ecs.ContainerImage.fromRegistry('public.ecr.aws/nginx/nginx:latest'),
    containerPort: 80,
  },
});
```

#### 常见坑

Fargate 的 CPU/内存组合不是任意值：只能从固定的档位组合中选择（如 256 CPU units 只能配 512MB/1GB/2GB 内存），传入不支持的组合会在注册任务定义时直接报错。

任务执行角色（Execution Role）和任务角色（Task Role）搞混：Execution Role 是 ECS 代理拉镜像、写日志用的（挂 \`AmazonECSTaskExecutionRolePolicy\`）；Task Role 才是容器内业务代码访问其他 AWS 服务（如 S3、DynamoDB）用的权限。

Fargate 任务用 \`awsvpc\` 网络模式必须配安全组和子网，且需要出网访问（拉取 ECR 镜像）；私有子网里跑 Fargate 要配 NAT Gateway 或 VPC Endpoint，否则任务卡在 PENDING 无法启动。

EC2 launch type 下容器数量超出实例可用资源：ECS 调度器会因资源不足而无法放置任务，需要关注实例的 CPU/内存预留和容器请求量是否匹配。
