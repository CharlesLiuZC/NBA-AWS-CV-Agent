---
created: 2026-10-07T15:42:23 (UTC +08:00)
tags: []
source: https://du5imhgxabl0d.cloudfront.net/services
author: 
---

# NBA × AWS Service Overview

> ## Excerpt
> AWS service overview — IaC and cloud-resource reference examples for hackathon participants

---
#### 服务介绍

Amazon S3 提供对象存储，AWS Glue 提供数据目录与 ETL，Amazon Athena 提供无服务器交互式 SQL 查询。三者组合可在 S3 上直接用标准 SQL 分析数据，按查询扫描量计费，无需搭建和管理数据库。

#### 关键点

-   S3 是存储、Glue Data Catalog 是『表结构元数据』、Athena 是『无服务器 SQL 查询引擎』，三者组合 = 数据湖分析。
-   Glue Crawler 自动扫描 S3 数据推断 schema 并建表，也可以手动 DDL 建表。
-   Athena 按查询扫描的数据量付费，把数据转成列式 Parquet + 分区能大幅降成本、提速度。
-   适合『整赛季投篮数据做聚合分析』这类批量查询，不适合高频低延迟的在线读写（那用 DynamoDB）。

#### 代码片段 / 命令

在 Athena 里对 S3 数据建表并查询

```
-- 建表指向 S3 数据
CREATE EXTERNAL TABLE nba_shots (
  gameId string, player string, shotQuality double, success boolean
)
ROW FORMAT SERDE 'org.openx.data.jsonserde.JsonSerDe'
LOCATION 's3://nba-demo/shots/';

-- 直接 SQL 查询
SELECT player, AVG(shotQuality) AS avg_q, COUNT(*) AS shots
FROM nba_shots
WHERE success = true
GROUP BY player
ORDER BY avg_q DESC
LIMIT 10;
```

用 CLI 跑 Athena 查询

```
aws athena start-query-execution \
  --query-string "SELECT COUNT(*) FROM nba_shots" \
  --result-configuration OutputLocation=s3://nba-demo-athena-results/
```

CDK 定义（数据桶 + Glue 数据库，aws-cdk-lib）

```
import { RemovalPolicy } from 'aws-cdk-lib';
import * as s3 from 'aws-cdk-lib/aws-s3';
import * as glue from 'aws-cdk-lib/aws-glue';

const dataBucket = new s3.Bucket(this, 'DataBucket', {
  blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
  encryption: s3.BucketEncryption.S3_MANAGED,
  enforceSSL: true,
  removalPolicy: RemovalPolicy.RETAIN,
});

new glue.CfnDatabase(this, 'GlueDb', {
  catalogId: this.account,
  databaseInput: { name: 'nba_demo' },
});
```

#### 常见坑

忘了设 Athena 查询结果输出桶：Athena 必须有一个 S3 位置存结果，否则查询报错。

全表扫描 JSON：数据大时又慢又贵，转成 Parquet + 按日期/球队分区能省 10 倍以上。

把 Athena 当在线数据库用：它是分析引擎，单查询秒级起步，不适合面向用户的实时接口。

Glue Crawler 没跑 / schema 变了没重爬：查出来字段对不上，改了数据结构记得重新爬。
