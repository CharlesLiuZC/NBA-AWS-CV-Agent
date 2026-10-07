---
created: 2026-10-07T15:42:19 (UTC +08:00)
tags: []
source: https://du5imhgxabl0d.cloudfront.net/services
author: 
---

# NBA × AWS Service Overview

> ## Excerpt
> AWS service overview — IaC and cloud-resource reference examples for hackathon participants

---
#### 服务介绍

Amazon Aurora Serverless v2 是 Aurora（兼容 MySQL 与 PostgreSQL）的按需自动扩缩容配置，能根据负载在 0.5 ACU 起步的区间内以细粒度实时伸缩，无需管理数据库实例容量，适用于关系型数据、事务与复杂查询场景。

#### 关键点

-   Aurora Serverless v2 按 ACU（Aurora Capacity Unit）自动伸缩，设置 min/max 区间后，容量随负载在区间内自动增减。
-   兼容 MySQL 和 PostgreSQL，现有的 ORM/驱动直接用，迁移成本低。
-   配合 RDS Proxy 做连接池，避免 Lambda 高并发时打爆数据库连接数。
-   需要 pgvector 做向量检索时，Aurora PostgreSQL 也能当 Bedrock KB 的向量库。

#### 代码片段 / 命令

创建 Aurora Serverless v2 集群（CLI 骨架）

```
aws rds create-db-cluster \
  --db-cluster-identifier nba-demo-db \
  --engine aurora-postgresql \
  --engine-mode provisioned \
  --serverless-v2-scaling-configuration MinCapacity=0.5,MaxCapacity=4 \
  --master-username admin \
  --manage-master-user-password

aws rds create-db-instance \
  --db-instance-identifier nba-demo-db-1 \
  --db-cluster-identifier nba-demo-db \
  --db-instance-class db.serverless \
  --engine aurora-postgresql
```

CDK 定义（aws-cdk-lib）

```
import * as rds from 'aws-cdk-lib/aws-rds';
import * as ec2 from 'aws-cdk-lib/aws-ec2';

new rds.DatabaseCluster(this, 'Db', {
  engine: rds.DatabaseClusterEngine.auroraPostgres({
    version: rds.AuroraPostgresEngineVersion.VER_16_4,
  }),
  serverlessV2MinCapacity: 0.5,
  serverlessV2MaxCapacity: 4,
  writer: rds.ClusterInstance.serverlessV2('Writer'),
  vpc,
  credentials: rds.Credentials.fromGeneratedSecret('admin'),
});
```

#### 常见坑

\`--manage-master-user-password\` 会将主用户密码托管到 Secrets Manager 并自动轮换，无需在配置中硬编码密码。

min capacity 设置：Serverless v2 的下限为 0.5 ACU；min capacity 越高，空闲时保留的容量越多，产生的费用也越高。

放在私有子网却忘了让 Lambda 进同一个 VPC：连不上数据库，注意网络可达性。

Lambda 直连不加连接池：高并发下连接数爆掉，用 RDS Proxy。
