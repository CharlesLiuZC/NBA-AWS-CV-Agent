# DUMP 31 · 你是技术调研员。任务：为 NBA 黑客松项目的"解说生成环节(narrate)"做技术调研：从结构化比赛事件 JS...

- session: sess_subagent_agent_fb3c2ffa-9523-4fdd-9993-48e39d93e198
- 类型: subagent_child  父会话: sess_499f1005-984c-47a1-bc94-c5be9020f2d7
- 时间: 2026-10-04 03:37 -> 2026-10-04 03:43  消息数: 20

===== [USER @ 2026-10-04 03:37] =====

你是技术调研员。任务：为 NBA 黑客松项目的"解说生成环节(narrate)"做技术调研：从结构化比赛事件 JSON + RAG 知识库 → 生成与画面同步的中文篮球解说 → TTS 语音 → 与原视频混音成片。

调研范围（WebSearch/WebFetch）：
1. **体育解说生成论文/项目**：搜 "sports commentary generation LLM"、"basketball commentary generation"、"soccer commentary NLG github"、"real-time sports narration GPT"。找开源代码（GitHub/HuggingFace）和论文（2023-2026），特别是"数据驱动+画面同步"类。
2. **TTS 方案对比**（中文优先，2025-2026 现状）：CosyVoice 2/3（开源权重在哪、中文体育解说风格控制、语速）、fish-speech、GPT-SoVITS（可克隆解说员声音，注意版权）、Edge-TTS（免费微软）、阿里云/AWS Polly（中文声音质量）。给：延迟、音色自然度、情感/语速控制、商用许可。
3. **解说感的关键技术**：prosody/情绪控制（比分焦灼时语气变化）、术语词典注入、数字读法（"一百一十二比一百零八"）、中英混合球员名读法。搜 "chinese tts numbers reading"、"tts ssml prosody sports"。
4. **混音工程**：ffmpeg sidechain ducking（解说压低现场声）标准做法、audiomentations/pydub 混音、时间轴对齐（解说句与事件帧对齐的工程模式）。搜 "ffmpeg sidechaincompress ducking music speech"。
5. **字幕与歌词式呈现**：成片字幕 burn-in（ass/srt→ffmpeg）、卡拉OK式逐字高亮。
6. **LLM 解说编排**：事件→解说词的 prompt 工程案例（体育解说 persona、评论时机控制：何时说/说多长——搜 "sports play-by-play LLM timing"）；多模型分工（快模型实时+大模型深度分析）。

产出：结构化 markdown 报告，含每个方向的"推荐+备选+理由+信息源URL"。重点回答：**6 天内、Python、离线优先**的中文解说 TTS+混音最佳组合；以及解说词生成如何与我们的 SOUL 纪律（禁编造数字）结合。要具体到库/模型名和版本。

--- [ASSISTANT] ---


