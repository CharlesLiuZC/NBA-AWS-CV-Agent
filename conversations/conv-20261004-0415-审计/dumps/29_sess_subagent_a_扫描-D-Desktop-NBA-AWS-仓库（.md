# DUMP 29 · 扫描 D:\Desktop\NBA AWS 仓库（NBA×AWS 黑客松项目，赛题=分析火箭vs独行侠比赛视频：输...

- session: sess_subagent_agent_30296ac6-c3e9-498d-b97d-bf537911977e
- 类型: subagent_child  父会话: sess_499f1005-984c-47a1-bc94-c5be9020f2d7
- 时间: 2026-10-04 03:18 -> 2026-10-04 03:25  消息数: 30

===== [USER @ 2026-10-04 03:18] =====

扫描 D:\Desktop\NBA AWS 仓库（NBA×AWS 黑客松项目，赛题=分析火箭vs独行侠比赛视频：输入→关键回合识别→画面叠加→同步解说）。搜索广度：very thorough。

目标：给出一份"模块完成度清单"，评估以下每个模块的当前状态（完成/进行中/骨架/未开始），引用具体文件路径和关键证据（代码行数规模、README、最近的实质性内容）：

1. cv/ 目录：骨骼检测、球场标定(spatial/)、事件层(events/：fusion/pose_shot_detector/detect_events)、L2-L5 是什么状态？有没有能端到端跑的 demo/脚本？cv/spatial/alignment.py 和 cv/tests/test_alignment.py 是未提交的新文件，看看是什么。
2. knowledge_base/：RAG 建到什么程度（向量库/图/LightRAG/AWS KB）？processed/asr_zh/ 新目录里有什么？scripts/asr_zh.py 和 autodl_tunnel.py 是干嘛的？
3. agent/ 目录：fixtures/SOUL/learning 闭环是什么状态？
4. _annot/：训练管线(pose_finetune)、数据集、spatial 管线状态。
5. docs/：gameday 相关文档（比赛日资料包）内容概要；TECH_STACK.md 和 DATA_CONTRACT.md 的关键结论。
6. analysis/ 和 minutes/ 目录是什么。
7. videos/_corpus 或 _corpus/：语料资产规模。
8. 根目录的 深度赛场黑客松-赛事分析与技术实现路径报告.md、夺冠作战手册.md、技术路线全景与决策文档.md 等备赛文档（如果存在）各自的定位一句话。

不要读整个大文件，用目录列表+关键文件头部/README 定位。最终输出：按模块的完成度表格 + 每个模块 2-3 句现状描述 + 你发现的"与赛题四环节(input/analyze/visualize/narrate)的对应关系缺口"。

--- [ASSISTANT] ---


