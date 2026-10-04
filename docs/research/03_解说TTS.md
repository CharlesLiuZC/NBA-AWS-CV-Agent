# 分报告 03：解说生成与 TTS（2026-10-04 调研 agent 原文）

## 最佳组合（6天/Python/离线优先）
```
解说词：文本 LLM + 模板插槽（事实层=事件JSON 唯一事实源；背景层=RAG 只作历史）
  ↓ SOUL 契约 [{t, text≤60字}]（已有黄金接口，60字≈12s 预算）
预处理：cn2an 数字转中文 + 球员名中英词典（Harden→哈登）——送 TTS 前转好，不赌黑盒
  ↓
TTS 主力：CosyVoice 3 (Fun-CosyVoice3-0.5B, Apache-2.0, 0.5B 单卡离线, 150ms 流式)
  备援：Polly Zhiyu（已有 tts_fallback.py）→ edge-tts（仅开发期，微软已加 DRM 403 风险）
  ↓
摆放+混音：ffmpeg adelay 按事件 t 摆放 + sidechaincompress ducking(threshold≈0.003:ratio≈20) + amix
  ↓
字幕：WhisperX 逐字强制对齐 → ASS \kf 卡拉OK扫色 → ffmpeg subtitles burn-in
```

## 一、解说生成学术验证
- LiveCC (CVPR25)：实时流式视频解说 VLM（7B 多卡，仅作前沿引用）
- **soccer-comment (WACV25)**：多模态 LLM+RAG 生成足球解说——与我们架构最像的学术验证
- AI-Generated Game Commentary Survey (arXiv 2505/2506.17294)
- MIKE (1998 ACL)：内容选择→生成两段式（我们的 narrate 标志=内容选择层）
- **Chen et al. 2019 (ACL)：模板插槽+神经混合——与 SOUL 纪律最契合**（数字走插槽、措辞走 LLM）
- "Input Matters"：结构化输入质量直接决定解说质量（我们事件 JSON 已是正确姿势）
- 时机规则化："何时开口"非 LLM 涌现能力（Real-Time VLM Commentary Benchmark）——已有等价物 narrate=true + 工程规则（相邻事件间隔 < 上一句预计时长则合并/舍弃）

## 二、中文 TTS 对比
| 方案 | 延迟 | 情感/语速 | 许可 | 判定 |
|---|---|---|---|---|
| **CosyVoice 3** | 150ms 流式 | **自然语言指令控制**（情感/语速/方言）| Apache-2.0 | **主力**：风格包(passionate/calm-analyst/humor)直接映射指令；断网可用 |
| CosyVoice 2 (0.5B) | 150ms, vLLM 4x | instruct+细粒度标签 | Apache-2.0 | 保守备选，生态最广 |
| edge-tts (MIT) | 云快 | rate/pitch SSML | 非官方接口 | **仅开发期**（DRM 403 风险，无 SLA） |
| GPT-SoVITS (MIT) | 中 | 依参考音频 | MIT | **不克隆真人解说员**（声音权风险） |
| AWS Polly Zhiyu | 云快 | SSML newscaster | 商用明确 | 已有兜底，保留 |
| 阿里百炼 CosyVoice | 流式 | 音色最多 | 商用合规 | 在线增强，风控时不可用 |
| Qwen3-TTS (2026-01) | 新 | — | 开源 | 盯一下 |

## 三、解说感关键技术
1. **数字读法**：Python 预处理 cn2an（112→一百一十二；"112:108"→"一百一十二比一百零八"；13号→十三号）——唯一可测可演示的转换点（评审看得见数据准确性）
2. **中英球员名**：词典替换最稳（从两队 KB 中英对照生成）；CosyVoice 3 有拼音/CMU 音素 inline 填充兜底
3. **情绪随比分**：编排规则（分差≤5 且末节→passionate 指令"激动、加速"）

## 四、混音工程（标准做法）
```bash
ffmpeg -i game.mp4 -i comm.wav -filter_complex \
"[1:a]asplit=2[sc][mix];[0:a][sc]sidechaincompress=threshold=0.003:ratio=20[bg];[bg][mix]amix=inputs=2:duration=first" out.mp4
```
- attack 快 release 慢；实例来自 SoniTranslate（B站翻译配音同款）
- SOUL 的 t 直接=adelay 毫秒，零换算；每句独立 wav→(a)WhisperX 打字幕 (b)句长溢出检测重生成
- pydub 原型期方便但重编码差；audiomentions 是数据增强库不是混音器；成片一律 ffmpeg

## 五、字幕/卡拉OK
- 句级：pysubs2→SRT/ASS→ffmpeg subtitles burn-in（Windows 路径转义坑）
- 逐字扫色：ASS \kf + **WhisperX 词级强制对齐**（wav2vec2 CTC，中文天然按字切）；参考实现 Mihaly-Ma/karaoke-video-maker
- \k 时长从行起始累计；PrimaryColour=初始色 SecondaryColour=高亮色

## 六、与 SOUL 禁编造数字的结合
1. 事实字段以 {{slot}} 占位给 LLM 原样保留 → 生成后 **regex 守门**（每个数字/人名必须存在于事件 JSON，否则拒收重生成；c4 用例已证有效）
2. TN/词典前置在 TTS 预处理层；LLM 输出保持阿拉伯数字便于校验
3. null=诚实降级（c5 用例 10.0 分证明评审友好）
4. similar_plays 注入时显式标"历史背景，禁止当本场事实"

## 七、6 天排期
D1-2 edge-tts/Polly 打通 事件JSON→解说词→逐句wav→adelay→amix 最小成片 → D2-4 CosyVoice 3 部署+词典 → D3-5 ducking+ASS 卡拉OK → D5-6 编排层(窗口预算/风格状态机/快慢模型分工)+守门校验+换视频演练

## 信息源
github.com/Showlab/LiveCC ｜ arxiv.org/abs/2504.16030 ｜ github.com/codepassionor/soccer-comment ｜ github.com/FunAudioLLM/CosyVoice ｜ github.com/rany2/edge-tts ｜ github.com/RVC-Boss/GPT-SoVITS ｜ github.com/m-bain/whisperX ｜ github.com/Mihaly-Ma/karaoke-video-maker ｜ github.com/R3gm/SoniTranslate ｜ pypi.org/project/pysubs2 ｜ aws.amazon.com/cn/blogs/china (Polly Zhiyu)
