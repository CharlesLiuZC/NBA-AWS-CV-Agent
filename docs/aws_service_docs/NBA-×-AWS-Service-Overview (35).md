---
created: 2026-10-07T15:42:41 (UTC +08:00)
tags: []
source: https://du5imhgxabl0d.cloudfront.net/services
author: 
---

# NBA × AWS Service Overview

> ## Excerpt
> AWS service overview — IaC and cloud-resource reference examples for hackathon participants

---
#### 服务介绍

AWS Elemental MediaLive 是一种实时视频编码服务，可将直播视频流实时转码为多种格式和码率，用于向电视和联网设备分发。

#### 关键点

-   直播分发链路：摄像机/编码器把信号推给 MediaLive（Input）→ MediaLive 实时转码出多码率流（Channel）→ 输出到 MediaPackage 做打包和来源处理 → CloudFront 做 CDN 分发给终端观众，四者分别负责『采集接入 / 编码 / 打包 / 分发』。
-   Channel 由 Input（输入源，如 RTMP push、RTP、HLS pull）、编码 Profile（分辨率/码率梯队）和 Output Group（推给哪个目的地，如 MediaPackage、S3、直接推 CDN）三部分组成。
-   按 Channel 运行时长计费，不是按处理的视频时长计费：Channel 只要处于 RUNNING 状态就持续产生费用，哪怕没有输入信号，也要显式 stop-channel 才会停止计费。
-   提供标准（Standard，多路输入自动故障切换）和单路（Single-pipeline）两种 Channel 类型；生产直播建议用 Standard 双管线以获得输入源冗余。

#### 代码片段 / 命令

创建 Input 和 Channel（CLI，简化示例）

```
aws medialive create-input \
  --name nba-demo-rtmp-input \
  --type RTMP_PUSH \
  --input-security-groups "sg-id-1"

aws medialive create-channel \
  --name nba-demo-channel \
  --channel-class STANDARD \
  --role-arn arn:aws:iam::ACCOUNT_ID:role/MediaLiveAccessRole \
  --input-attachments '[{"InputId": "INPUT_ID"}]' \
  --destinations '[{"Id": "destination1", "MediaPackageSettings": [{"ChannelId": "MEDIAPACKAGE_CHANNEL_ID"}]}]'

# 用完必须显式停止，否则持续计费
aws medialive stop-channel --channel-id CHANNEL_ID
```

启动/停止 Channel 生命周期管理（CLI）

```
aws medialive start-channel --channel-id CHANNEL_ID
aws medialive describe-channel --channel-id CHANNEL_ID --query 'State'
aws medialive stop-channel --channel-id CHANNEL_ID
```

#### 常见坑

忘记停止 Channel 造成持续扣费：MediaLive 按 Channel 运行时长（而非实际有无信号）计费，直播结束后必须调用 \`stop-channel\`，建议配合 EventBridge/Lambda 做自动化兜底。

Input Security Group 没放行推流方 IP：RTMP Push 类型的 Input 需要在 Input Security Group 里配置允许推流的 CIDR，配错会导致编码器推流被拒绝。

用 Single-pipeline Channel 跑生产直播：单管线没有输入冗余，编码器或网络抖动会直接导致直播中断，重要活动应使用 Standard 双管线并配置双路输入。

Channel 状态切换有延迟：\`start-channel\`/\`stop-channel\` 是异步操作，状态会经过 STARTING/STOPPING 等中间态，需要轮询 \`describe-channel\` 确认真正进入 RUNNING/IDLE 再继续下一步。