**tools:**
  - ⚙ Bash(command=ls -la "D:\Desktop\NBA AWS") [completed, out 3591 chars]
  - ⚙ Bash(command=cd "D:\Desktop\NBA AWS" && git status --short | head -50 && echo "---LOG---" && git log --oneline -15) [completed, out 2763 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ Bash(command=cd "D:\Desktop\NBA AWS" && find cv -type f | head -100) [completed, out 3233 chars]
  - ⚙ Bash(command=cd "D:\Desktop\NBA AWS" && find knowledge_base -type d | head -50 && echo "---" && find knowledge_base -maxdep) [completed, out 2735 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ Bash(command=cd "D:\Desktop\NBA AWS" && find agent -type f -not -path "*__pycache__*" | head -60) [completed, out 1506 chars]
  - ⚙ Bash(command=cd "D:\Desktop\NBA AWS" && find _annot -maxdepth 2 -type d && echo "---FILES---" && find _annot -maxdepth 1 -t) [completed, out 562 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ Bash(command=cd "D:\Desktop\NBA AWS" && find docs -type f -not -path "*__pycache__*" | head -80) [completed, out 1300 chars]
  - ⚙ Bash(command=cd "D:\Desktop\NBA AWS" && ls analysis minutes videos _corpus 2>/dev/null && echo "---corpus deep---" && find ) [completed, out 1302 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ Bash(command=cd "D:\Desktop\NBA AWS" && git status --short | grep -i -E "cv/|annot" && echo "---ALL UNTRACKED---" && git st) [completed, out 1372 chars]
  - ⚙ Bash(command=cd "D:\Desktop\NBA AWS" && wc -l cv/spatial/*.py cv/events/*.py cv/rtchain/*.py cv/rtchain/*/*.py cv/scripts/*) [completed, out 1419 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ Read(file_path=D:\Desktop\NBA AWS\cv\README.md) [completed, out 3418 chars]
  - ⚙ Bash(command=cd "D:\Desktop\NBA AWS" && git log --oneline -3 -- cv/spatial/alignment.py cv/tests/test_alignment.py && echo ) [completed, out 434 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ Read(file_path=D:\Desktop\NBA AWS\cv\spatial\alignment.py) [completed, out 6534 chars]
  - ⚙ Read(file_path=D:\Desktop\NBA AWS\cv\tests\test_alignment.py) [completed, out 8301 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ Bash(command=cd "D:\Desktop\NBA AWS" && head -60 cv/scripts/detect_events.py && echo "=====FUSION=====" && head -40 cv/even) [completed, out 3584 chars]
  - ⚙ Bash(command=cd "D:\Desktop\NBA AWS" && ls knowledge_base/processed/asr_zh | head -20 && echo "---count---" && ls knowledge) [completed, out 1837 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ Bash(command=cd "D:\Desktop\NBA AWS" && head -80 knowledge_base/README.md) [completed, out 3156 chars]
  - ⚙ Bash(command=cd "D:\Desktop\NBA AWS" && head -30 knowledge_base/scripts/asr_zh.py && echo "=====TUNNEL=====" && head -30 kn) [completed, out 3016 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ Bash(command=cd "D:\Desktop\NBA AWS" && head -70 agent/README.md && echo "=====CASES=====" && wc -l agent/eval/cases.jsonl ) [completed, out 3591 chars]
  - ⚙ Bash(command=cd "D:\Desktop\NBA AWS" && head -30 _annot/train_finetune.py && echo "=====RUNS=====" && find _annot/runs -typ) [completed, out 2899 chars]

===== [USER @ 2026-10-04 03:19] =====

The TodoWrite tool hasn't been used recently. If you're working on tasks that would benefit from tracking progress, consider using the TodoWrite tool to track progress. Also consider cleaning up the todo list if has become stale and no longer matches what you are working on. Only use it if it's relevant to the current work. This is just a gentle reminder - ignore if not applicable.

--- [ASSISTANT] ---


**tools:**
  - ⚙ TodoWrite({"todos": [{"content": "cv/ 目录结构与 L2-L5 状态 (done: 文件清点+alignment+README)", "status": "completed", "p) [completed, out 763 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ Bash(command=cd "D:\Desktop\NBA AWS" && cat agent/learning/main.py && echo "=====SOUL=====" && cat agent/personality/SOUL.m) [completed, out 2088 chars]
  - ⚙ Bash(command=cd "D:\Desktop\NBA AWS" && find _annot/dataset -name "*.jpg" -o -name "*.png" -o -name "*.txt" | sed 's|/[^/]*) [completed, out 922 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ Bash(command=cd "D:\Desktop\NBA AWS" && cat agent/learning/__init__.py | head -60 && echo "=====results?=====" && ls agent/) [completed, out 2245 chars]
  - ⚙ Bash(command=cd "D:\Desktop\NBA AWS" && ls docs/gameday* 2>/dev/null; find docs -type d && echo "=====gameday search=====" ) [completed, out 233 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ Bash(command=cd "D:\Desktop\NBA AWS" && git show --stat 8729356 | head -30 && echo "=====" && git show --stat 604d6b6 | hea) [completed, out 1992 chars]
  - ⚙ Bash(command=cd "D:\Desktop\NBA AWS" && find . -maxdepth 2 -type d -iname "*gameday*" -o -maxdepth 2 -type d -iname "*game_) [completed, out 241 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ Bash(command=cd "D:\Desktop\NBA AWS" && cat knowledge_base/processed/gameday_1010/README.md && echo "=====LS=====" && ls kn) [completed, out 2596 chars]
  - ⚙ Bash(command=cd "D:\Desktop\NBA AWS" && head -60 docs/TECH_STACK.md) [completed, out 2616 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ Bash(command=cd "D:\Desktop\NBA AWS" && head -50 docs/DATA_CONTRACT.md && echo "=====README docs=====" && head -40 docs/REA) [completed, out 3389 chars]
  - ⚙ Bash(command=cd "D:\Desktop\NBA AWS" && ls artifacts/ artifacts/runs 2>/dev/null | head -20 && find artifacts -name "events) [completed, out 1385 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ Bash(command=cd "D:\Desktop\NBA AWS" && python -c " import json d=json.load(open('artifacts/runs/20261002-164143-0362da728a) [completed, out 1043 chars]
  - ⚙ Bash(command=cd "D:\Desktop\NBA AWS" && cat knowledge_base/corpus_stats.json && echo "=====asr done=====" && python -c " im) [completed, out 2107 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ Bash(command=cd "D:\Desktop\NBA AWS" && du -sh videos/ _corpus/ 2>/dev/null && echo "---videos subdirs---" && du -sh videos) [completed, out 334 chars]
  - ⚙ Bash(command=cd "D:\Desktop\NBA AWS" && for f in "深度赛场黑客松-赛事分析与技术实现路径报告.md" "夺冠作战手册.md" "技术路线全景与决策文档.md" "风险-技术解法全景映射.md" ") [completed, out 1864 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ Bash(command=cd "D:\Desktop\NBA AWS" && grep -n "^#\{1,3\} " "Handoff+对话记录.md" | head -40) [completed, out 1055 chars]
  - ⚙ Bash(command=cd "D:\Desktop\NBA AWS" && head -40 docs/COMPETITION_BRIEF.md && echo "=====arch=====" && head -30 agent/ARCHI) [completed, out 2542 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ Read(file_path=C:\Users\Charles\.zcode\cli\exec\sess_subagent_agent_30296ac6-c3e9-498d-b97d-bf537911977e\call_e1e955c33184493) [completed, out 16 chars]
  - ⚙ Bash(command=cd "D:\Desktop\NBA AWS" && grep -rln "jersey\|号码OCR\|ReID\|identity" cv/ --include="*.py" | head -5; echo "---) [completed, out 481 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ Bash(command=cd "D:\Desktop\NBA AWS" && head -25 _annot/spatial/spatial_pipeline.py && echo "=====calib cli=====" && sed -n) [completed, out 1527 chars]

===== [USER @ 2026-10-04 03:24] =====

The TodoWrite tool hasn't been used recently. If you're working on tasks that would benefit from tracking progress, consider using the TodoWrite tool to track progress. Also consider cleaning up the todo list if has become stale and no longer matches what you are working on. Only use it if it's relevant to the current work. This is just a gentle reminder - ignore if not applicable.

Here are the existing contents of your todo list:

[1. [completed] cv/ 目录结构与 L2-L5 状态 (done: 文件清点+alignment+README)
2. [completed] knowledge_base/ RAG 现状 + asr_zh + scripts
3. [in_progress] agent/ fixtures/SOUL/learning 闭环细节
4. [in_progress] _annot/ 训练管线与数据集规模
5. [pending] docs/ gameday + TECH_STACK + DATA_CONTRACT
6. [pending] analysis/ minutes/ videos/_corpus 规模
7. [pending] 根目录备赛文档定位
8. [pending] 汇总输出完成度表格与四环节缺口]

--- [ASSISTANT] ---


**tools:**
  - ⚙ TodoWrite({"todos": [{"content": "cv/ 目录结构与 L2-L5 状态", "priority": "high", "status": "completed"}, {"content":) [completed, out 1415 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ Bash(command=cd "D:\Desktop\NBA AWS" && du -sh _corpus videos/commentary_2526_en videos/official_nba videos/official_nba_cn) [completed, out 825 chars]
  - ⚙ Bash(command=cd "D:\Desktop\NBA AWS" && ls agent/eval/results 2>/dev/null; ls _corpus/*/frames 2>/dev/null | head -3; find ) [completed, out 70 chars]

===== [USER @ 2026-10-04 03:24] =====

<task-notification>
<task-id>exec_a217f851-0dd5-4c0b-a236-4d87571521b2</task-id>
<tool-use-id>call_e1e955c33184493a8b18f395</tool-use-id>
<output-file>C:\Users\Charles\.zcode\cli\exec\sess_subagent_agent_30296ac6-c3e9-498d-b97d-bf537911977e\call_e1e955c33184493a8b18f395-stdout.log</output-file>
<status>completed</status>
<summary>Background command "Measure videos and corpus scale" completed (exit code 0)</summary>
</task-notification>

--- [ASSISTANT] ---


**tools:**
  - ⚙ Bash(command=cd "D:\Desktop\NBA AWS" && ls agent/eval/ agent/learning/ && echo "=====annotation=====" && ls knowledge_base/) [completed, out 2048 chars]

--- [ASSISTANT] ---

# NBA AWS 仓库模块完成度清单（扫描日期 2026-10-04）

先给结论性框架：该仓库的成熟度重心在「分析（analyze）」环节，CV 感知链和知识库最厚；「画面叠加（visualize）」几乎没有代码；「解说生成（narrate）」有可跑的 Agent 内核但未接 AWS、未合成音视频；四环节尚无单一端到端编排器。

## 模块完成度总表

| # | 模块 | 状态 | 规模证据 | 关键文件 |
|---|------|------|----------|---------|
| 1 | cv/ L1 实时感知链 (rtchain) | **完成（实测过）** | ~900 行 + 单测；640@10Hz 零丢帧、state age p50=32ms | `D:\Desktop\NBA AWS\cv\rtchain\pipeline.py`、`cv\scripts\run_pipeline.py`(194行) |
| 2 | cv/ L2 空间标定 (spatial) | **完成（D3 验证 0.87/0.90）** | calibrator 301 行 + alignment 155 行 + keypoint_map/court_model | `cv\spatial\calibrator.py`、`cv\spatial\alignment.py` |
| 3 | cv/ L3 身份层（分队/号码/ReID） | **未开始（仅文档）** | cv/ 下无任何 jersey/OCR/ReID 代码 | 仅 `docs\TECH_STACK.md` §3 有设计 |
| 4 | cv/ L4 事件层 (events) | **完成（150s 实战验证）** | 5 个源模块共 ~610 行 + detect_events.py CLI 220 行 | `cv\events\fusion.py`(113行,三选二投票)、`cv\scripts\detect_events.py` |
| 5 | cv/ L5 官方指标 (metrics) | **完成（骨架级）** | official_adapter 174 行 + 测试 | `cv\metrics\official_adapter.py`（api.nba.cn xFG 对齐） |
| 6 | knowledge_base/ 双层 RAG + KG | **完成（重资产在库）** | vectors.npy 351MB、chunks.jsonl 86MB、corpus.jsonl 59MB、KG 2057节点/18083边、LightRAG 全套存储 | `knowledge_base\README.md`、`kg\KG_STATS.md` |
| 7 | knowledge_base/aws_kb（AWS 官方文档 KB） | **完成** | 14,660 块 bge-m3 索引（AgentCore/NovaSonic/Strands） | `knowledge_base\aws_kb\`、`scripts\query_aws_kb.py` |
| 8 | knowledge_base/processed/asr_zh（中文 ASR） | **进行中→基本完工** | 28 篇 md / 524KB，done 日志 28 项，提交称"4665 段完工" | `knowledge_base\processed\asr_zh\`、`scripts\asr_zh.py` |
| 9 | agent/ 解说 Agent 内核 | **完成（DeepSeek 路径端到端可跑）** | 内核 53 行；四工具+四风格包+SOUL+CLI/HTTP runtime | `agent\commentator\agent.py`、`agent\ARCHITECTURE.md` |
| 10 | agent/ eval + fixtures + learning 闭环 | **完成（机器在，产物薄）** | cases.jsonl 5 条（含诚实边界用例）；learning 仅 `__init__.py` 内 mine/apply；eval/results 与 state.json 未入库 | `agent\eval\cases.jsonl`、`agent\learning\__init__.py`、`agent\eval\fixtures\plays_0362da728ad6_real.json`(30.8KB 真实 run) |
| 11 | agent/ 全双工语音 (voice/) | **骨架/调研完成** | bridge/caption/tts_fallback 三文件 + 调研文档；Nova Sonic 未实测 | `agent\commentator\voice\bridge.py`、`docs\VOICE_FULLDUPLEX_RESEARCH.md` |
| 12 | _annot/ 训练管线 | **完成（有成品权重）** | pose 数据集 1356 train/270 val；pose best.pt Box mAP50 0.847 / Pose 0.837（100 epoch） | `_annot\train_finetune.py`、`_annot\runs\pose_finetune\` |
| 13 | _annot/ spatial 管线 | **完成（v1 手动四点）** | court_kpt.pt 7.9MB、spatial_pipeline.py、minimap 渲染 | `_annot\spatial\spatial_pipeline.py` |
| 14 | tools/ 云标注平台（CVAT + 快速标注器） | **进行中（活跃开发，全部未提交）** | fast_annotator/boundary_annotator/cvat_* /golden_* 约 30+ 脚本 + CVAT DB 备份；b2 批次 10-04 凌晨刚上线 | `tools\fast_annotator.py`、`tools\cvat_setup_task.py`、`Handoff+对话记录.md` §9-13 |
| 15 | docs/ 规划文档体系 | **完成（定稿生效）** | 5 核心文档 + 标注/AutoDL/云部署/语音调研 + CVAT 图文教学 | `docs\README.md`、`docs\TECH_STACK.md`、`docs\DATA_CONTRACT.md` |
| 16 | L8 渲染/叠加层（Remotion/OpenCV overlay） | **未开始（仅文档选型）** | 全仓 grep "remotion" 只命中 md 文档，无渲染代码 | 仅 `docs\TECH_STACK.md` L8 段 |
| 17 | videos/_corpus 语料资产 | **完成（持续增量的资产库）** | videos/ 共 49GB（英文解说 31GB、官方中英 4.9GB、根目录约 10 部整场）；_corpus/ 1.3GB（5 场→10,818 帧+5 音轨） | `videos\commentary_2526_en\`、`_corpus\` |

## 各模块现状详述

### 1. cv/（约 3,627 行 Python + 9 个测试文件）
- **L1 rtchain**：生产者/消费者双线程管线，YOLO11-pose+ByteTrack（显式 bytetrack.yaml），有界队列/切镜 reset/freshness 三不变量齐全；在 1080P 独行侠vs火箭实测 CPU 640@10Hz 零丢帧，产物落 `D:\Desktop\NBA AWS\artifacts\runs\`（7 个 run + 6 个 bench 报告）。
- **L2 spatial**：48 关键点自动标定（court_kpt.pt）+ 多尺度回退 + ECC carry；**注意：`cv\spatial\alignment.py` 与 `cv\tests\test_alignment.py` 已经提交**（commit 6eacb11「L2↔L4 集成」），不是未提交状态——alignment.py 是 CalibrationTimeline，把逐帧单应按时间索引、按切镜分段，把球员脚部像素投影为半场英尺坐标并回填 zone，配 204 行 9 个用例的合成单应测试。
- **L4 events**：pose_shot_detector（腕-肘-肩时序）+ scoreboard（ESPN 比分条差分=硬证据）+ audio_keyword 三源，fusion.py 三选二投票（权重 pose .45/scoreboard .55/audio .30，conf<0.6 只叠加不解说），court_filter 压看台误报；单命令 `detect_events.py --run-dir ...` 即可 tracks→events.json，150s 段验证"候选 22→11，3 个 conf=1.0 双源 make 全保留"。但最新 run（`artifacts\runs\20261002-164143-0362da728ad6\events.json`）25 个事件多数 narrate=false、zone 为空，actors 是 track id——即事件"能出"，语义质量仍粗。
- **L5 metrics**：official_adapter 对齐 api.nba.cn 的 xFG 序列，属可用骨架。
- **端到端 demo**：存在且被验证，但是「两步 CLI + 150 秒切片」，不是整场一键；无 L3 身份层代码、无球检测（TECH_STACK 明确 P2 冻结）。

### 2. knowledge_base/
- 双层索引全部落盘：全量向量层（bge-m3，vectors.npy 351MB）+ LightRAG 图层（`lightrag_data\` 内 KV/vdb/graphml 全套，精选 500 篇）+ 结构化 KG（2057 节点/18083 边，含 game_commentary_map 交锋映射）。corpus 覆盖约 30 个域，大头：espn_pbp 900 篇/2576 万字符、yt_commentary 47 场英文整场转写/582 万字符、sina_news 2200 篇、wikipedia_zh 1063 篇。
- **`processed\asr_zh\`（新目录，未提交）**：28 篇中文解说 ASR 逐字稿（CCTV 独行侠vs火箭全场 + official_nba_cn 官方中文集锦/球员向视频），由 `scripts\asr_zh.py`（faster-whisper medium/CUDA/VAD/断点续跑）产出，最新提交称 4665 段完工。
- **`scripts\autodl_tunnel.py`**：SSH 反向隧道，把 AutoDL 训练机的 127.0.0.1:17897 转发回本地 Clash 7897 代理（paramiko + 断线重连），服务于 AutoDL 远程训练环境的科学上网。注意：文件内硬编码了服务器明文密码。
- 比赛日资料包实际在 `knowledge_base\processed\gameday_1010\`：README 总索引 + 4 场 25-26 交锋完整战报（含全员数据表，其中 20260104 = KD 34 分 demo 场）+ HOU(18人)/DAL(20人) 球员卡 + YouTube 4 场交锋索引。

### 3. agent/
- 内核刻意极简（`commentator\agent.py` 53 行：build_agent + commentate() 总线→narration JSON），复杂度全部进数据：SOUL.md 硬纪律（禁编造数字/track id 只能泛称/输出≤60字 JSON 数组）+ 4 个风格包 + 4 个只读工具（query_events/replay_moment/official_metric/similar_plays）+ deepseek⇄bedrock 双模型适配 + AgentCore 契约的 http_server（:8080 /ping /invocations）。
- fixtures 已"换真血"：`eval\fixtures\plays_0362da728ad6_real.json` 是真实 CV run 经 `make_fixture_from_run.py` 忠实转换（game_state/metrics 留空并注明禁编造）；cases.jsonl 5 条含诚实边界用例（c4 编造队名 4.0 分→SOUL 补丁→回归 10.0，learning 闭环首跑记录在提交 65e9b78，但 eval/results 与 learning/state.json 未入库，闭环产物薄）。
- 语音 bridge（Nova Sonic 全双工 + Polly 兜底）只有桥接与字幕兜底代码，未在真实 AWS 上验证；Bedrock 切换是一处环境变量，同样未实测。

### 4. _annot/
- 训练闭环完整：`train_finetune.py`（det/pose 双模式，100 epoch，hsv_h=0 保护球衣颜色判别特征）；pose 数据集 1356 train/270 val，`runs\pose_finetune\weights\best.pt` Box mAP50 0.847 / Pose 0.837（results.csv 100 行全程在），det_finetune 另有一套权重。
- spatial 管线 v1：`spatial\spatial_pipeline.py` 用手动 v4 禁区四点单应做 px→英尺→zone→俯视图 minima p→semantic JSON（早于 cv/spatial 的自动 48 点版，是其前身）。
- 当前活跃的标注基建已转移到 `tools\`（未提交）：CVAT 云端部署 + fast_annotator/boundary_annotator 快速标注器 + golden 数据收割/重训队列（golden_harvest/golden_queue/golden_retrain），Handoff 记录 b2 标注批次 10-04 凌晨刚上线——这是全仓最新的进行中工作。

### 5. docs/
- 五份定稿构成治理体系：**DATA_CONTRACT.md** = Annotation JSON 总线 SSOT（meta/segments/tracks/ball/events/metrics/game_state/narration/provenance 九段 + I-1~I-5 五不变量：球 unknown 禁落地、禁猜值置 null、stale 禁展示、切镜重置 track、彩排/验收徽章不可混淆；派生规则"渲染=纯函数、解说只引用 JSON 数字"）；**TECH_STACK.md** = 九层 L1-L9 定稿（YOLO11 微调实测 mAP、ByteTrack 显式锁定、四源投票、官方指标优先、Sonnet4.6+Qwen3-235B、CosyVoice3/Polly、Remotion/OpenCV 双渲染、CDK+AgentCore @ ap-southeast-1，全部带版本锁定/许可证/降级路径/Owner）。
- 另有 `docs\COMPETITION_BRIEF.md`（抓取的官方页：10.10 珠海初赛/10.11 澳门决赛/120 队上限）、CVAT 图文教学指引（`docs\cvat_guide_shots\` 14 组截图）、AUTODL 训练环境、云部署/Hermes 计划、全双工语音调研。gameday 资料本体在 knowledge_base（见上）。

### 6. analysis/ 与 minutes/
- `analysis\2026-10-01-championship-research\`：10-01 备赛研究工作区（dataset-catalog/meetings/planning/reports/research-evidence/source-documents/visualization），根目录那批战略 md 的孵化地，属一次性研究归档。
- `minutes\`：两份 2026-09-28 会议智能纪要（项目启动会 + AI 赛事分析研讨会）的解包（zip1/zip2，含图片附件），为最早的需求来源。

### 7. videos/ 与 _corpus/
- `videos\` 共 **49GB**：commentary_2526_en 31GB（英文解说整场 MP4 归档，26 场/19GB 起步后继续扩）、official_nba 1.8GB + official_nba_cn 3.1GB（42 个文件）、根目录约 10 部手选整场（含 CCTV 全场"独行侠vs火箭中文解说 1080P"= demo 目标场）。
- `_corpus\` **1.3GB**：5 场中文解说（火勇/湖火/雷火等）拆成 audio+frames（10,818 张 jpg + 5 条音轨），是标注/训练素材源。

### 8. 根目录备赛文档定位（各一句话）
- `深度赛场黑客松-赛事分析与技术实现路径报告.md`：赛制事实底座（官方培训纪要+全网检索的赛事全景与基础选型，其余文档的上游）。
- `夺冠作战手册.md`：从评委与历史冠军作品逆向反推的"每一分怎么拿"作战计划（评分工程+比赛日执行）。
- `技术路线全景与决策文档.md`：全技术空间穷举式路线对比，每环节给主选/备选/降级链三层决策。
- `风险-技术解法全景映射.md`：S1-S31 条风险逐条映射到有出处的技术实现路径（含对前三份文档的 4 处勘误）。
- `赛事技术需求总目录.md`：全链接版资源弹药库（仓库/模型/数据链接清单）。
- `NBA-AWS-CV-Agent-v3.0手册-独立复核与执行增补.md`：**唯一执行基准**（P0/P1/P2 范围切割、实时不变量、质量门，docs/README 明确其最高优先级）。
- `人体骨骼与球路预判-全渠道技术检索.md`：CV 骨骼×球路预判专题深度检索（TrackNet/WASB/MotionBERT 等）。
- `NBA-AWS-CV-Agent-技术实现深度分析-主报告.md` + `...资料总索引.md`：对早期路线稿的技术复核主报告及其索引。

## 与赛题四环节（input → analyze → visualize → narrate）的对应缺口

| 环节 | 现状 | 缺口 |
|------|------|------|
| input（视频输入） | 本地文件输入完备（rtchain video_file 源、49GB 语料、官方 demo 场在手） | 无直播流/推流接入；整场→切片的自动调度脚本未见（目前靠 `--start/--max-seconds` 手切 150s） |
| analyze（关键回合识别） | **最强项**：L1→L2→L4→L5 单命令两步可跑且实测 | **L3 身份层完全缺代码**（events 的 actors 仍是 track id，无法出球员名/队别→解说只能说"持球人"）；球检测冻结在 P2；只有 150s 段级验证、无整场跑通证据 |
| visualize（画面叠加） | **最大空白**：L8 只存在于 TECH_STACK 文档 | 仓库内没有任何 overlay 渲染器（无 Remotion 工程、无 OpenCV 叠加合成器；`_annot\batch\overlays` 与 minimap 只是标注调试渲染；`tools\NBA-Data-Visualization-*` 是抓来的外部数据图表仓库，非视频叠加）。DATA_CONTRACT 的"渲染=纯函数 overlay(frame,json)->pixels"无人实现 |
| narrate（同步解说） | agent/commentator 可在 fixtures 上端到端出 narration JSON（DeepSeek） | 未接真 Bedrock/AgentCore；TTS 音频合成、ducking 混音、narration 与视频时间轴的对齐合成（成片）均未实现；解说消费的还是转换后的 fixture 而非 detect_events 的直接输出 |
| 横切 | DATA_CONTRACT 契约 + gameday 语料 + KB 齐备 | **缺一个总编排器**：没有"一个脚本/服务把 video→events.json→叠加→解说→成片"串起来的入口；cv 与 agent 之间靠人工转换 fixture 衔接 |

附加发现：`knowledge_base\scripts\autodl_tunnel.py` 内含 AutoDL 服务器明文密码（connect.westc.seetacloud.com root），建议入库前处理；`tools\` 下大量标注基建与 `docs\ANNOTATION_PLAYBOOK.md` 修改、`knowledge_base\processed\asr_zh\` 均处于未提交状态，是当前最活跃的工作面。


---
*统计: 工具调用 44 次, reasoning 块 21 个*