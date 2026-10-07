---
created: 2026-10-07T15:42:33 (UTC +08:00)
tags: []
source: https://du5imhgxabl0d.cloudfront.net/services
author: 
---

# NBA × AWS Service Overview

> ## Excerpt
> AWS service overview — IaC and cloud-resource reference examples for hackathon participants

---
#### 服务介绍

Amazon Relational Database Service (RDS) 是一种全托管的关系型数据库服务，支持 MySQL、PostgreSQL、MariaDB、Oracle、SQL Server 等多种引擎，自动处理备份、补丁和扩展等运维工作。

#### 关键点

-   引擎选择要结合生态和授权成本：MySQL/PostgreSQL/MariaDB 开源免授权费，Oracle/SQL Server 需要商业授权（或用 License Included）；Aurora 是 AWS 自研的 MySQL/PostgreSQL 兼容引擎，性能和可用性更高但价格也更高。
-   Multi-AZ 部署会在另一个可用区维护一个同步复制的备用实例，主实例故障时自动切换（Failover），提升可用性但不能横向扩展读性能——要扩展读吞吐应加只读副本（Read Replica）。
-   备份分两种：自动备份（Automated Backup，在指定的备份窗口内做，保留期内可做任意时间点恢复 PITR）和手动快照（Manual Snapshot，长期保留、不受保留期限制）。
-   默认部署在私有子网、不开放公网访问（Publicly Accessible 默认为 false），需要通过同 VPC 内的应用、跳板机或 VPN/Direct Connect 访问，这是设计上的安全默认值，不是 bug。

#### 代码片段 / 命令

创建 Multi-AZ PostgreSQL 实例（CLI）

```
aws rds create-db-instance \
  --db-instance-identifier nba-demo-db \
  --db-instance-class db.t3.micro \
  --engine postgres \
  --engine-version 16.4 \
  --master-username nbaadmin \
  --master-user-password "CHANGE_ME_STRONG_PASSWORD" \
  --allocated-storage 20 \
  --multi-az \
  --no-publicly-accessible \
  --backup-retention-period 7 \
  --vpc-security-group-ids sg-0123456789abcdef0
```

CDK 定义（aws-cdk-lib）

```
import * as rds from 'aws-cdk-lib/aws-rds';
import * as ec2 from 'aws-cdk-lib/aws-ec2';

new rds.DatabaseInstance(this, 'NbaDb', {
  vpc,
  vpcSubnets: { subnetType: ec2.SubnetType.PRIVATE_ISOLATED },
  engine: rds.DatabaseInstanceEngine.postgres({ version: rds.PostgresEngineVersion.VER_16_4 }),
  instanceType: ec2.InstanceType.of(ec2.InstanceClass.T3, ec2.InstanceSize.MICRO),
  multiAz: true,
  publiclyAccessible: false,
  backupRetention: cdk.Duration.days(7),
  credentials: rds.Credentials.fromGeneratedSecret('nbaadmin'), // stored in Secrets Manager
});
```

#### 常见坑

把 Multi-AZ 当成读扩展方案：Multi-AZ 备用实例不能接收读流量，只在 Failover 时启用，想分摊读压力必须额外创建 Read Replica。

公网访问默认关闭却直接从本地连接失败：这是预期行为，本地调试要么用 VPN/Direct Connect，要么临时把实例设为 Publicly Accessible 并严格限制安全组来源 IP（不推荐用于生产库）。

备份窗口和维护窗口撞上业务高峰：自动备份和次要版本升级的维护窗口如果配置在业务高峰期，会造成 I/O 抖动或短暂不可用，创建时要显式指定低峰时段。

主密码直接写在命令行或代码里：应改用 AWS Secrets Manager 托管凭据（\`rds.Credentials.fromGeneratedSecret\`），避免密码出现在 CLI 历史或代码仓库中。
