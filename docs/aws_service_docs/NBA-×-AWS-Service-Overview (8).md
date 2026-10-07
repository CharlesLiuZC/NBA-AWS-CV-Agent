---
created: 2026-10-07T15:41:01 (UTC +08:00)
tags: []
source: https://du5imhgxabl0d.cloudfront.net/services
author: 
---

# NBA × AWS Service Overview

> ## Excerpt
> AWS service overview — IaC and cloud-resource reference examples for hackathon participants

---
#### 服务介绍

Amazon Polly 使用先进的深度学习技术将文本转换为逼真的人声，支持多种语言和音色，可用于语音助手、有声内容生成等场景。

#### 关键点

-   \`SynthesizeSpeech\` 是同步 API：传入文本立即返回音频流（MP3/OGG/PCM），适合短文本；长文本（超过约 3000 字符）需要用异步的 \`StartSpeechSynthesisTask\` 写入 S3。
-   每个音色（Voice）绑定固定的语言，不能用英文音色朗读中文文本；引擎分为 standard、neural、long-form、generative，音质和价格依次递增。
-   支持 SSML（Speech Synthesis Markup Language）标记语言，可以控制停顿、重音、语速、发音方式，比纯文本更精细。
-   典型场景：语音播报（比赛战报播报）、无障碍读屏、IVR 语音应答、有声书/播客生成。

#### 代码片段 / 命令

文本转语音（CLI，同步）

```
aws polly synthesize-speech \
  --text "Lakers win the game with a last-second three-pointer!" \
  --voice-id Joanna \
  --engine neural \
  --output-format mp3 \
  game-recap.mp3
```

长文本异步合成（CLI）

```
aws polly start-speech-synthesis-task \
  --text file://full-recap.txt \
  --voice-id Joanna \
  --engine neural \
  --output-format mp3 \
  --output-s3-bucket-name nba-demo-audio
```

#### 常见坑

音色和语言不匹配：\`VoiceId\` 是语言专属的（如 Joanna 只读英文），用错音色朗读非母语文本会发音怪异或直接报错。

文本超长仍用同步 API：\`SynthesizeSpeech\` 对输入字符数有上限，超限会报错，长文本必须切换到 \`StartSpeechSynthesisTask\`。

不是所有音色都支持所有引擎：neural/generative 引擎只覆盖部分音色和语言，调用前先查 \`DescribeVoices\` 确认组合是否受支持。

SSML 标签写错会导致整个请求失败而不是被忽略：\`<speak>\` 根标签必填，特殊字符需要转义（如 \`&\` 要写成 \`&amp;\`）。
