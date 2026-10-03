# 全双工语音 & ASR 技术调研 + 数据体量测算（AutoDL 训练前置）

> 2026-10-04 ｜ 目标：为「看画面 → 实时语音解说」选型最强开源基座，并测算训练所需数据体量
> 基准：Qwen-Audio 家族（用户指定）｜ 用途：AutoDL 租卡训练 ｜ 关联：agent/ARCHITECTURE.md §3（比赛日用 Nova Sonic，本文是**自托管/自训路线**）

---

## 1. 技术路线谱系：三种"全双工"不是一回事

| 路线 | 代表 | 延迟 | 打断 | 优缺点 |
|---|---|---|---|---|
| **A. 级联流水线** | ASR→LLM→TTS（Whisper+Qwen+CosyVoice） | 1-3s | VAD 粗暴切断 | 工程简单、模块可换、文本可控（我们的字段核对友好）；无共情韵律、错误累积 |
| **B. 半双工端到端** | GLM-4-Voice、Qwen2-Audio、Step-Audio | 300-800ms | 轮次内可停 | 一次生成语音 token、韵律自然；仍按"听-想-说"轮转 |
| **C. 真全双工** | **Moshi**（双流并行 audio token）、SALMONN-omni、Freeze-Omni（半双工权当全双工）、Qwen3-Omni（vLLM-Omni duplex 采样） | 100-300ms | **边听边说、自然抢话** | 体验天花板；训练数据最难搞（多流对话语料稀缺） |

**关键架构词汇**（读论文/技术报告的地图）：
- **Thinker-Talker**（Qwen2.5/3-Omni）：LLM 出文本 token，Talker 流式转语音 token，**文本与语音解耦**——可审计（解说词先落文本再发声，正好匹配我们"说的=字幕的"纪律）
- **Inner Monologue / 多流**（Moshi）：模型同时输出 自己语音token+自己文本token+对方语音token 三条流；全双工行为的来源
- **神经音频 codec**：Mimi（1.1kbps，12.5Hz 帧率）、GLM-4-Voice Tokenizer（25Hz）、CosyVoice tokenizer——**帧率决定流式延迟下限**
- **Freeze 策略**（Freeze-Omni/LLaMA-Omni）：文本 LLM 冻结 + 音频 adapter——**小数据友好**，我们的域内适配首选思路

## 2. 开源模型格局（2026-10，按与我们场景的匹配度排序）

| 模型 | 规模/开放 | 看画面 | 实时语音 | 全双工 | 中文 | 备注 |
|---|---|---|---|---|---|---|
| **Qwen3-Omni-30B-A3B** | 开源权重（MoE 激活 3B） | ✅ 视频 | ✅ 毫秒级流式 | ✅（vLLM-Omni duplex） | 强 | **首选基座**：唯一"视频理解+流式语音+开源"三全；AuT 编码器 20M 小时音频训出 |
| **Qwen3.8-Omni**（2026-09） | 部分开放 | ✅ 原生 Agent 向 | ✅ | ✅ | 强 | 1 亿小时音视频训练；盯权重释放进度，出了就升级基座 |
| **GLM-4-Voice-9B** | 开源（int4 可 4090 部署） | ❌ 纯语音 | ✅ | 半双工+打断 | 强 | 情感/语速/方言可控；**平台方是智谱**，路演叙事加分；GLM-Realtime（视频+语音）只有 API 没开源 |
| **Moshi 7B** | 开源 | ❌ | ✅ 200ms | **真全双工** | 弱（英文为主） | 全双工行为的技术参考实现；7M 小时预训练 |
| **MiniCPM-o 2.6 (8B)** | 开源 | ✅ | ✅ | duplex 模式 | 中 | 端侧友好；LoRA 微调生态好 |
| **VITA-1.5** | 开源 | ✅ 视频 | ✅ | 近双工（VAD） | 中 | 交互全双工的早期开源实现 |
| **Freeze-Omni** | 开源 | ❌ | ✅ | 拟全双工 | 中 | **冻结 LLM+adapter，小数据**；架构思想最适合我们抄 |
| **Step-Audio 2 / Kimi-Audio-7B** | 开源 | ❌ | ✅/❌(理解为主) | — | 强 | ASR/音频理解底座备选 |