**tools:**
  - ⚙ TodoWrite({"todos": [{"content": "调研体育解说生成论文/开源项目（LLM/NLG）", "status": "in_progress", "priority": "high"}, {"c) [completed, out 669 chars]

--- [ASSISTANT] ---

开始第一批并行搜索：体育解说生成方向。

**tools:**
  - ⚙ WebSearch(query=sports commentary generation LLM paper github open source 2024 2025) [completed, out 4390 chars]
  - ⚙ WebSearch(query=basketball commentary generation natural language generation play-by-play github) [completed, out 3294 chars]
  - ⚙ WebSearch(query=real-time sports narration GPT soccer commentary NLG dataset) [completed, out 3906 chars]

--- [ASSISTANT] ---

第一批有收获。现在深入关键项目（LiveCC、soccer-ai-commentator），同时启动 TTS 方向调研。

**tools:**
  - ⚙ WebFetch(url=https://github.com/Showlab/LiveCC) [completed, out 1049 chars]
  - ⚙ WebSearch(query=CosyVoice 2 CosyVoice 3 open source weights huggingface chinese TTS 2025) [completed, out 3104 chars]
  - ⚙ WebSearch(query=GPT-SoVITS vs fish-speech vs CosyVoice 中文语音合成对比 延迟 情感控制) [completed, out 4422 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebFetch(url=https://github.com/FunAudioLLM/CosyVoice) [completed, out 912 chars]
  - ⚙ WebSearch(query=edge-tts python 免费 微软 语音合成 2025 限制 CLI voices) [completed, out 3347 chars]

--- [ASSISTANT] ---

CosyVoice 3 信息很关键（内置文本归一化+发音修正+指令控制）。继续混音工程和 GPT-SoVITS 方向。

**tools:**
  - ⚙ WebSearch(query=ffmpeg sidechaincompress ducking commentary over background music command) [completed, out 4017 chars]
  - ⚙ WebSearch(query=GPT-SoVITS license commercial use voice cloning requirements 2025) [completed, out 3857 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebSearch(query=soccer-ai-commentator github automated audio commentary match video pipeline) [completed, out 5049 chars]
  - ⚙ WebSearch(query=ASS字幕 卡拉OK逐字高亮 k tag ffmpeg subtitles burn-in 教程) [completed, out 3049 chars]

--- [ASSISTANT] ---

字幕方案已明确。现在深入 WACV 2025 的 RAG 解说生成项目（与我们架构最接近），同时查数字读法和解说时机。

**tools:**
  - ⚙ WebFetch(url=https://github.com/codepassionor/soccer-comment) [completed, out 1183 chars]
  - ⚙ WebSearch(query=中文TTS 数字读法 text normalization "112" 读作 一百一十二 SSML say-as) [completed, out 3196 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebSearch(query=LLM play-by-play commentary timing when to speak latency real-time sports narrator design) [completed, out 4628 chars]
  - ⚙ WebSearch(query=AWS Polly 中文声音 zhiyu 智能语音交互 CosyVoice 商用 对比 音色 2025) [completed, out 2887 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebSearch(query=whisperx forced alignment word timestamps subtitle generation python) [completed, out 2263 chars]
  - ⚙ WebSearch(query=NBA basketball play-by-play commentary generation GPT template slot filling data-to-text hallucination numbers) [completed, out 4673 chars]

--- [ASSISTANT] ---

技术搜索基本覆盖。现在快速查看项目内 SOUL 纪律与 narrate 现状，让报告贴合项目。

**tools:**
  - ⚙ Bash(command=cd "/d/Desktop/NBA AWS" && grep -ril "SOUL" --include="*.md" . 2>/dev/null | head -20) [completed, out 952 chars]
  - ⚙ Bash(command=cd "/d/Desktop/NBA AWS" && ls knowledge_base/ 2>/dev/null; ls cv/events/ 2>/dev/null; find . -maxdepth 2 -inam) [completed, out 313 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ Bash(command=cd "/d/Desktop/NBA AWS" && grep -h -A5 -B2 "SOUL" "Handoff+对话记录.md" 2>/dev/null | head -60) [completed, out 1653 chars]

===== [USER @ 2026-10-04 03:41] =====

The TodoWrite tool hasn't been used recently. If you're working on tasks that would benefit from tracking progress, consider using the TodoWrite tool to track progress. Also consider cleaning up the todo list if has become stale and no longer matches what you are working on. Only use it if it's relevant to the current work. This is just a gentle reminder - ignore if not applicable.

Here are the existing contents of your todo list:

[1. [in_progress] 调研体育解说生成论文/开源项目（LLM/NLG）
2. [pending] 调研中文 TTS 方案（CosyVoice/fish-speech/GPT-SoVITS/Edge-TTS/云服务）
3. [pending] 调研解说感技术：prosody/数字读法/中英混读/SSML
4. [pending] 调研混音工程：ffmpeg ducking/时间轴对齐
5. [pending] 调研字幕 burn-in 与卡拉OK逐字高亮
6. [pending] 调研 LLM 解说编排 prompt 工程与时机控制
7. [pending] 汇总结构化报告：推荐+备选+理由+信息源]

--- [ASSISTANT] ---

项目里已有 SOUL.md、voice 模块和风格包。深入查看现状以便报告可直接落地。

**tools:**
  - ⚙ Bash(command=cd "/d/Desktop/NBA AWS" && find agent -type f -name "*.md" | head -30 && echo "---" && find agent -type d | he) [completed, out 775 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ Read(file_path=D:\Desktop\NBA AWS\agent\personality\SOUL.md) [completed, out 856 chars]
  - ⚙ Bash(command=cd "/d/Desktop/NBA AWS" && ls agent/commentator/voice/ agent/commentator/runtime/ agent/commentator/tools/ 2>/) [completed, out 289 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ Read(file_path=D:\Desktop\NBA AWS\agent\commentator\voice\tts_fallback.py) [completed, out 1040 chars]

--- [ASSISTANT] ---

项目现状清楚了：TTS 只有 Polly 云端兜底，离线 TTS 是空白。补最后两个搜索。

**tools:**
  - ⚙ WebSearch(query=RealtimeTTS python library engines edge-tts azure elevenlabs fallback latency) [completed, out 4731 chars]
  - ⚙ WebSearch(query=中文TTS 中英混合 球员名 英文名读法 拼音替换 词典 CosyVoice instruct 情感 语气控制) [completed, out 2054 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ TodoWrite({"todos": [{"content": "调研体育解说生成论文/开源项目（LLM/NLG）", "priority": "high", "status": "completed"}, {"con) [completed, out 1259 chars]

--- [ASSISTANT] ---

调研完成。以下为最终报告。

---

# NBA 黑客松 narrate 环节技术调研报告

**调研结论先行（6 天 / Python / 离线优先最佳组合）**

```
解说词生成：文本 LLM（API 或本地 GLM-4）+ 模板插槽，输入=CV事件JSON（narrate=true）+ RAG背景
     ↓  SOUL 契约 [{"t":秒, "text":"≤60字"}]（已有，勿改）
文本预处理：cn2an 数字转中文 + 球员名中英词典（Harden→哈登）——送TTS前全部转好，不赌TTS黑盒
     ↓
TTS 主力：CosyVoice 3（Fun-CosyVoice3-0.5B-2512，Apache-2.0，0.5B 单卡离线）
     备援：Polly Zhiyu（项目已有 tts_fallback.py）→ edge-tts（开发期零GPU快速迭代）
     ↓
摆放+混音：ffmpeg adelay 按事件 t 精确摆放每句 + sidechaincompress 解说压低现场声 + amix
     ↓
字幕：WhisperX 对 TTS 音频做逐字强制对齐 → 生成 ASS（\kf 卡拉OK扫色）→ ffmpeg subtitles burn-in
```

## 零、项目现状盘点（调研中核实，报告建议据此落地）

- `agent/commentator/` 骨架已存在：`tools/`（query_events / official_metric / similar_plays / replay_moment）、`runtime/`（cli / http_server）、`voice/`（bridge=Sonic 协议、tts_fallback=**仅 Polly Zhiyu**、caption 字幕保底）
- `agent/personality/SOUL.md` 已定死输出契约：纯 JSON 数组 `[{"t":事件秒,"text":"≤60字"}]`，narrate=true 才成句，actors 只有 track id 时用泛称——**这个契约对 TTS/混音层是黄金接口，60字≈12s@5字/s，直接决定事件间隔预算**
- eval 已有 c4（编造队名 FAIL→补丁后 10.0）/ c5（比分缺失诚实声明 10.0）回归用例，narrate 层改动可复用
- **缺口即本次调研重点**：离线 TTS、事件→音轨时间轴摆放、ducking 混音、字幕 burn-in 全部空白

## 一、体育解说生成：论文与开源项目

| 项目/论文 | 是什么 | 对我们的用处 |
|---|---|---|
| **LiveCC** (CVPR 2025) | 首个"边看边说"实时视频解说 VLM，Qwen2-VL-7B 基座，526K 流式转写数据训练；权重 `chenjoya/LiveCC-7B-Instruct` (HF) | 7B VLM 需多卡，6 天内不现实；仅作路演"业界前沿"引用与"流式解说"叙事 |
| **soccer-comment** (WACV 2025) | **多模态 LLM + RAG 生成足球解说**（Video-LLaVA 微调 + `retrieval/` 目录，SoccerNet 数据） | 与我们"CV事件+RAG→解说"架构最像的学术验证；证明该路线成立。同样需要训练，参考其 RAG 拼接思路即可 |
| AI-Generated Game Commentary: A Survey (arXiv 2505) | AIGGC 任务综述（2025-06） | 写文档/答辩时引用，快速覆盖全领域 |
| MIKE 系统 (Tanaka-Ishii 1998, ACL) | 经典"内容选择→生成"两段式体育解说 | 我们的 narrate 标志=内容选择层的直接对应物 |
| Chen et al. 2019 (ACL) 模板+神经混合 data-to-text | 模板插槽与神经生成混合，显著降低事实错误 | **与 SOUL 纪律最契合的范式**：数字走模板插槽、措辞走 LLM |
| "Input Matters" (arXiv) | play-by-play 输入的结构化程度直接影响 LLM 解说质量 | 我们的事件 JSON 结构化输入已是正确姿势 |
| "Towards Automatic Soccer Commentary Generation" (arXiv 2026) | 指出端到端解说"事实不足"，需知识增强 | 支撑"RAG 背景层 + 事件事实层"双层设计 |

**推荐路线（6 天现实约束）**：不训练任何模型。文本 LLM + 双层上下文（事实层=本场事件 JSON 唯一事实源；背景层=similar_plays/球员资料 RAG，SOUL 已规定其只作历史背景）+ 模板插槽管数字。

**信息源**：https://github.com/Showlab/LiveCC ｜ https://arxiv.org/abs/2504.16030 ｜ https://github.com/codepassionor/soccer-comment ｜ https://aclanthology.org（MIKE、Chen2019 搜标题）

## 二、中文 TTS 方案对比（2025-2026 现状）

| 方案 | 延迟 | 自然度/中文 | 情感/语速控制 | 许可 | 6天适配度 |
|---|---|---|---|---|---|
| **CosyVoice 3**（Fun-CosyVoice3-0.5B-2512）★主力 | 流式低至 150ms | 9 语言+18 中文方言，RL 版 test-zh CER 0.81 | **自然语言指令控制**（情感/语速/音量/方言） | Apache-2.0 | 离线、单卡 0.5B、`D:/anaconda3` 可跑 |
| CosyVoice 2（CosyVoice2-0.5B）备选 | 流式 150ms，vLLM/TensorRT 加速约 4x | 成熟稳定、生态最广 | instruct 模式 + 细粒度标签（`[laugh]0.5` 等） | Apache-2.0 | 更保守的选择 |
| edge-tts（rany2，MIT） | 云端快 | zh-CN-XiaoxiaoNeural 等 | rate/pitch/volume SSML 参数 | 免费、**非官方接口** | 开发期零 GPU 验证全链路最快；**2025 年起微软加 DRM 验证，403 风险，须 ≥6.1.x**，无 SLA——**不可作比赛日主力** |
| GPT-SoVITS（RVC-Boss，MIT，v2Pro/v2ProPlus） | 中等（AR） | 中文强，5s 零样本/1min 少样本克隆 | 依参考音频情绪，无显式情感标签 | MIT 可商用，**但克隆真人解说员声音有肖像权/声音权风险** | 黑客松演示不建议克隆苏群/杨健等真人 |
| AWS Polly（Zhiyu） | 云端快 | 中文音色少（Zhiyu/Yuze） | SSML prosody/newscaster | 按字符计费、商用明确 | **项目已有兜底**，保留 |
| 阿里云百炼 CosyVoice / Qwen-Audio-TTS | 流式 | 音色最多、方言、中英混说、情感标签直接嵌 text | 强 | 国内商用合规 | 无网/风控时不可用，作在线增强 |
| Qwen3-TTS（2026-01 技术报告） | 新开源多语言 | 中英等 10 语言，声音克隆+设计 | — | 开源 | 时间线太新，盯一下即可 |

**推荐**：CosyVoice 3 本地为主（比赛现场断网可用、指令控制直接映射到我们的 passionate/calm-analyst/humor 风格包），Polly 兜底链保留，edge-tts 只用于开发期。**信息源**：https://github.com/FunAudioLLM/CosyVoice ｜ https://github.com/rany2/edge-tts ｜ https://github.com/RVC-Boss/GPT-SoVITS ｜ https://aws.amazon.com/cn/blogs/china/meet-zhiyu-the-first-mandarin-chinese-voice-for-amazon-polly ｜ https://help.aliyun.com/zh/model-studio/realtime-tts-user-guide

## 三、解说感的关键技术（数字/中英混读/情绪）

1. **数字读法（“一百一十二比一百零八”）**——推荐**送 TTS 前用 Python 预处理，不赌 TTS 内置 TN**：
   - `cn2an` 库做 112→一百一十二；比分统一模板 `"112:108"` → `"{cn(home)}比{cn(away)}"`；球衣号 13→“十三号”逐个转换。SOUL 纪律下数字全部来自结构化 JSON，预处理点唯一、可测试、可演示（评审看得见“数据准确性”）
   - CosyVoice 3 虽内置文本归一化（无需传统前端即可读数字），但黑盒行为在现场不可控；云服务侧对应能力是 SSML `<say-as interpret-as="cardinal|digits">`（Polly/Google 支持，“112 整体读”vs"211 逐位读"的区别）
2. **中英球员名**：预处理词典替换最稳（Harden→哈登、Doncic→东契奇），词典从两队知识库中英对照字段直接生成；CosyVoice 3 另有**发音填充**（中文拼音 / 英文 CMU 音素 inline 标注）处理词典覆盖不到的名字。参考：sherpa-onnx 混合模型对英文名的局限讨论 https://github.com/k2-fsa/sherpa-onnx/issues/2730
3. **情绪随比分焦灼变化**：编排层规则（分差≤5 且 末节 → 切 passionate 风格包）→ CosyVoice 3 指令（“用激动、加速的语气说”）或 edge-tts 的 `rate=+15%`；云端（百炼/讯飞/火山）有情感发音人但违反离线优先。
4. **信息源**：https://github.com/FunAudioLLM/CosyVoice ｜ https://zhuanlan.zhihu.com（PaddleSpeech TN 课程，“112→一百一十二”经典示例）｜ https://docs.aws.amazon.com（Polly SSML）

## 四、混音工程（ducking + 时间轴对齐）

**标准做法（直接可用）**——解说 asplit 两路，一路驱动 sidechaincompress 压低原视频现场声，一路混回：

```bash
ffmpeg -i game.mp4 -f lavfi -i anullsrc...  # 原视频
# 每句解说 wav 按事件 t 摆放：adelay=t*1000|t*1000（句多则多路输入）
ffmpeg -i game.mp4 -i comm.wav -filter_complex \
"[1:a]asplit=2[sc][mix];[0:a][sc]sidechaincompress=threshold=0.003:ratio=20[bg];[bg][mix]amix=inputs=2:duration=first" out.mp4
```

- 参数起点：`threshold≈0.003、ratio≈20`，attack 取快（音乐快速低头）release 取慢（解说结束后缓升），实例来自 SoniTranslate（B站翻译配音同款方案）
- **时间轴对齐工程模式**：SOUL 契约的 `"t"` 直接就是 adelay 毫秒数，零换算；每句独立 wav 便于（a）WhisperX 逐字对齐打字幕（b）检测句长是否溢出下一事件窗口，溢出则编排层截短重生成（60 字上限已在 SOUL 定死）
- pydub 可做 Python 内简单 overlay（原型期方便），但重编码质量差；audiomentations 是**音频数据增强库（加噪/混响），不是混音工具**，别用错；成片一律 ffmpeg 一遍出。
- **信息源**：https://man.archlinux.org/man/ffmpeg-filters.1 ｜ SoniTranslate ducking 命令： https://github.com/R3gm/SoniTranslate

## 五、字幕与卡拉OK逐字呈现

- **句级**：`pysubs2` 生成 SRT/ASS → `ffmpeg -vf subtitles=commentary.ass` burn-in（libass；Windows 路径冒号反斜杠要转义，`fontsdir` 处理字体）
- **逐字卡拉OK**：ASS `\k`（厘秒单位）整块变色 / `\kf` 从左到右扫色高亮；**逐字时间戳来源 = WhisperX 对每句 TTS wav 做词级强制对齐**（wav2vec2 CTC 对齐，比 whisper-timestamped 的交叉注意力更准；中文天然按字切）；一站式参考实现 `Mihaly-Ma/karaoke-video-maker`（YouTube→逐字扫色成品视频，内部即 ASS 生成+ffmpeg 渲染）
- 坑：`\k` 时长从该 Dialogue 行起始累计，与行起止时间无关；PrimaryColour=初始色、SecondaryColour=卡拉OK高亮色。
- **信息源**：https://github.com/m-bain/whisperX ｜ https://github.com/Mihaly-Ma/karaoke-video-maker ｜ https://pypi.org/project/pysubs2/

## 六、LLM 解说编排（时机 / persona / 多模型分工）

- **何时说**：文献明确结论——“何时开口”不是 LLM 涌现能力，必须显式规则化（"Speak or Stay Silent"）。Real-Time VLM Commentary Benchmark 用二元标注（是否值得 play-by-play）训练判定——**我们已有等价物：事件流的 narrate=true 标志（SOUL 第 3 条），这就是内容选择层，无需新造**。补充一条工程规则：相邻 narrate 事件间隔 < 上一句预计时长（字数/5 秒）时，降级合并或舍弃次要句
- **说多长**：SOUL ≤60 字硬上限 + TTS 实际时长反馈截断闭环
- **persona**：已有 4 风格包（passionate/calm-analyst/humor/play-by-play.en）+ 比分状态机切风格，比单一 persona 更有“解说感层次”
- **多模型分工（cascade）**：快模型（GLM-4-Flash/Qwen-turbo 级，秒级）逐事件产 ≤60 字 play-by-play；大模型（GLM-4.6 级）仅在中场/关键回合暂停窗口产 100-200 字战术深度分析（RAG 注入交锋史/球员数据）。我们是离线成片，文献的 500ms-1s"live 感"延迟预算不构成硬约束，质量优先
- **与 SOUL“禁编造数字”的结合（重点回答）**：
  1. **数字/人名/比分只进不出模板插槽**：LLM prompt 中事实字段以 `{{slot}}` 占位符给出，要求原样保留；生成后 **regex 守门校验**——文本中出现的每个数字、每个球员名必须能在该事件 JSON 中找到，找不到即拒收重生成（c4 用例已证明 LLM 会编造，补丁已证明规则有效）
  2. **TN/词典前置**：数字转中文、英文转中文俗译在 TTS 预处理层统一做（见第三节），LLM 输出保持阿拉伯数字反而便于校验
  3. **null=诚实降级**：沿 SOUL“工具返回 null → 说数据暂不可用”，c5 用例 10.0 分证明该策略评审友好
  4. **similar_plays 只做背景**：检索结果注入 prompt 时显式标注“历史背景，禁止当本场事实”——SOUL 已有此条，编排层负责在 prompt 模板里物化
- **信息源**：https://aclanthology.org（MARS-Bench，真实 play-by-play 多轮基准）｜ "Input Matters" arXiv ｜ https://hackernoon.com（Voice Agent Latency Playbook，STT→LLM→TTS 全链路延迟拆解）

## 七、6 天落地排期建议

| 天 | 交付 |
|---|---|
| D1-2 | edge-tts/Polly 打通 `事件JSON→解说词→逐句wav→adelay摆放→amix` 最小成片（先有片再看效果） |
| D2-4 | CosyVoice 3 本地部署（anaconda 环境）+ cn2an/球员名词典预处理 + 风格→instruct 指令映射 |
| D3-5 | sidechaincompress ducking 替换裸 amix；WhisperX 逐字对齐→ASS 句级字幕→\kf 卡拉OK burn-in |
| D5-6 | 编排层（narrate 窗口预算/风格状态机/快慢模型分工）+ 数字守门校验 + c4/c5 回归 + 换视频可跑演练 |

**关键风险**：edge-tts 403（仅开发用）；CosyVoice 3 权重分发不如 v2 集中（ModelScope `FunAudioLLM/Fun-CosyVoice3-0.5B-2512`，需提前下载缓存）；克隆真人解说员声音的法律风险（不克隆，用官方音色）。


---
*统计: 工具调用 29 次, reasoning 块 16 个*