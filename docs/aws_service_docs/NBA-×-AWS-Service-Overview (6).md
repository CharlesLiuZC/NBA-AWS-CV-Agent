---
created: 2026-10-07T15:40:47 (UTC +08:00)
tags: []
source: https://du5imhgxabl0d.cloudfront.net/services
author: 
---

# NBA × AWS Service Overview

> ## Excerpt
> AWS service overview — IaC and cloud-resource reference examples for hackathon participants

---
#### 服务介绍

Amazon Rekognition 提供预训练和可定制的计算机视觉能力，用于从图像和视频中提取信息与洞察，如物体识别、人脸分析、文本检测等，无需具备机器学习专业知识。

#### 关键点

-   图像分析（DetectLabels、DetectFaces、DetectText 等）是同步 API，直传图片即可秒级拿到结果；视频分析（StartLabelDetection 等）是异步 API，需要先起任务再轮询或用 SNS 通知拿结果。
-   输入图片可以是直接上传的字节流（Bytes，≤5MB）或 S3 对象引用；视频分析只支持 S3 对象，不支持直传字节流。
-   典型场景：物体/场景标签（DetectLabels）、人脸检测与比对（DetectFaces/CompareFaces）、名人识别（RecognizeCelebrities）、不当内容审核（DetectModerationLabels）、图片文字检测（DetectText）。
-   免费套餐每月可处理一定数量的图片和视频分钟数（前 12 个月），具体额度以 AWS 官方定价页为准，超出部分按分析类型和数量计费。

#### 代码片段 / 命令

图像标签检测（CLI，本地文件）

```
aws rekognition detect-labels \
  --image '{"Bytes": "'"$(base64 -i game-photo.jpg)"'"}' \
  --max-labels 10 \
  --min-confidence 75
```

视频标签检测：起异步任务 + 查询状态（CLI，S3 对象）

```
aws rekognition start-label-detection \
  --video '{"S3Object": {"Bucket": "nba-demo-videos", "Name": "highlight.mp4"}}' \
  --min-confidence 75

# use the returned JobId to poll for completion
aws rekognition get-label-detection --job-id <JobId>
```

#### 常见坑

直传字节流有 5MB 大小限制：超过限制需要先把图片传到 S3，再用 S3Object 引用调用。

视频分析用同步思路写代码：\`StartLabelDetection\` 立即返回 JobId 但分析还没完成，必须轮询 \`GetLabelDetection\` 直到状态变为 \`SUCCEEDED\`，或配置 SNS Topic 接收完成通知。

人脸识别相关 API（人脸比对、搜索等）涉及生物识别数据，部分地区和场景需要额外的合规与用户授权考量，上线前确认适用的法规要求。

图片旋转或分辨率过低会显著降低检测准确率：Rekognition 对图片方向和清晰度敏感，上传前建议做基本的方向校正。
