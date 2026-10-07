---
created: 2026-10-07T15:41:22 (UTC +08:00)
tags: []
source: https://du5imhgxabl0d.cloudfront.net/services
author: 
---

# NBA × AWS Service Overview

> ## Excerpt
> AWS service overview — IaC and cloud-resource reference examples for hackathon participants

---
#### 服务介绍

Amazon EBS（Elastic Block Store）为 EC2 提供持久化的块存储卷，类似云上的硬盘。卷独立于实例生命周期，可以挂载/卸载、扩容、做快照（Snapshot）备份到 S3。

#### 关键点

-   卷类型按用途区分：gp3（通用 SSD，多数工作负载的默认类型）、io2（高 IOPS，面向 I/O 密集型数据库）、st1/sc1（HDD，面向高吞吐或冷数据）。
-   EBS 卷是单可用区（AZ）资源：卷和它挂载的实例必须在同一个 AZ，不能跨 AZ 直接挂载。
-   快照（Snapshot）是增量的、存到 S3：可用于备份、跨 AZ/区域迁移，也能从快照直接创建新卷或 AMI。
-   gp3 的容量、IOPS、吞吐可以独立调整，不像 gp2 那样 IOPS 绑定容量 —— 小卷也能配高性能。

#### 代码片段 / 命令

CDK 定义：一块 gp3 卷并挂到实例

```
import * as ec2 from 'aws-cdk-lib/aws-ec2';
import { Size } from 'aws-cdk-lib';

const volume = new ec2.Volume(this, 'DataVolume', {
  availabilityZone: 'us-east-1a', // must be the same AZ as the instance
  size: Size.gibibytes(20),
  volumeType: ec2.EbsDeviceVolumeType.GP3,
  encrypted: true,
});

new ec2.CfnVolumeAttachment(this, 'Attach', {
  device: '/dev/sdf',
  instanceId: instance.instanceId,
  volumeId: volume.volumeId,
});
```

#### 常见坑

卷和实例不在同一 AZ：挂载会直接失败，创建卷时要指定和目标实例相同的可用区。

删实例时忘了卷：非根卷默认不随实例删除，会变成孤儿卷继续计费，清理时记得一并删卷或快照。

扩容卷后文件系统没跟着扩：EBS 扩容后还要在实例内 \`growpart\` + \`resize2fs\`（或 \`xfs\_growfs\`）文件系统才真正变大。
