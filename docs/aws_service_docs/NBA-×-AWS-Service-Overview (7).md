---
created: 2026-10-07T15:40:57 (UTC +08:00)
tags: []
source: https://du5imhgxabl0d.cloudfront.net/services
author: 
---

# NBA × AWS Service Overview

> ## Excerpt
> AWS service overview — IaC and cloud-resource reference examples for hackathon participants

---
#### 服务介绍

Amazon Transcribe 使用自动语音识别（ASR）技术，将语音快速、准确地转换为文本，可用于字幕生成、通话记录分析、内容检索等场景。

#### 关键点

-   转录任务是异步 API：\`StartTranscriptionJob\` 立即返回并开始后台处理，必须轮询 \`GetTranscriptionJob\` 直到状态变为 \`COMPLETED\` 或 \`FAILED\`，完成后结果以 JSON 文件形式写入你指定的 S3 位置。
-   输入音频必须先放在 S3（支持 MP3/MP4/WAV/FLAC 等常见格式），输出是包含逐词时间戳、置信度的结构化 JSON，而不是一段纯文本。
-   支持流式转录（Streaming Transcription）用于实时场景（如直播字幕），与批量的 Job API 是两套不同的接口。
-   可选启用说话人分离（Speaker Diarization）区分多个说话人、自定义词汇表（Custom Vocabulary）提升专业术语（如球员姓名、球队名）的识别准确率。

#### 代码片段 / 命令

起一个转录任务（CLI，S3 音频）

```
aws transcribe start-transcription-job \
  --transcription-job-name nba-broadcast-001 \
  --language-code en-US \
  --media MediaFileUri=s3://nba-demo-audio/broadcast.mp3 \
  --output-bucket-name nba-demo-transcripts
```

轮询任务状态（CLI）

```
aws transcribe get-transcription-job \
  --transcription-job-name nba-broadcast-001 \
  --query 'TranscriptionJob.TranscriptionJobStatus'
```

#### 常见坑

调用后立即读结果：\`StartTranscriptionJob\` 只是提交任务，长音频可能需要数分钟才能完成，代码里必须加轮询或用 EventBridge 规则监听任务状态变化。

\`language-code\` 和音频实际语言不一致：识别准确率会显著下降，多语种场景可以用 \`IdentifyLanguage\` 自动检测替代固定指定。

任务名（TranscriptionJobName）在同一账号/区域下必须唯一，重复提交同名任务会报错，建议加时间戳或 UUID 后缀。

输出 JSON 结构层级较深（\`results.transcripts\`、\`results.items\` 等），直接当纯文本解析容易出错，建议按官方 JSON Schema 解析。