**结论（分场景）**：
1. **训练基座（AutoDL 主线）**：Qwen2.5-Omni-7B 起步（LoRA 4090×2 可跑）→ Qwen3-Omni-30B-A3B 进阶（QLoRA 需 A100-80G×4，MoE 激活 3B 是唯一福音）
2. **比赛日交付**：Nova Sonic（AWS 管家服务，机器分）；自训模型是**备赛期资产+问答分弹药**（"我们微调了开源全双工模型"）
3. **低延迟纯语音兜底**：GLM-4-Voice-9B int4（4090 单卡可推）

## 3. ASR 选型（转写/字幕轨 + 训练数据生产）

| 用途 | 选型 | 理由 |
|---|---|---|
| 中文解说转写（产训练对） | **FunASR Paraformer** / SenseVoice-Small | 中文体育域效果好、本地 GPU 快；仓库 `asr_zh.py` 已起步（并行会话） |
| 英文解说转写 | Whisper large-v3 | 已产 47 场转写（5.82M 字符）验证过 |
| 体育域 ASR 微调数据 | WenetSpeech4Sports（WenetSpeech 10k+小时的体育解说子集） | 现成中文解说域语料 |
| 实时字幕（比赛日） | AWS Transcribe（管家分） | 与自训 ASR 并行，比赛日不冒险 |

## 4. 数据集清单（获取优先级排序）

### 4.1 通用语音/对话底座（基座已含，适配期少量即可）
| 数据集 | 体量 | 用途 |
|---|---|---|
| Emilia (+Emilia-Pipe 自产) | 101k 小时/6 语言 | TTS/语音风格；**自产管线开源可套用到我们 mp4 库** |
| WenetSpeech | 10k+ 小时中文 | 中文 ASR 底座 |
| VoiceAssistant-100K | 10 万条语音指令 | SFT 指令格式参考 |
| Fisher / DailyDialog-TTS | 2k 小时双声道电话 | 轮次/打断行为的原始素材 |

### 4.2 全双工行为数据（最稀缺，需合成）
- **Moshi 路线**：多流对话数据不存在→**用 TTS 把对话文本合成为双流**（Moshi 论文做法）。对话源：中文播客/访谈转写（WenetSpeech 对话领域）+ 我们自己的解说台本
- SALMONN-omni / Freeze-Omni 的半双工模拟（VAD+状态机）是**低成本替代**——我们"解说员"场景其实以单向输出为主，打断集中在语音问答环节，**半双工+快打断已够比赛演示**

### 4.3 体育解说域（我们的护城河，别人没有）
| 资产 | 体量 | 状态 |
|---|---|---|
| **英文解说 MP4 归档** | 26 场 / 19GB（+47 场转写 5.82M 字符） | 已归档（f3ad312），含训练对清单 |
| 英文 PBP + enwiki 转播词条 | 900 场 PBP | 已入库 |
| 中文解说文本 | 直播吧 299 篇 + 虎扑 140 帖等 | 文本（无音频），可 TTS 合成语音 |
| SoccerNet-Echoes / LFC | 足球解说对齐数据 | **跨项目方法论参考**（画面事件↔解说句对齐） |
| b1+ 批次标注 | 7500 帧+（黄金链路） | 事件时间戳真值 → 对齐锚点 |

## 5. 数据体量测算（核心交付：要多少数据才能"好"）

> "好" = 看画面内容实时输出与画面一致的中文语音解说；延迟体感 <1s；可被打断；风格可控。

| 档位 | 效果 | 语音数据 | 事件-解说对 | 双工行为数据 | 显卡/周期（AutoDL） |
|---|---|---|---|---|---|
| **T0 零训练** | 通用模型直接 prompt | 0 | 0（few-shot 进 prompt） | 0 | 单卡 4090 推理即可 |
| **T1 演示级（LoRA）** | 域内风格像样、事件描述基本对齐、偶发幻觉 | **50-200 小时**域内语音（真实 26 场 60h + TTS 扩增） | **1-5 万对**（画面片段/事件JSON ↔ 解说音频+文本） | 不训（用基座半双工+VAD 状态机） | Qwen2.5-Omni-7B LoRA：**2×4090 × 2-4 天**；GLM-4-Voice-9B LoRA 类似 |
| **T2 产品级（解冻 Talker/adapter + 大 SFT）** | 风格稳定、韵律解说腔、打断自然、幻觉率低 | **500-2000 小时**（域内 1000h + 通用对话 500h + TTS 合成补齐） | **10-50 万对**（含难例：遮挡/快攻/争议判罚话术） | **200-500 小时**多流合成对话（TTS 自产） | Qwen3-Omni-30B-A3B QLoRA 或 Talker 全参：**4-8×A100-80G × 2-3 周** |
| **T3 从零对标 Moshi/Qwen3-Omni** | SOTA | 预训练 **700 万~2000 万小时**音频（Moshi 7M / Qwen3-Omni AuT 20M / Qwen3.8-Omni 1 亿音视频） | 百万级对齐对 | 数千小时多流 | **不可行**（数百万美元级）——这就是为什么要站在开源基座上 |

