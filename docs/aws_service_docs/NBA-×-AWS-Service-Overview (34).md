---
created: 2026-10-07T15:42:37 (UTC +08:00)
tags: []
source: https://du5imhgxabl0d.cloudfront.net/services
author: 
---

# NBA × AWS Service Overview

> ## Excerpt
> AWS service overview — IaC and cloud-resource reference examples for hackathon participants

---
#### 服务介绍

AWS Elemental MediaConvert 是一种基于文件的视频转码服务，可将存储在 S3 中的媒体文件转换为适合广播和多设备点播（VOD）分发的格式。

#### 关键点

-   面向点播（VOD）场景：输入是 S3 里已经存在的完整文件（如上传的比赛录像），一次性转码输出多种分辨率/码率/格式（HLS、DASH、MP4），和面向直播流的 MediaLive 是互补关系而非替代关系。
-   作业模板化：Job Template 和 Output Preset 把常用的转码参数（编码器、分辨率梯队、字幕轨）固化下来，业务侧提交 Job 时只需引用模板 + 指定输入/输出路径，避免每次重复配置。
-   按需（On-Demand）队列与预置（Reserved/Provisioned）队列两种计费模式：On-Demand 按分钟计费、有并发限制；预置队列预付固定吞吐量，适合转码量大且稳定的场景，能降低单位成本。
-   作业是异步的：提交 Job 后立刻返回 Job ID，实际转码在后台进行，需要通过 EventBridge 事件或轮询 \`GetJob\` 来获知完成状态，不能假设调用即完成。

#### 代码片段 / 命令

提交转码作业（CLI）

```
aws mediaconvert create-job \
  --endpoint-url https://ACCOUNT_SPECIFIC_ENDPOINT.mediaconvert.us-east-1.amazonaws.com \
  --role arn:aws:iam::ACCOUNT_ID:role/MediaConvertRole \
  --settings '{
    "Inputs": [{ "FileInput": "s3://nba-demo-assets/raw/game.mp4" }],
    "OutputGroups": [{
      "OutputGroupSettings": {
        "Type": "FILE_GROUP_SETTINGS",
        "FileGroupSettings": { "Destination": "s3://nba-demo-assets/vod/" }
      },
      "Outputs": [{ "ContainerSettings": { "Container": "MP4" } }]
    }]
  }'

# 查看账户专属 endpoint
aws mediaconvert describe-endpoints
```

CDK：用 CfnJobTemplate 固化转码参数

```
import * as mediaconvert from 'aws-cdk-lib/aws-mediaconvert';

new mediaconvert.CfnJobTemplate(this, 'VodTemplate', {
  name: 'nba-demo-vod-template',
  settingsJson: {
    outputGroups: [
      {
        outputGroupSettings: { type: 'FILE_GROUP_SETTINGS' },
        outputs: [{ containerSettings: { container: 'MP4' } }],
      },
    ],
  },
});
```

#### 常见坑

调用错了 Endpoint：MediaConvert 的 API 端点是账户专属的，直接用通用区域端点会报错，必须先调 \`describe-endpoints\` 拿到专属地址再调用其他 API。

IAM Role 权限不足：MediaConvert 需要一个服务角色来读取输入 S3、写输出 S3，权限没给全会在作业运行中报 Access Denied，而不是提交时就失败。

误以为提交即完成：\`create-job\` 返回成功只代表作业已排队，真正转码完成需要看 Job 状态变为 COMPLETE，务必配置 EventBridge 规则或轮询确认，避免下游流程提前读取未生成的文件。

On-Demand 队列的并发限制：默认队列有并发作业数上限，大批量转码同时提交会排队甚至限流，批量场景应评估是否需要预置队列或额外申请配额。
