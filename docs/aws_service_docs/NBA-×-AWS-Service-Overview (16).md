---
created: 2026-10-07T15:41:30 (UTC +08:00)
tags: []
source: https://du5imhgxabl0d.cloudfront.net/services
author: 
---

# NBA × AWS Service Overview

> ## Excerpt
> AWS service overview — IaC and cloud-resource reference examples for hackathon participants

---
#### 服务介绍

AWS Batch 可以让你在 AWS 上高效运行成百上千个批量计算任务，自动为提交的批处理作业动态配置最优数量和类型的计算资源。

#### 关键点

-   核心概念层级：Job Definition（描述容器镜像、vCPU/内存、命令的模板）→ Job Queue（作业排队等待调度，可设优先级）→ Compute Environment（实际执行作业的资源池，可用 Fargate、EC2 按需或 Spot）。
-   本质是 ECS/Fargate 之上的调度层：Batch 负责根据队列里的作业需求自动伸缩 Compute Environment，并处理排队、重试、依赖关系（Job Dependencies）和数组作业（Array Jobs，批量提交相似参数的任务）。
-   与 Lambda/Step Functions 的区别：Batch 面向长时间运行、资源密集的计算任务（如渲染、基因组分析、ETL），没有 Lambda 15 分钟的执行时长限制，且可以直接用 GPU 实例。
-   使用 EC2 类型 Compute Environment 时可选 Spot，通过 \`allocationStrategy: SPOT\_CAPACITY\_OPTIMIZED\` 大幅降低成本，适合可中断、可重试的批处理场景。

#### 代码片段 / 命令

创建 Fargate 计算环境 + 队列 + 提交作业（CLI）

```
aws batch create-compute-environment \
  --compute-environment-name nba-demo-ce \
  --type MANAGED \
  --compute-resources '{
    "type": "FARGATE",
    "maxvCpus": 16,
    "subnets": ["subnet-XXXX"],
    "securityGroupIds": ["sg-XXXX"]
  }'

aws batch create-job-queue \
  --job-queue-name nba-demo-queue \
  --priority 1 \
  --compute-environment-order order=1,computeEnvironment=nba-demo-ce

aws batch register-job-definition \
  --job-definition-name nba-demo-job \
  --type container \
  --platform-capabilities FARGATE \
  --container-properties '{
    "image": "public.ecr.aws/docker/library/busybox:latest",
    "command": ["echo", "processing NBA stats"],
    "resourceRequirements": [
      {"type": "VCPU", "value": "0.25"},
      {"type": "MEMORY", "value": "512"}
    ],
    "executionRoleArn": "arn:aws:iam::ACCOUNT_ID:role/ecsTaskExecutionRole"
  }'

aws batch submit-job \
  --job-name analyze-game-log \
  --job-queue nba-demo-queue \
  --job-definition nba-demo-job
```

CDK 定义（aws-cdk-lib）

```
import * as batch from 'aws-cdk-lib/aws-batch';
import * as ecs from 'aws-cdk-lib/aws-ecs';

const jobDef = new batch.EcsJobDefinition(this, 'JobDef', {
  container: new batch.EcsFargateContainerDefinition(this, 'Container', {
    image: ecs.ContainerImage.fromRegistry('public.ecr.aws/docker/library/busybox:latest'),
    command: ['echo', 'processing NBA stats'],
    cpu: 0.25,
    memory: Size.mebibytes(512),
  }),
});

const computeEnv = new batch.FargateComputeEnvironment(this, 'ComputeEnv', { vpc });

new batch.JobQueue(this, 'JobQueue', {
  computeEnvironments: [{ computeEnvironment: computeEnv, order: 1 }],
});
```

#### 常见坑

vCPU/内存组合不匹配平台要求：Fargate 类型的 Job Definition 必须使用和 ECS Fargate 相同的合法档位组合（如 0.25 vCPU 只能配 512MB/1GB/2GB），配错会在提交作业时报错。

作业一直卡在 RUNNABLE 状态：常见原因是 Compute Environment 的 maxvCpus 太小、子网没有出网路径拉取镜像，或者作业请求的资源超过了计算环境实例类型能提供的上限。

EC2 类型 Compute Environment 忘了配 Spot 中断处理：Spot 实例被回收会导致作业中断，Batch 会自动重新调度，但作业本身需要具备幂等性/可重试性，否则数据会不一致。

把 Batch 当成通用容器运行平台：Batch 的调度延迟（分钟级）不适合低延迟请求响应场景，实时/交互式服务应该用 ECS/EKS 而不是 Batch。