**体量测算的依据链**（供问答防御）：
- T1 下限的信心来自三处同构：LLaMA-Omni 用 **20 万条合成指令**（≈几十小时音频）就点亮 8B LLM 的语音对话；Freeze-Omni 冻结 LLM 大幅降低数据需求；Mini-Omni 证明小数据+并行听写可行。我们只需**域内适配**而非点亮通用能力
- T1→T2 的差距主要是：韵律自然度（需真实解说音频而非纯 TTS 合成）+ 打断/抢话（需多流数据）+ 幻觉率（需难例覆盖）
- 解说场景的**结构性优势**：单向长输出为主，语音问答只是加分项 → T1 档即可支撑比赛演示；T2 是赛后长期资产

### 我们的现实路径（建议）
```
第一步（1-2 周, 2×4090）: T1 — Qwen2.5-Omni-7B LoRA
  数据: 26场真实英文解说 mp4 → Emilia-Pipe 切片清洗 → ASR 对齐(Watcher已产转写)
        + 事件JSON对齐(b1 批次真值 + SoccerNet-Echoes 的对齐方法论)
        + 中文侧: 直播吧/虎扑文本 → CosyVoice 合成解说腔音频(TTS 扩增 ×5-10)
第二步（T1 验证后）: T2 — 解冻 Talker, 补 200-500h 多流合成对话
红线: 训练集/评测集按比赛场次切分, 严禁同场泄漏（评测才可信）
```

## 6. 与 Agent 架构的接法

- `agent/commentator/voice/bridge.py` 的后端从「Nova Sonic 专属」泛化为 `SonicBridge | LocalOmniBridge(Qwen-Omni/vLLM-Omni) | PollyBridge`——接口已预留（speak/stop/barge-in 语义）
- 事件-解说对齐数据的**对齐锚点**=Annotation 总线 events[].t ↔ 解说句时间戳：训练数据生产脚本读总线（`eval/make_fixture_from_run.py` 同源），一套契约两用
- 自训模型的评测直接复用 `eval/`（LLM-judge on narration）+ 新增语音维度（WER 韵律项可后置）

## 7. 来源

- Qwen3-Omni（Thinker-Talker/30B-A3B 开源/20M 小时 AuT）：QwenLM/Qwen3-Omni、alibabacloud 公告、技术报告 arXiv 2509
- Qwen3.8-Omni（1 亿小时音视频，2026-09）：技术报告（ResearchGate 索引）
- Moshi 7M 小时/双流/Mimi 1.1kbps：Kyutai 技术 report + WavChat 综述（arXiv）
- GLM-4-Voice 9B（数百万小时、4090 可部署、int4）：智谱开源 + CSDN 部署指南；GLM-Realtime（API 未开源）：RTE 社区
- FLM-AUDIO（1M 小时 stage-1）：OpenReview；SALMONN-omni/Freeze-Omni/VITA/MiniCPM-o：各自论文与 2026 音频基础模型综述（arXiv）
- Emilia 101k 小时：HuggingFace/arXiv；WenetSpeech 10k 小时：wenet-e2e；WenetSpeech4Sports：ASLP@NPU
- SoccerNet-Echoes/LFC（体育解说对齐数据集）：arXiv 2024/ACL 2025

## 变更记录

| 日期 | 版本 | 变更 |
|---|---|---|
| 2026-10-04 | v1.0 | 初版：谱系三路线 + 开源格局 + ASR 选型 + 数据集清单 + T0-T3 体量测算 + AutoDL 路径 |
