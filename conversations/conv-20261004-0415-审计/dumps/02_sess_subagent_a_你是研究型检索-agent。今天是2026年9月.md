# DUMP 02 · 你是研究型检索 agent。今天是2026年9月29日。请用 WebSearch 和 WebFetch 做"ver...

- session: sess_subagent_agent_e7097865-fea4-4ea6-9c93-2b4ef7303d8c
- 类型: subagent_child  父会话: sess_5bfe5bff-0f6e-47f9-88d2-e87ba072d678
- 时间: 2026-09-29 00:42 -> 2026-09-29 01:05  消息数: 40

===== [USER @ 2026-09-29 00:42] =====

你是研究型检索 agent。今天是2026年9月29日。请用 WebSearch 和 WebFetch 做"very thorough"级别的全网检索（以 Hugging Face hub 为主，兼顾 ModelScope 魔搭社区 modelscope.cn），并用 WebFetch 打开关键模型/数据集页面核实其真实存在（拿到确切 model id）。

【背景】一个 12 小时黑客松：输入 NBA 比赛转播视频片段（约48秒），AI Agent 自动产出叠加数据可视化与战术标注的解说视频，并配中文语音解说。部署在 AWS（Bedrock 提供闭源模型 API，也可 SageMaker/GPU 实例部署开源权重；外部 API 也允许但密钥需安全保管）。团队计划：用 ASR(Whisper等) 把解说视频转文字、FFmpeg 抽帧建立"画面-解说"对应数据集，建 RAG 知识库；需要球员姿态/动作识别（YOLO/MediaPipe 类）；需要中文 TTS 与可能的全双工语音交互；需要视频多模态大模型理解战术画面。

【检索与核实清单】
1. 检测/跟踪/姿态类模型在 HF 上的现成权重：RT-DETR、D-FINE、RF-DETR、YOLO11/YOLOv10、RTMPose/RTMO、ViTPose、Sapiens、MediaPipe；篮球场景专用模型（搜 "basketball player detection huggingface"、"basketball court detection huggingface"、"sports ball detection huggingface"），给出具体 model id 与链接。
2. 视频多模态大模型（能吃视频帧、回答战术问题）：Qwen2.5-VL / Qwen3-VL 系列各尺寸、InternVL3.5、GLM-4.5V/GLM-4.6V?、VideoLLaMA3、LLaVA-Video、Oryx 等——给出 model id、参数规模、许可证、视频输入方式（抽帧数上限）、HF 链接。
3. 中文 TTS（要有情感/风格，最好支持零样本克隆）：CosyVoice 2 / CosyVoice3?、Fish-Speech/OpenAudio、GPT-SoVITS、IndexTTS-2、ChatTTS、MegaTTS3、F5-TTS 等——model id、许可证、克隆能力、商用限制。
4. ASR：Whisper large-v3 / distil-whisper、FunASR Paraformer、SenseVoice——适合中文体育解说转写的推荐。
5. 全双工/语音对话模型：Qwen2.5-Omni / Qwen3-Omni、GLM-4-Voice、MiniCPM-o 2.6、Step-Audio 2、Kimi-Audio、LLaMA-Omni 等——哪个开源可部署、中文效果好。
6. 文本 LLM（中文解说文案生成，可微调）：Qwen3 系列(235B/32B/8B)、DeepSeek-V3.x/R1、GLM-4.6 等——给 model id 与许可证。
7. 体育相关数据集：解说字幕数据集（SportsSum? SoccerNet captions? 中文体育解说语料）、篮球动作/战术数据集在 HF/ModelScope 上有没有。
8. ModelScope 魔搭上上述中文模型的镜像与部署工具（尤其 CosyVoice、Qwen 系列、FunASR）。
9. 微调工具：LLaMA-Factory、unsloth、PEFT——12 小时比赛场景下对"目标球队多轮训练"是否现实，给出建议。

【输出要求】返回结构化中文报告：按"用途 → 推荐模型（model id + HF/ModelScope 链接 + 许可证 + 规模 + 一句话理由）"组织；给出 2-3 套组合方案（如"全 Bedrock 闭源 + 轻量开源 CV"、"开源全家桶 SageMaker/GPU"）；标注哪些模型已上架 Amazon Bedrock（如可查到）。所有 model id 必须经过 WebFetch 核实存在。

--- [ASSISTANT] ---

我将开展多轮并行检索：先做广域搜索锁定候选模型，再用 WebFetch 逐一核实 HF/ModelScope 页面真实存在，最后汇总成结构化中文报告。

## 第一轮：广域搜索

**tools:**
  - ⚙ WebSearch(query=basketball player detection model huggingface YOLO weights) [completed, out 2584 chars]
  - ⚙ WebSearch(query=basketball court detection huggingface model keypoints) [completed, out 5026 chars]
  - ⚙ WebSearch(query=RF-DETR huggingface model weights roboflow) [completed, out 2049 chars]
  - ⚙ WebSearch(query=ViTPose huggingface model weights human pose estimation) [error, out 0 chars]
  - ⚙ WebSearch(query=GLM-4.6 open weights huggingface zai-org release) [error, out 0 chars]
  - ⚙ WebSearch(query=CosyVoice 3 huggingface FunAudioLLM model) [error, out 0 chars]
  - ⚙ WebSearch(query=Qwen3-Omni huggingface model card 30B-A3B) [error, out 0 chars]

--- [ASSISTANT] ---

部分搜索因并发限制失败，改为小批量重试。

**tools:**
  - ⚙ WebSearch(query=ViTPose huggingface model weights human pose estimation) [completed, out 3467 chars]
  - ⚙ WebSearch(query=GLM-4.6 open weights huggingface zai-org release) [completed, out 1950 chars]
  - ⚙ WebSearch(query=CosyVoice 3 huggingface FunAudioLLM model) [completed, out 3470 chars]

--- [ASSISTANT] ---

继续第二轮搜索（保持小批量并行）。

