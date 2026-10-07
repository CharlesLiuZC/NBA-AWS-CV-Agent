---
created: 2026-10-07T15:42:44 (UTC +08:00)
tags: []
source: https://du5imhgxabl0d.cloudfront.net/services
author: 
---

# NBA × AWS Service Overview

> ## Excerpt
> AWS service overview — IaC and cloud-resource reference examples for hackathon participants

---
#### 服务介绍

AWS Elemental MediaPackage 负责视频内容的打包和来源处理，将编码后的视频准备成适合通过互联网分发到各类设备的格式，是直播与点播分发链路的关键环节。

#### 关键点

-   在链路中的定位：MediaLive 负责『编码』（把原始信号转成多码率流），MediaPackage 负责『打包』（把编码后的流封装成 HLS/DASH/CMAF 等 OTT 格式并生成播放清单），CloudFront 负责『分发』（CDN 边缘缓存与加速）——三者职责互补、缺一不可。
-   一个 Channel 对应一路输入源，可以创建多个 Origin Endpoint 从同一份内容衍生出不同格式（HLS、DASH）、不同分片时长或不同 DRM 配置，供不同终端设备分别拉取。
-   支持时移直播（Time-shifted viewing）和直播录制回看：通过配置 Endpoint 的 Startover Window 或结合 Harvest Job，可以让观众回看已播出的直播内容，无需额外搭建录制系统。
-   DRM（数字版权管理）集成需要额外接入 SPEKE 兼容的密钥服务器（如 AWS Elemental MediaPackage 支持 Widevine、FairPlay、PlayReady），配置涉及密钥轮换、加密方案选择，复杂度明显高于不加密的普通分发。

#### 代码片段 / 命令

创建 Channel 和 HLS Origin Endpoint（CLI）

```
aws mediapackage create-channel \
  --id nba-demo-channel \
  --description "NBA demo live channel"

aws mediapackage create-origin-endpoint \
  --channel-id nba-demo-channel \
  --id nba-demo-hls-endpoint \
  --manifest-name index \
  --hls-package '{
    "SegmentDurationSeconds": 6,
    "PlaylistWindowSeconds": 60,
    "PlaylistType": "EVENT"
  }'

# Endpoint 创建后返回的 Url 即可直接给播放器拉流
```

查看 Endpoint 播放地址

```
aws mediapackage describe-origin-endpoint \
  --id nba-demo-hls-endpoint \
  --query 'Url'
```

#### 常见坑

把 MediaPackage 当成 CDN 使用：MediaPackage 本身是来源服务器（Origin），面向大规模并发观众必须在前面加一层 CloudFront 做缓存和加速，直接拿 Endpoint URL 给终端用户会打满来源带宽。

DRM 配置复杂度被低估：接入 Widevine/FairPlay/PlayReady 需要额外的 SPEKE 密钥服务器、证书和加密方案配置，第一次接入建议先在测试环境跑通再上生产，不要临上线才配置。

Endpoint 的 PlaylistWindowSeconds / SegmentDurationSeconds 配置不当：分片过长会增加首帧延迟，播放窗口过短会导致观众体验到的可回退时长不够，需要结合直播场景（低延迟互动 vs. 普通直播）调优。

Channel 和 Endpoint 是分开计费的独立资源：不用的 Channel/Endpoint 要主动删除，遗留的空闲资源仍会计入存储与请求成本。
