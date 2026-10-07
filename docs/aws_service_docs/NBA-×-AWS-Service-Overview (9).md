---
created: 2026-10-07T15:41:07 (UTC +08:00)
tags: []
source: https://du5imhgxabl0d.cloudfront.net/services
author: 
---

# NBA × AWS Service Overview

> ## Excerpt
> AWS service overview — IaC and cloud-resource reference examples for hackathon participants

---
#### 服务介绍

Amazon Translate 是一种神经网络机器翻译服务，可快速、高质量、经济地在多种语言之间翻译文本，适用于内容本地化和跨语言沟通场景。

#### 关键点

-   \`TranslateText\` 是同步 API：传入源文本、源语言代码和目标语言代码，立即返回翻译结果，适合实时翻译场景。
-   语言代码遵循 ISO 639-1（如 \`zh\`、\`en\`、\`ja\`），部分语言带地区变体用 ISO 639-1 + 区域码（如 \`zh-TW\`），源语言可以传 \`auto\` 让服务自动检测。
-   支持批量翻译整个文档（\`StartTextTranslationJob\`，异步，输入/输出在 S3）以及实时的单条文本翻译（\`TranslateText\`，同步），按场景选择。
-   支持自定义术语表（Custom Terminology），可以强制指定专有名词（如球队名、球员名）的翻译结果，避免机器翻译乱翻。

#### 代码片段 / 命令

文本翻译（CLI，同步）

```
aws translate translate-text \
  --text "湖人队在最后一秒投中三分获胜！" \
  --source-language-code zh \
  --target-language-code en
```

自动检测源语言（CLI）

```
aws translate translate-text \
  --text "Lakers win with a buzzer-beater three!" \
  --source-language-code auto \
  --target-language-code zh
```

#### 常见坑

语言代码写错格式：必须用 ISO 639-1 两位小写代码（\`zh\` 而不是 \`chinese\` 或 \`CN\`），拼错会直接报 \`UnsupportedLanguagePairException\`。

把专有名词交给机器翻译：球队、球员等专有名词未配置术语表时可能被意外翻译或音译错误，重要场景建议配置 Custom Terminology。

单次 \`TranslateText\` 请求的文本长度有上限（约 10000 字节），超长文本需要先分段或改用批量文档翻译（\`StartTextTranslationJob\`）。

源语言设成 \`auto\` 但文本很短或混合多语言：自动检测在短文本或中英夹杂场景下准确率会下降，关键场景建议明确指定源语言。