**tools:**
  - ⚙ WebSearch(query=Qwen3-Omni-30B-A3B-Instruct huggingface release) [completed, out 3404 chars]
  - ⚙ WebSearch(query=RTMO pose estimation huggingface weights realtime) [completed, out 3021 chars]
  - ⚙ WebSearch(query=IndexTTS-2 huggingface IndexTeam zero-shot voice cloning license) [completed, out 2805 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebSearch(query=Step-Audio-2-mini huggingface stepfun-ai Apache license) [completed, out 1649 chars]
  - ⚙ WebSearch(query=VideoLLaMA3-7B huggingface DAMO-NLP-SG video frames) [completed, out 2186 chars]
  - ⚙ WebSearch(query=SoccerNet captions dataset huggingface sports commentary) [completed, out 2928 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebSearch(query=Amazon Bedrock 2026 新增模型 Qwen DeepSeek GLM 开源模型 清单) [completed, out 5151 chars]
  - ⚙ WebSearch(query=DeepSeek-V3.2 open weights huggingface license MIT) [completed, out 2079 chars]
  - ⚙ WebSearch(query=D-FINE huggingface Peterande object detection model weights) [completed, out 3662 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebSearch(query=facebook sapiens huggingface pose 1b model id) [completed, out 1209 chars]
  - ⚙ WebSearch(query=fishaudio openaudio-s1-mini huggingface license voice cloning) [completed, out 3581 chars]
  - ⚙ WebSearch(query=F5-TTS huggingface SWivid license checkpoint commercial) [completed, out 2468 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebSearch(query=Qwen3-VL 模型尺寸 8B 4B 30B-A3B 235B huggingface 许可证) [completed, out 2645 chars]
  - ⚙ WebSearch(query=InternVL3.5 huggingface OpenGVLab model sizes 8B 38B license) [completed, out 2915 chars]
  - ⚙ WebSearch(query=GLM-4-Voice huggingface THUDM model 权重 中文语音) [completed, out 2199 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebSearch(query=SportsSum 中文体育解说 数据集 huggingface dataset) [completed, out 1647 chars]
  - ⚙ WebSearch(query=ModelScope CosyVoice2-0.5B FunASR paraformer-zh 魔搭 镜像下载) [completed, out 2396 chars]
  - ⚙ WebSearch(query=MiniCPM-o 2.6 huggingface openbmb license full-duplex streaming) [completed, out 2256 chars]

--- [ASSISTANT] ---

现在开始用 WebFetch 核实关键模型页面（分小批并行，先核实视频多模态大模型）。

**tools:**
  - ⚙ WebFetch(url=https://huggingface.co/Qwen/Qwen3-VL-8B-Instruct) [error, out 0 chars]
  - ⚙ WebFetch(url=https://huggingface.co/Qwen/Qwen2.5-VL-7B-Instruct) [error, out 0 chars]
  - ⚙ WebFetch(url=https://huggingface.co/OpenGVLab/InternVL3_5-8B) [error, out 0 chars]

--- [ASSISTANT] ---

直接 WebFetch 到 huggingface.co 超时（DNS 异常）。改用 Bash 的 curl 走 HF API 接口核实，并尝试 hf-mirror.com。

**tools:**
  - ⚙ Bash(command=curl -s -m 20 -o /dev/null -w "%{http_code}" "https://huggingface.co/api/models/Qwen/Qwen2.5-VL-7B-Instruct" &) [completed, out 16 chars]
  - ⚙ WebFetch(url=https://hf-mirror.com/Qwen/Qwen3-VL-8B-Instruct) [completed, out 404 chars]

===== [USER @ 2026-09-29 00:50] =====

The TodoWrite tool hasn't been used recently. If you're working on tasks that would benefit from tracking progress, consider using the TodoWrite tool to track progress. Also consider cleaning up the todo list if has become stale and no longer matches what you are working on. Only use it if it's relevant to the current work. This is just a gentle reminder - ignore if not applicable.

--- [ASSISTANT] ---

hf-mirror.com 可访问。我将用它核实所有 HF 页面。先建个任务清单跟踪进度。

**tools:**
  - ⚙ TodoWrite({"todos": [{"content": "广域搜索锁定候选模型（已完成大部分）", "status": "completed", "priority": "high"}, {"content":) [completed, out 1264 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebFetch(url=https://hf-mirror.com/Qwen/Qwen2.5-VL-7B-Instruct) [completed, out 342 chars]
  - ⚙ WebFetch(url=https://hf-mirror.com/Qwen/Qwen3-VL-30B-A3B-Instruct) [completed, out 422 chars]
  - ⚙ WebFetch(url=https://hf-mirror.com/DAMO-NLP-SG/VideoLLaMA3-7B) [completed, out 262 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebFetch(url=https://hf-mirror.com/OpenGVLab/InternVL3_5-8B) [completed, out 372 chars]
  - ⚙ WebFetch(url=https://hf-mirror.com/zai-org/GLM-4.5V) [completed, out 236 chars]
  - ⚙ WebFetch(url=https://hf-mirror.com/llava-hf/LLaVA-NeXT-Video-7B-hf) [completed, out 474 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebSearch(query=Oryx-1.5-7B huggingface model video language) [completed, out 2646 chars]
  - ⚙ WebFetch(url=https://hf-mirror.com/Qwen/Qwen3-Omni-30B-A3B-Instruct) [completed, out 481 chars]
  - ⚙ WebFetch(url=https://hf-mirror.com/Qwen/Qwen2.5-Omni-7B) [completed, out 449 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebFetch(url=https://hf-mirror.com/THUDM/glm-4-voice-9b) [completed, out 348 chars]
  - ⚙ WebFetch(url=https://hf-mirror.com/openbmb/MiniCPM-o-2_6) [completed, out 291 chars]
  - ⚙ WebFetch(url=https://hf-mirror.com/stepfun-ai/Step-Audio-2-mini) [completed, out 276 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebFetch(url=https://hf-mirror.com/FunAudioLLM/CosyVoice2-0.5B) [completed, out 442 chars]
  - ⚙ WebFetch(url=https://hf-mirror.com/FunAudioLLM/Fun-CosyVoice3-0.5B-2512) [completed, out 570 chars]
  - ⚙ WebFetch(url=https://hf-mirror.com/fishaudio/openaudio-s1-mini) [completed, out 524 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebFetch(url=https://hf-mirror.com/IndexTeam/IndexTTS-2) [completed, out 357 chars]
  - ⚙ WebFetch(url=https://hf-mirror.com/RVC-Boss/GPT-SoVITS) [completed, out 218 chars]
  - ⚙ WebFetch(url=https://hf-mirror.com/SWivid/F5-TTS) [completed, out 246 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebFetch(url=https://hf-mirror.com/2Noise/ChatTTS) [completed, out 314 chars]
  - ⚙ WebFetch(url=https://hf-mirror.com/ByteDance/MegaTTS3) [completed, out 355 chars]
  - ⚙ WebFetch(url=https://hf-mirror.com/openai/whisper-large-v3) [completed, out 236 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebFetch(url=https://hf-mirror.com/FunAudioLLM/SenseVoiceSmall) [completed, out 374 chars]
  - ⚙ WebFetch(url=https://hf-mirror.com/distil-whisper/distil-large-v3) [completed, out 190 chars]
  - ⚙ WebFetch(url=https://modelscope.cn/models/iic/speech_paraformer-large_asr_nat-zh-cn-16k-common-vocab8404-pytorch) [completed, out 385 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebFetch(url=https://hf-mirror.com/Qwen/Qwen3-235B-A22B-Instruct-2507) [completed, out 176 chars]
  - ⚙ WebFetch(url=https://hf-mirror.com/deepseek-ai/DeepSeek-V3.2) [completed, out 262 chars]
  - ⚙ WebFetch(url=https://hf-mirror.com/zai-org/GLM-4.6) [completed, out 151 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebFetch(url=https://hf-mirror.com/Qwen/Qwen3-8B) [completed, out 90 chars]
  - ⚙ WebFetch(url=https://hf-mirror.com/deepseek-ai/DeepSeek-R1) [completed, out 144 chars]
  - ⚙ WebFetch(url=https://hf-mirror.com/PekingU/rtdetr_r50vd) [completed, out 199 chars]

===== [USER @ 2026-09-29 00:55] =====

The TodoWrite tool hasn't been used recently. If you're working on tasks that would benefit from tracking progress, consider using the TodoWrite tool to track progress. Also consider cleaning up the todo list if has become stale and no longer matches what you are working on. Only use it if it's relevant to the current work. This is just a gentle reminder - ignore if not applicable.

Here are the existing contents of your todo list:

[1. [completed] 广域搜索锁定候选模型（已完成大部分）
2. [in_progress] 核实视频多模态大模型 HF 页面（Qwen2.5/3-VL、InternVL3.5、GLM-4.5V、VideoLLaMA3、LLaVA-Video、Oryx）
3. [pending] 核实中文 TTS（CosyVoice2/3、Fish-OpenAudio、GPT-SoVITS、IndexTTS-2、ChatTTS、MegaTTS3、F5-TTS）
4. [pending] 核实 ASR（whisper-large-v3、distil-whisper、SenseVoice、Paraformer）
5. [pending] 核实全双工语音模型（Qwen3-Omni、Qwen2.5-Omni、GLM-4-Voice、MiniCPM-o、Step-Audio-2、Kimi-Audio、LLaMA-Omni2）
6. [pending] 核实文本 LLM（Qwen3、DeepSeek-V3.x/R1、GLM-4.6）
7. [pending] 核实 CV 检测/姿态模型（RT-DETR、D-FINE、RF-DETR、YOLO11/v10、ViTPose、RTMO、Sapiens、篮球专用）
8. [pending] 核实数据集（SportsSum/SGSum、SoccerNet、篮球数据集）
9. [pending] 核实 ModelScope 镜像（CosyVoice、Qwen、FunASR）
10. [pending] 核实微调工具（LLaMA-Factory、unsloth、PEFT）
11. [pending] 汇总输出结构化中文报告（含组合方案与 Bedrock 上架情况）]

--- [ASSISTANT] ---


**tools:**
  - ⚙ TodoWrite({"todos": [{"content": "广域搜索锁定候选模型（已完成大部分）", "priority": "high", "status": "completed"}, {"content":) [completed, out 2379 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebFetch(url=https://hf-mirror.com/moonshotai/Kimi-Audio-7B-Instruct) [completed, out 346 chars]
  - ⚙ WebFetch(url=https://hf-mirror.com/ictnlp/LLaMA-Omni2-7B) [completed, out 438 chars]
  - ⚙ WebFetch(url=https://hf-mirror.com/Ultralytics/YOLO11) [completed, out 232 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebFetch(url=https://hf-mirror.com/Thastp/rf-detr-base) [completed, out 260 chars]
  - ⚙ WebFetch(url=https://hf-mirror.com/facebook/sapiens-pose-1b) [completed, out 292 chars]
  - ⚙ WebFetch(url=https://hf-mirror.com/api/models?search=basketball&limit=50) [completed, out 1755 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebFetch(url=https://hf-mirror.com/api/models?search=basketball%20player&limit=30) [completed, out 460 chars]
  - ⚙ WebFetch(url=https://hf-mirror.com/api/datasets?search=basketball&limit=50) [completed, out 1179 chars]
  - ⚙ WebFetch(url=https://hf-mirror.com/api/datasets?search=SportsSum&limit=20) [completed, out 169 chars]

--- [ASSISTANT] ---

发现了重要的篮球专用模型与数据集线索，现在逐一核实。

**tools:**
  - ⚙ WebFetch(url=https://hf-mirror.com/Statslane/Player_detection_basketball) [completed, out 270 chars]
  - ⚙ WebFetch(url=https://hf-mirror.com/koppolusameer/rfdetr-basketball-player-ball-referee-detection) [completed, out 311 chars]
  - ⚙ WebFetch(url=https://hf-mirror.com/Lumos-88/YOLO11-fine-tuned-for-basketball-detection) [completed, out 272 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebFetch(url=https://hf-mirror.com/usyd-community/vitpose-base-simple) [completed, out 212 chars]
  - ⚙ WebFetch(url=https://hf-mirror.com/api/models?search=dfine&limit=20) [completed, out 1104 chars]
  - ⚙ WebFetch(url=https://hf-mirror.com/api/models?search=rtmo&limit=20) [completed, out 491 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebFetch(url=https://hf-mirror.com/zai-org/GLM-4.6V) [completed, out 397 chars]
  - ⚙ WebFetch(url=https://hf-mirror.com/api/models?search=yolov10&limit=10) [completed, out 659 chars]
  - ⚙ WebFetch(url=https://hf-mirror.com/datasets/GEM/sportsett_basketball) [completed, out 428 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebFetch(url=https://hf-mirror.com/datasets/CCCP-Admiral/K-SportsSum-BetterMapped-CN) [completed, out 445 chars]
  - ⚙ WebFetch(url=https://hf-mirror.com/api/datasets?search=SoccerNet&limit=20) [completed, out 990 chars]
  - ⚙ WebFetch(url=https://hf-mirror.com/hiyouga/LLaMA-Factory) [completed, out 218 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebFetch(url=https://github.com/hiyouga/LLaMA-Factory) [completed, out 368 chars]
  - ⚙ WebFetch(url=https://github.com/unslothai/unsloth) [completed, out 441 chars]
  - ⚙ WebFetch(url=https://modelscope.cn/models/iic/CosyVoice2-0.5B) [completed, out 276 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebFetch(url=https://hf-mirror.com/Qwen/Qwen3-32B) [completed, out 89 chars]
  - ⚙ WebFetch(url=https://hf-mirror.com/api/models?search=Oryx&limit=10) [completed, out 824 chars]
  - ⚙ WebFetch(url=https://modelscope.cn/models/Qwen/Qwen3-VL-8B-Instruct) [completed, out 126 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebFetch(url=https://hf-mirror.com/api/models?author=Oryx&limit=50) [completed, out 48 chars]
  - ⚙ WebFetch(url=https://github.com/index-tts/index-tts) [completed, out 483 chars]

===== [USER @ 2026-09-29 01:00] =====

The TodoWrite tool hasn't been used recently. If you're working on tasks that would benefit from tracking progress, consider using the TodoWrite tool to track progress. Also consider cleaning up the todo list if has become stale and no longer matches what you are working on. Only use it if it's relevant to the current work. This is just a gentle reminder - ignore if not applicable.

Here are the existing contents of your todo list:

[1. [completed] 广域搜索锁定候选模型（已完成大部分）
2. [completed] 核实视频多模态大模型 HF 页面
3. [completed] 核实中文 TTS（CosyVoice2/3、Fish-OpenAudio、GPT-SoVITS、IndexTTS-2、ChatTTS、MegaTTS3、F5-TTS）
4. [completed] 核实 ASR（whisper-large-v3、distil-whisper、SenseVoice、Paraformer）
5. [in_progress] 核实全双工语音模型（Qwen3/2.5-Omni、GLM-4-Voice、MiniCPM-o、Step-Audio-2 已核；Kimi-Audio、LLaMA-Omni2 待核）
6. [completed] 核实文本 LLM（Qwen3、DeepSeek-V3.x/R1、GLM-4.6 已核）
7. [pending] 核实 CV 检测/姿态模型（RT-DETR 已核；D-FINE、RF-DETR、YOLO11、ViTPose、Sapiens、篮球专用 待核）
8. [pending] 核实数据集（SportsSum/SGSum、SoccerNet、篮球数据集）
9. [pending] 核实 ModelScope 镜像（CosyVoice、Qwen、FunASR）
10. [pending] 核实微调工具（LLaMA-Factory、unsloth、PEFT）
11. [pending] 汇总输出结构化中文报告（含组合方案与 Bedrock 上架情况）]

--- [ASSISTANT] ---

IndexTTS-2 许可证有重要更正（GitHub 显示为 bilibili 专有许可而非 Apache）。做最后一批核实。

**tools:**
  - ⚙ WebFetch(url=https://github.com/RVC-Boss/GPT-SoVITS) [completed, out 587 chars]
  - ⚙ WebFetch(url=https://github.com/huggingface/peft) [completed, out 312 chars]
  - ⚙ WebSearch(query=Amazon Bedrock Qwen3 DeepSeek-V3.1 available announcement September 2025 model IDs) [completed, out 4451 chars]

--- [ASSISTANT] ---

所有关键核实完成。更新任务状态并输出最终报告。

**tools:**
  - ⚙ TodoWrite({"todos": [{"content": "广域搜索锁定候选模型", "priority": "high", "status": "completed"}, {"content": "核实视频多模) [completed, out 1984 chars]

--- [ASSISTANT] ---

# NBA 黑客松模型选型检索报告（2026-09-29）

核实方式说明：本环境直连 huggingface.co 超时，所有 HF 页面均通过镜像站 hf-mirror.com（同源同路径）以 WebFetch 逐一打开核实；GitHub 页面直接核实。除特别标注“未核实”外，下列 model id 均已确认页面真实存在。

---

## 一、CV 感知：检测 / 跟踪 / 姿态

**通用检测器（人/球/场地要素）**

| 用途 | 模型 (model id) | 许可证 | 规模 | 一句话理由 |
|---|---|---|---|---|
| 多人检测（首选） | `PekingU/rtdetr_r50vd` [HF](https://huggingface.co/PekingU/rtdetr_r50vd) | Apache-2.0 | 640×640 | transformers 原生支持，RT-DETR 实时检测，COCO 预训练含 person/sports ball 类，零改动可用 |
| 更高精度检测 | `ustc-community/dfine-large-coco`、`dfine-xlarge-obj365`（[HF](https://huggingface.co/ustc-community/dfine-large-coco)，transformers 移植，已核实存在） | Apache-2.0 | S/M/L/X | D-FINE（ICLR 2025 Spotlight），Objects365 预训练版更适合微调篮球场景；官方权重在 [github.com/Peterande/D-FINE](https://github.com/Peterande/D-FINE) |
| 检测+分割 | `Thastp/rf-detr-base` [HF](https://huggingface.co/Thastp/rf-detr-base)（32.2M 参数） | 未标注（官方仓库 Apache-2.0） | base | RF-DETR（Roboflow），官方推荐用 `pip install rfdetr` 直接微调，[github.com/roboflow/rf-detr](https://github.com/roboflow/rf-detr)；Roboflow 官方博客就有“用 RF-DETR+SAM2+SigLIP 做 NBA 球员检测/跟踪/识别”的完整教程 |
| 全能检测+跟踪+姿态 | `Ultralytics/YOLO11` [HF](https://huggingface.co/Ultralytics/YOLO11) | AGPL-3.0（商用需 Ultralytics 企业许可或保持开源合规） | n/s/m/l/x | detect/segment/pose/OBB/track 一套全包，黑客松生态最省事；注意 AGPL 传染性 |
| YOLOv10 | `onnx-community/yolov10n`~`yolov10l`（[HF API 核实](https://huggingface.co/onnx-community/yolov10n)） | AGPL-3.0 | 2~7B级 | 仅 ONNX 版在 HF，建议直接用 YOLO11 替代 |

**姿态估计（球员动作识别）**

| 模型 | 许可证 | 说明 |
|---|---|---|
| `usyd-community/vitpose-base-simple` [HF](https://huggingface.co/usyd-community/vitpose-base-simple)（另有 vitpose-plus 系列） | Apache-2.0 | transformers 原生 `VitPoseForPoseEstimation`，COCO 81.1 AP，17 关键点，**动作识别首选** |
| `Xenova/RTMO-s` / `RTMO-t` / `RTMO-m` / `RTMO-l`（[HF](https://huggingface.co/Xenova/RTMO-s)） | Apache-2.0（上游 MMPose） | RTMO（CVPR 2024）一阶段多人实时姿态，ONNX 已备好，帧级实时性最好 |
| `facebook/sapiens-pose-1b` [HF](https://huggingface.co/facebook/sapiens-pose-1b) | **CC BY-NC 4.0（非商用）** | Meta，308 全身关键点，细节最丰富但重且非商用 |
| MediaPipe（Google） | Apache-2.0（代码） | 无 HF 权重，`pip install mediapipe` 即用；适合快速 demo 叠加骨架 |

**篮球场景专用（HF 上真实存在的权重，均已打开核实）**

| 模型 | 许可证 | 说明 |
|---|---|---|
| `koppolusameer/rfdetr-basketball-player-ball-referee-detection` [HF](https://huggingface.co/koppolusameer/rfdetr-basketball-player-ball-referee-detection) | Apache-2.0 | RF-DETR-nano 微调，**直接输出 球员/球/裁判 三类**，mAP50 0.74（球 0.18 较弱）；同作者还有 medium 版本（API 列表确认存在） |
| `Statslane/Player_detection_basketball` [HF](https://huggingface.co/Statslane/Player_detection_basketball) | MIT | 篮球球员检测，仓库有效但 README 为空，质量需自测 |
| `Lumos-88/YOLO11-fine-tuned-for-basketball-detection` [HF](https://huggingface.co/Lumos-88/YOLO11-fine-tuned-for-basketball-detection) | MIT | 单类篮球检测（无人机视角），配套 YOLOv8n-pose 球场关键点模型 |
| `martinjolif/yolo-football-pitch-detection`（搜索命中，未逐页核实） | — | 足球场 YOLOv8x-pose 关键点，思路可迁移到篮球场 |
| DeepSportLab / PnLCalib（GitHub，非 HF） | 开源 | 学术界最成熟的**篮球场地标定（court registration）**方案，做战术板透视叠加建议参考 |

> 建议：检测用 YOLO11 或 RF-DETR/D-FINE 官方通道 + `koppolusameer` 篮球权重冷启动；姿态用 VitPose-B 或 RTMO-s；场地标定参考 DeepSportLab/PnLCalib 论文实现，48 秒片段手工兜底也可。

---

## 二、视频多模态大模型（战术画面理解）

| 模型 (model id) | 许可证 | 规模 | 视频输入方式 | 中文 | 一句话理由 |
|---|---|---|---|---|---|
| `Qwen/Qwen2.5-VL-7B-Instruct` [HF](https://huggingface.co/Qwen/Qwen2.5-VL-7B-Instruct) | Apache-2.0 | 8.3B | messages 传 video，动态 fps + max_pixels 控抽帧，支持>1小时视频 | 支持 | 生态最成熟（vLLM/LLaMA-Factory Day-0），抽帧自由度最高，**首选** |
| `Qwen/Qwen3-VL-8B-Instruct` [HF](https://huggingface.co/Qwen/Qwen3-VL-8B-Instruct) | Apache-2.0 | ~9B | 长视频理解 + 秒级时间索引，256K 上下文 | 支持 | 比 2.5 代更强的时序定位，能答“第几秒发生了什么”，**战术问答首选**；系列另有 2B/4B/32B dense 与 `Qwen3-VL-30B-A3B-Instruct`（31B MoE 激活 3B，已核实）、235B-A22B |
| `OpenGVLab/InternVL3_5-8B` [HF](https://huggingface.co/OpenGVLab/InternVL3_5-8B) | Apache-2.0 | ~8.5B | decord 抽帧，`num_segments` 可调（示例 8~32 帧） | 支持 | 中文团队出品，中文 OCR/理解强，系列最大到 241B-A28B |
| `DAMO-NLP-SG/VideoLLaMA3-7B` [HF](https://huggingface.co/DAMO-NLP-SG/VideoLLaMA3-7B) | Apache-2.0 | 8B | `max_frames=128, fps=1`（官方示例），另有 2B 版 | 未声明 | 明确给出 128 帧上限，专为视频时序设计 |
| `zai-org/GLM-4.5V` [HF](https://huggingface.co/zai-org/GLM-4.5V) | MIT | 108B MoE 激活 12B | 原生视频标记 | 支持 | 中文最强开源视觉推理之一，但 108B 黑客松部署重 |
| `zai-org/GLM-4.6V` [HF](https://huggingface.co/zai-org/GLM-4.6V)（另有 `GLM-4.6V-Flash` 9B） | MIT | 108B / 9B | 原生视频标记，128K 上下文 | 支持 | GLM-4.6V-Flash 9B 是单卡可跑的新选择 |
| `llava-hf/LlaVA-NeXT-Video-7B-hf` [HF](https://huggingface.co/llava-hf/LLaVA-NeXT-Video-7B-hf) | Llama 2 | 7B | 训练 32 帧均匀采样 | 不支持 | 英文底座，**不推荐**本项目 |
| Oryx-1.5-7B | — | 7B | 任意时空分辨率 | — | 搜索显示有 [huggingface.co/Oryx](https://huggingface.co/Oryx) collection，但镜像 API 未能核实到该 id；且 2024 年架构已被 Qwen3-VL 全面覆盖，不建议 |

> 48 秒片段建议：2~4 fps 抽帧 ≈ 100~200 帧 → VideoLLaMA3（≤128 帧）或 Qwen2.5-VL 动态采样正好覆盖。

---

## 三、中文 TTS（情感/克隆）

| 模型 (model id) | 许可证 | 克隆/情感 | 一句话理由 |
|---|---|---|---|
| `FunAudioLLM/CosyVoice2-0.5B` [HF](https://huggingface.co/FunAudioLLM/CosyVoice2-0.5B) | **Apache-2.0** | 零样本跨语种克隆；instruct 控情感/语速/音量，支持 [laughter] 标签 | 0.5B 单卡即可，中文 18+ 方言，**黑客松首选** |
| `FunAudioLLM/Fun-CosyVoice3-0.5B-2512` [HF](https://huggingface.co/FunAudioLLM/Fun-CosyVoice3-0.5B-2512) | **Apache-2.0** | 零样本克隆 + 指令控制 + 拼音发音修补 | 2025-12 新版，150ms 双向流式，test-zh CER 0.81%，**优先试它** |
| `IndexTeam/IndexTTS-2` [HF](https://huggingface.co/IndexTeam/IndexTTS-2) | **注意：GitHub 显示为 bilibili Model Use License（非标准许可，商用需联系 indexspeech@bilibili.com）**——此前流传的“Apache-2.0”说法不实 | 零样本克隆；8 维情感向量/情感文本/情感参考音频；精确时长控制 | 中文情感表达最强之一，黑客松展示可用，商用留白 |
| `RVC-Boss/GPT-SoVITS` [GitHub](https://github.com/RVC-Boss/GPT-SoVITS)（62k stars；HF 页面需登录） | MIT | 5 秒零样本 + 1 分钟少样本微调 | 中文社区生态最厚，想打造“专属解说员音色”选它 |
| `fishaudio/openaudio-s1-mini` [HF](https://huggingface.co/fishaudio/openaudio-s1-mini) | 权重 **CC-BY-NC-SA-4.0（非商用）**，代码 Apache-2.0 | 短参考克隆，约 50 种情感标记（angry/sad/whisper…） | 表情最戏剧化，**仅演示用** |
| `ByteDance/MegaTTS3` [HF](https://huggingface.co/ByteDance/MegaTTS3) | Apache-2.0 | 零样本（需提示音频 latent） | 中英俱佳，但 WaveVAE encoder 未公开，工程略绕 |
| `SWivid/F5-TTS` [HF](https://huggingface.co/SWivid/F5-TTS) | 代码 MIT，**权重 CC-BY-NC 4.0** | 零样本克隆 | 快而稳，注意非商用权重 |
| `2Noise/ChatTTS` [HF](https://huggingface.co/2Noise/ChatTTS) | **CC-BY-NC 4.0** | 说话人/语速/笑声控制 | 对话风，解说生成非其强项，不建议 |

> 商用友好的只有：CosyVoice2/3、GPT-SoVITS（MIT）；IndexTTS-2 需联系 B 站；其余权重均非商用。

---

## 四、ASR（中文体育解说转写）

| 模型 (model id) | 许可证 | 一句话理由 |
|---|---|---|
| `FunAudioLLM/SenseVoiceSmall` [HF](https://huggingface.co/FunAudioLLM/SenseVoiceSmall) | 自定义 model-license（开放下载） | 中/粤/英/日/韩，非自回归比 Whisper-large 快 15 倍，**自带情感识别 + 掌声/欢呼等事件检测**——体育解说的 BGM 与欢呼正好用得上，**首选** |
| `openai/whisper-large-v3` [HF](https://huggingface.co/openai/whisper-large-v3) | Apache-2.0 | 1.55B，99 语言含中文，普适兜底，标点/时间戳全 |
| Paraformer（ModelScope）`iic/speech_paraformer-large_asr_nat-zh-cn-16k-common-vocab8404-pytorch` [MS](https://modelscope.cn/models/iic/speech_paraformer-large_asr_nat-zh-cn-16k-common-vocab8404-pytorch) | ModelScope 开放 | FunASR `AutoModel` 一行加载，中文热词/标点/VAD 全家桶齐全，**纯中文转写最稳** |
| `distil-whisper/distil-large-v3` [HF](https://huggingface.co/distil-whisper/distil-large-v3) | MIT | **仅英语**，本项目不适用（列出供排除） |

---

## 五、全双工 / 语音对话（若做实时交互）

| 模型 (model id) | 许可证 | 规模 | 一句话理由 |
|---|---|---|---|
| `Qwen/Qwen3-Omni-30B-A3B-Instruct` [HF](https://huggingface.co/Qwen/Qwen3-Omni-30B-A3B-Instruct) | Apache-2.0（页面元数据 other/apach 标注矛盾，以模型卡为准） | 35B MoE 激活 3B | 视频也能吃进来，语音输出 10 语言含中文，**开源全双工里能力天花板**（需 H100 级或 vLLM） |
| `Qwen/Qwen2.5-Omni-7B` [HF](https://huggingface.co/Qwen/Qwen2.5-Omni-7B) | Apache-2.0（以 LICENSE 文件为准） | ~11B | Thinker-Talker 流式语音，单卡 A10G 可跑，**黑客松实时交互最现实** |
| `openbmb/MiniCPM-o-2_6` [HF](https://huggingface.co/openbmb/MiniCPM-o-2_6) | Apache-2.0 | 8.7B | 全双工流式 + 视频/音频输入 + 中英对话；社区已推出 `MiniCPM-o-4_5`（搜索确认，未逐页核实，号称首个开源全双工 omni） |
| `stepfun-ai/Step-Audio-2-mini` [HF](https://huggingface.co/stepfun-ai/Step-Audio-2-mini) | Apache-2.0 | 8.3B | 端到端语音对话 + 工具调用，中文评测优秀 |
| `moonshotai/Kimi-Audio-7B-Instruct` [HF](https://huggingface.co/moonshotai/Kimi-Audio-7B-Instruct) | MIT | ~9.8B | 流式 detokenizer 24kHz 输出，中英通吃，MIT 许可最干净 |
| `zai-org/glm-4-voice-9b` [HF](https://huggingface.co/zai-org/glm-4-voice-9b) | 页面未明示，需查 LICENSE | 9.5B | 端到端中文语音对话，情感/语速/方言可控，但架构老、需配套 tokenizer/decoder |
| `ICTNLP/LLaMA-Omni2-7B` [HF](https://huggingface.co/ICTNLP/LLaMA-Omni2-7B) | **仅学术、禁商用** | 9B | 中文要选 `LLaMA-Omni2-7B-Bilingual`（API 列表确认存在）；许可限制大，不建议 |

---

## 六、文本 LLM（中文解说文案生成）

| 模型 (model id) | 许可证 | 规模 | Bedrock | 一句话理由 |
|---|---|---|---|---|
| `Qwen/Qwen3-32B` [HF](https://huggingface.co/Qwen/Qwen3-32B) | Apache-2.0 | 32.8B | 已上架（全托管，2025-09-18） | 文案质量/部署成本平衡点 |
| `Qwen/Qwen3-8B` [HF](https://huggingface.co/Qwen/Qwen3-8B) | Apache-2.0 | 8.2B | 经 Marketplace/SageMaker JumpStart 可用 | **可微调**的解说文案生成主力 |
| `Qwen/Qwen3-235B-A22B-Instruct-2507` [HF](https://huggingface.co/Qwen/Qwen3-235B-A22B-Instruct-2507) | Apache-2.0 | 235B/激活 22B，256K→1M | 已上架（`Qwen3-235B-A22B-2507`） | 免部署直接调 API |
| `deepseek-ai/DeepSeek-V3.2` [HF](https://huggingface.co/deepseek-ai/DeepSeek-V3.2) | MIT | 685B | V3.1 已上架（model id `deepseek.v3.1`）；V3.2 未见公告 | 文风生动，体育评论味足 |
| `deepseek-ai/DeepSeek-R1` [HF](https://huggingface.co/deepseek-ai/DeepSeek-R1) | MIT | 671B/激活 37B，128K | 已上架（`deepseek.r1-v1:0`） | 战术推理解释（挡拆/轮转）用它思考 |
| `zai-org/GLM-4.6` [HF](https://huggingface.co/zai-org/GLM-4.6) | MIT | 357B MoE，200K | 未确认直接上架（可用 Custom Model Import 导入权重） | 中文写作水准一流 |

Bedrock 参考公告：[Qwen3 与 DeepSeek-V3.1 全托管上架](https://www.aboutamazon.com/news/aws/alibaba-qwen3-deepseek-v3-amazon-bedrock)（2025-09-18）、[DeepSeek-V3.1 博客](https://aws.amazon.com/blogs/aws/deepseek-v3-1-now-available-in-amazon-bedrock/)、[Qwen3 模型卡](https://docs.aws.amazon.com/bedrock/latest/userguide/model-cards-qwen.html)。2026 年新增：Kimi K3（2026-09）、Grok 4.6 等亦在 Bedrock。GLM 系未检索到直接上架公告。

---

## 七、体育相关数据集（HF/ModelScope 实际存在的）

| 数据集 | 许可证 | 内容与用途 |
|---|---|---|
| `GEM/sportsett_basketball` [HF](https://huggingface.co/datasets/GEM/sportsett_basketball) | MIT | **NBA box score 表格 → 英文新闻摘要**配对（含 2014 火箭 vs 76 人等样本），“数据可视化 + 自动解说”的同构任务，可直接改造为中文解说风格 few-shot/RAG 语料 |
| `CCCP-Admiral/K-SportsSum-BetterMapped-CN` [HF](https://huggingface.co/datasets/CCCP-Admiral/K-SportsSum-BetterMapped-CN) | Apache-2.0 | **137,801 行中文“解说句↔新闻句”相似度配对**（train 120k），中文体育解说文风 SFT 的现成燃料，基于 [K-SportsSum](https://github.com/krystalan/k-sportssum) |
| SportsSum / SGSum（GitHub） | 学术 | [SGSum](https://github.com/krystalan/SGSum) 7,854 条人工清洗的中文赛事解说→摘要；HF 无官方镜像 |
| `SoccerNet/SN-echoes` [HF](https://huggingface.co/datasets/SoccerNet/SN-echoes) 等 19 个 SoccerNet 数据集（API 确认） | 各异 | 足球解说音频、dense caption（SoccerNet-Caption）、动作 spotting、**场地关键点**（`nreHieW/SoccerNet_Field_Keypoints`）——方法论可迁移篮球 |
| `muyu111/basketball`（SHOT）[HF](https://huggingface.co/datasets/muyu111/basketball) | CC-BY-NC-4.0 | 篮球视频群体意图预测数据集（含姿态/视线标注） |
| `UniqueData/basketball_tracking` [HF](https://huggingface.co/datasets/UniqueData/basketball_tracking) | CC-BY-NC-ND-4.0 | 球跟踪 bbox 标注视频帧 |

> 结论：**不存在现成“NBA 转播画面+中文解说”对齐数据集**——你们的“Whisper 转写 + FFmpeg 抽帧自建对齐语料”路线是必要的，冷启动风格语料可用上面前两条。

---

## 八、ModelScope 魔搭镜像与部署

已核实存在的镜像（页面标题确认，正文为 JS 渲染故仅标题级验证）：
- `iic/CosyVoice2-0.5B` [MS](https://modelscope.cn/models/iic/CosyVoice2-0.5B)（`snapshot_download('iic/CosyVoice2-0.5B')`）
- `Qwen/Qwen3-VL-8B-Instruct` [MS](https://modelscope.cn/models/Qwen/Qwen3-VL-8B-Instruct)（Qwen 全系列均有镜像）
- Paraformer 系列（见第四节）；FunASR 工具包：[github.com/modelscope/FunASR](https://github.com/modelscope/FunASR)

部署要点：国内网络用 `export MODELSCOPE_CACHE=...` + `snapshot_download()`；AWS 上若拉 HF 慢可设 `HF_ENDPOINT=https://hf-mirror.com`。

---

## 九、微调工具与 12 小时可行性

| 工具 | 许可证 | 核实结果 |
|---|---|---|
| LLaMA-Factory [GitHub](https://github.com/hiyouga/LLaMA-Factory)（75.2k stars） | Apache-2.0 | Day-0 支持 Qwen3/Qwen3-VL/Qwen2.5-VL/MiniCPM-o-2.6；2-bit QLoRA 最低 4GB 显存微调 7B |
| Unsloth [GitHub](https://github.com/unslothai/unsloth)（76.9k stars） | 核心 Apache-2.0（Studio UI 为 AGPL） | 提速 2 倍、省 70% 显存；支持 VLM 与 TTS（如 Orpheus）微调 |
| PEFT [GitHub](https://github.com/huggingface/peft)（21.7k stars） | Apache-2.0 | LoRA/AdaLoRA 等，最底层可控 |

**12 小时黑客松建议**：全参数微调任何 VL/TTS 模型都不现实。现实路径是——用 LLaMA-Factory 对 `Qwen3-8B` 做 QLoRA SFT，语料取 `CCCP-Admiral/K-SportsSum-BetterMapped-CN` 抽 3k~8k 条 + 你们自建的“画面-解说”对，L4/A10G 单卡 1~2 小时出“解说员腔”LoRA；VL 模型与 TTS 一律用提示工程 + RAG + 零样本克隆，不微调。

---

## 十、三套组合方案

**方案 A：全 Bedrock 闭源 + 轻量开源 CV（最快出活，推荐黑客松）**
- 战术理解/文案：Bedrock Claude（视频帧喂图）或已上架的 `deepseek.v3.1` / `Qwen3-235B-A22B-2507` 写中文解说文案
- 语音：方案内闭源可选 Amazon Transcribe（ASR）+ Amazon Polly（中文 TTS，情感有限）；若要情感克隆再补一台 GPU 跑 CosyVoice2-0.5B
- CV：EC2 g5 一台跑 YOLO11-pose + `koppolusameer/rfdetr-basketball-*` + RTMO-s
- 优点：Bedrock 侧零运维、密钥进 Secrets Manager/IAM 全合规；缺点：TTS 情感与“解说员音色”弱

**方案 B：开源全家桶（SageMaker 单 GPU 分时复用，演示效果最好）**
- 一台 g6.2xlarge/g5.4xlarge 顺序跑：`SenseVoiceSmall`（ASR+欢呼事件）→ `Qwen2.5-VL-7B-Instruct` 或 `Qwen3-VL-8B-Instruct`（抽帧战术问答）→ `Qwen3-8B`+QLoRA 解说 LoRA（文案）→ `Fun-CosyVoice3-0.5B-2512`（中文解说配音）→ CV 用 YOLO11/RT-DETR+VitPose
- 追加亮点：观众实时问答用 `Qwen2.5-Omni-7B`（全双工）
- 优点：全 Apache-2.0 可演示克隆音色、可讲技术故事；缺点：编排复杂，需提前 docker 化

**方案 C：混合极简（1 台 GPU + 外部 API）**
- 本地 GPU 只跑 CV+ASR+TTS（RTMO-s + YOLO11 + CosyVoice2）；战术理解与文案调外部 API（DeepSeek/GLM 开放平台或 Bedrock），密钥统一放 AWS Secrets Manager
- 优点：12 小时内容错最高；缺点：多一个外部依赖

**许可红线提醒**：YOLO11（AGPL-3.0）、Sapiens/F5-TTS/OpenAudio/ChatTTS（NC 非商用）、IndexTTS-2（bilibili 专有许可）若评委问商用需如实说明；纯演示黑客松无碍。


---
*统计: 工具调用 98 次, reasoning 块 31 个*