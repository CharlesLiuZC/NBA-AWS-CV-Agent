# HANDOFF — 交接给 Zcode 继续开发

> **交接对象**：Zcode（接续开发 agent）
> **交接时间**：2026-10-02（比赛日 10/10 前 8 天）
> **交接人**：前一阶段 AI 协作会话
> **工作区**：`d:\Desktop\NBA AWS`
> **远程仓库**：`https://github.com/CharlesLiuZC/NBA-AWS-CV-Agent`（**私有，已验证匿名 404**）
> **当前 HEAD**：`22dec59`（远程 main 同步一致）
> **赛事硬截止**：**2026-10-10 20:00**（只取 20:00 前最后一次 commit）

---

## 0. 30 秒速览（先读这一段）

**在做的事**：NBA×AWS「深度赛场」黑客松——把 48 秒 NBA 转播变成带官方口径指标叠加、战术标注、中文配音解说的成片 + 交互网页 + 可问答 Agent。

**已建成的四层管线**（全部本地跑通验证）：

| 层 | 模块 | 状态 |
|---|---|---|
| L1 感知 | `cv/rtchain/`（YOLO11-pose + ByteTrack + 有界队列 + freshness） | ✅ 首份基准达标（state age p50=32ms，零丢帧） |
| L2 空间 | `cv/spatial/`（48 关键点自动标定 M0-M7） | 🔶 0.87/0.90（8/14 段 valid），差 3pp 需目标域微调 |
| L4 事件 | `cv/events/`（三源投票器） | ✅ 150s 实战验证 3 个 conf=1.00 双源 make |
| L5 指标 | `cv/metrics/`（api.nba.cn 官方适配 + 序列对齐） | ✅ 真网冒烟通过 |

**未建成**：L3 身份层、L6 语义/Bedrock、L7 TTS、L8 渲染、L9 部署（CDK/AgentCore）、L2↔L4 集成。

**唯一红色阻塞**：**AWS 账号未到位** → Gate 0-1/2/3（Bedrock 权限/CDK bootstrap/网络 RTT）+ D1（AgentCore 部署）全部停滞。**请立刻向赛方确认发放时间；10/5 仍无则升级高危。**

**33 个单测全过**（`pytest cv/tests -q`，注意需 `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`）。

---

## 1. 交接范围与已完成工作流

本会话完成了从「阅读 5 份研究文档」到「四层管线可运行 + Gate 0 大部完成」的推进，共 7 次提交（含 1 次用户研究包）：

| 提交 | 内容 | 关键产物 |
|---|---|---|
| `ad49ab4` | T0 基线：文档体系 + L1 实时链 + 契约 + 基准 | docs/ 6 份、cv/rtchain/、schemas/ |
| `84f1fe4` | Gate 0-5/0-7 状态更新 | — |
| `faa9b74` | L2 空间层首轮（M0-M7 + 映射表 v1-beta） | cv/spatial/、calibrate_video.py |
| `e7b49c8` | L2 D3 收口（多尺度+carry+主段口径） | calibrator 重试链 |
| `30c6074` | L5 官方适配器 + G0-6/G0-9 归档 | cv/metrics/、DATA_ASSETS_AUDIT.md |
| `22dec59` | L4 事件层三源 + G0-9 v2 重划 | cv/events/、detect_events.py |

---

## 2. 用户明确裁定的口径（必须遵守，不得推翻）

这四条是本会话中用户**明确回答**的决策，后续任何开发不得违反：

### 2.1 Region 一律 `ap-southeast-1`（新加坡）

- **依据**：用户裁定以《NBA-AWS-CV-Agent-v3.0手册-独立复核与执行增补.md》为基准（该文档建议锁新加坡，RTT 更低）。
- **⚠️ 已知冲突**：《深度赛场黑客松报告》§2.1 第 5 条赛规原文为「只用 us-east-1」。**用户已知悉此冲突并仍选择新加坡。**
- **回退触发条件（满足任一立即回退 us-east-1）**：① 主办方 Portal/账号在新加坡无权限；② `cdk bootstrap` / `agentcore deploy --dry-run` 被拒；③ 模拟环境实测延迟/可用性不可接受。
- **回退动作清单**（详见 `docs/README.md` §2.2）：全局替换 Region → 重跑 bootstrap → 重验 Bedrock 模型 id（us-east-1 须用 `us.anthropic.claude-sonnet-4-6` 推理档案形态）→ 更新四份文档并打 git tag。

### 2.2 主线口径：v3.0 实时链为硬约束，评分策略为产品层

- **唯一执行基准** = `NBA-AWS-CV-Agent-v3.0手册-独立复核与执行增补.md`。
- PRD 的功能/非功能需求以 v3.0 的**实时链不变量**为准（详见 `docs/PRD.md` §5 的 NFR-1~7）。
- 夺冠手册的评分工程（机器 35/人工 55/问答 4/投篮 6、48 秒成片、五交互）单列为 PRD §7。

### 2.3 交付形态：拆成多份互链文档

`docs/README.md`（索引+口径）、`DATA_CONTRACT.md`（事实源）、`TECH_STACK.md`（选型）、`PRD.md`（需求）、`GATES_ACCEPTANCE.md`（门禁+Runbook）。**优先级：DATA_CONTRACT > TECH_STACK > PRD > GATES_ACCEPTANCE**。

### 2.4 读者侧重：团队执行为主

含模块 Owner、每日门禁 D1-D8、分工、赛日 Runbook、可勾选验收表。

---

## 3. 文档体系（`docs/` — 全部已推送，必读）

| 文件 | 角色 | 何时读 |
|---|---|---|
| `docs/README.md` | **总纲**：口径声明、Region 风险、证据四级标注约定、v3.0 原文 7 项待取证清单、**术语表（禁止混用变体）** | 开工第一份 |
| `docs/DATA_CONTRACT.md` | **SSOT**：Annotation JSON 总线 schema v0.1、**五条契约不变量**、字段级枚举、置空规则总表、事件/指标字典 | 写任何代码前 |
| `docs/TECH_STACK.md` | 九层选型（版本锁定/许可证/降级/Owner/证据状态）+ **勘误表（7 条已证伪结论）** + P0/P1/P2 切割 | 选型前 |
| `docs/PRD.md` | O1-O4 需求、**七条实时链硬约束 NFR-1~7**、L1-L3 降级链、评分工程章节、里程碑 | 明确需求时 |
| `docs/GATES_ACCEPTANCE.md` | Gate 0 十项、**D1-D8 门禁**、10/2-10/9 冲刺表、**赛日 Runbook（分钟级）**、验收表 | 每日开工/收工 |
| `docs/REFERENCE_ASSETS.md` | 用户 8 个附件（4 zip + 4 PDF）的阶段映射 | 启用附件前 |
| `artifacts/audits/gate0/DATA_ASSETS_AUDIT.md` | 数据资产盘点、域偏移实证、**权威划分 v2** | 用数据集前 |

### 3.1 五条契约不变量（违反=事故，务必牢记）

| # | 不变量 |
|---|---|
| I-1 | `ball.z_state="unknown"` 的球**禁止**映射地面坐标、禁止画轨迹 |
| I-2 | 任何无法判定的量一律 `null` 且 `*_src` 为空，**禁止猜值** |
| I-3 | `stale=true` 或超龄状态**禁止**进入展示与解说 |
| I-4 | 转场即 track reset；`track_id` 只在 segment 命名空间内有效 |
| I-5 | `run.badge`（REHEARSAL/FINAL_ACCEPTANCE）UI 上必须**视觉不可混淆** |

### 3.2 v3.0 原文缺失（重要：不得假装已核实）

**v3.0 原始手册不在本工作区**（在外部路径 `C:\Users\Charles\.codex\...\nba-aws-cv-agent-v3\`）。复核增补引用其 §8.1/§13/§15/Gate 0/P0-P1-P2 切割等，本会话已重建并在 `docs/README.md` §3 列出 **7 项待取证清单**（凡引用处标 `【待取证-v3.0原文】`）。**取得原文后须逐条 diff 核对。**

---

## 4. 代码架构（`cv/` — 29 个 py 文件）

### 4.1 目录总览

```
cv/
├── rtchain/                    L1 实时链（NFR-1/2/3/5 落点）
│   ├── contracts.py            FrameRecord/PlayerState/RunMeta（tracks.jsonl 单行契约）
│   ├── core/
│   │   ├── bounded_queue.py    NFR-2 有界队列（drop_oldest / block 双策略）
│   │   ├── state_store.py      NFR-5 freshness（state_age_ms/stale，500ms 参数化）
│   │   └── segments.py         NFR-3 切镜检测（scenedetect 主选 + HSV 直方图回退）
│   ├── perception/tracker.py   YOLO11-pose + ByteTrack（显式 bytetrack.yaml + reset 语义）
│   ├── sources/video_file.py   帧源（asap/realtime 节奏 + start_seconds seek）
│   ├── pipeline.py             双线程编排（生产者/消费者解耦 + warmup）
│   ├── writers/jsonl_writer.py tracks.jsonl + meta.json（run 徽章/device 落档）
│   └── benchmark/metrics.py    state age p50/p95 + 队列行为（Gate 0-7 观测重心）
├── spatial/                    L2 空间层
│   ├── court_model.py          NBA 半场英尺几何（禁区/FT/三分弧/wing 解析解）
│   ├── keypoint_map.py         48 点索引→世界坐标映射表 v1-beta（8 high + 6 mid）
│   └── calibrator.py           M2 检测→M3 映射→M4 RANSAC→M6 残差→M7 门控 + carry
├── events/                     L4 事件层（三源投票器）
│   ├── pose_shot_detector.py   kpts17 几何出手检测（+min_person_h 观众过滤）
│   ├── scoreboard_source.py    ESPN 底条 band-diff（基准稳定更新状态机）
│   ├── audio_keyword_source.py faster-whisper 词检（ffmpeg 管道解码）
│   └── fusion.py               三选二投票 → DATA_CONTRACT §6 events[]
├── metrics/official_adapter.py L5 api.nba.cn 适配 + align_shots 序列对齐
├── scripts/                    CLI：run_pipeline / benchmark / calibrate_video / detect_events
└── tests/                      7 个测试文件，33 个用例
```

### 4.2 运行入口（PowerShell，工作区根目录）

```powershell
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD='1'          # 环境 pytest 插件依赖损坏，必须禁用

# L1 感知（基准 / 模拟直播 / holdout 逐帧）
python cv/scripts/run_pipeline.py --profile bench --max-seconds 20
python cv/scripts/run_pipeline.py --profile live  --max-seconds 60
python cv/scripts/run_pipeline.py --profile holdout --start 9600 --max-seconds 10

# Gate 0-7 双档基准
python cv/scripts/benchmark.py --max-seconds 20

# L2 标定验证（D3 门禁证据）
python cv/scripts/calibrate_video.py --start 3400 --max-seconds 100 --stride 3

# L4 事件检测（三源融合）
python cv/scripts/detect_events.py --run-dir artifacts/runs/<run_id> \
    --audio artifacts/runs/seg.wav --audio-offset <WAV起点秒>

# 契约校验
python schemas/validate.py artifacts/runs/<run_id>/tracks.jsonl --schema frame_record

# 全部单测
python -m pytest cv/tests -q
```

> **PowerShell + 中文路径注意**：命令行内联 Python 字符串含中文/嵌套引号易失败——**写临时脚本文件**执行。

### 4.3 三个 profile 语义（关键）

| profile | pacing | 丢帧策略 | stride | 用途 |
|---|---|---|---|---|
| `bench` | asap | drop_oldest | 3 | 离线基准 |
| `live` | realtime | drop_oldest | 3 | 模拟直播（soak） |
| `holdout` | asap | **block 背压零丢帧** | **1 逐帧** | **NFR-7：首次运行逐帧在线计算** |

**NFR-2 澄清**：丢旧帧是**直播路径**不变量；holdout 文件回放走 block 背压（宁可慢不可丢）。两者都满足「真实在线计算、禁缓存冒充」，`meta.json` 的 `drop_policy` 落档。

---

## 5. 本会话的关键技术发现（**必读——避免重踩**）

### 5.1 环境事实（2026-10-02 实测）

| 项 | 值 | 影响 |
|---|---|---|
| Python | 3.12.9 | — |
| torch | **2.11.0+cu128**（CUDA 可用，RTX 4070 Laptop 8GB） | 用户本会话中从 CPU 版重装 |
| ultralytics | 8.4.165（≥8.4.63，默认 tracker 已是 TrackTrack） | **代码显式传 `bytetrack.yaml`** |
| opencv | 4.11.0 | ⚠️ `findTransformECC` 返回 `(correlation, warpMatrix)` |
| ffmpeg | 在 PATH | 用于音频解码/切片 |

### 5.2 ⚠️ GPU 实测比 CPU 慢（反直觉，务必知悉）

**yolo11n-pose 微调权重 640 逐帧推理**：
- `cuda:0` **p50=65.1ms**（结果确在 GPU 上，WDDM kernel-launch/传输开销主导）
- `cpu` **p50=18.5ms**（Ryzen 9 7940HX）

→ **实时链默认 `device=cpu`**（`tracker.py` 内写死默认 "cpu"，`--device cuda:0` 可覆盖）。
→ GPU 留给 960+ 档、P2 大模型、批量离线任务。
→ `meta.json` 已记录 `device` 字段。

### 5.3 ECC 帧间传播**不可用**（已停用）

实测：相邻帧相关性 cc≈0.19（未对齐）、1s 间隔直接不收敛——观众闪烁+大位移破坏灰度 ECC 假设。
→ 改 **keypoints 逐帧模式**（GSR 冠军方案同款）；ECC 代码保留在 `calibrator.propagate_ecc`，`use_ecc=True` 仅供实验。

### 5.4 ⚠️ OpenCV 隐蔽陷阱：RANSAC 阈值单位

`cv2.findHomography` 的 RANSAC 阈值作用于 **dst 空间（此处=世界英尺）**，**不是像素**！
- 误设 `5.0` = 5 英尺宽松阈值 → 错配点全成内点 → 误差虚高 21-41px
- 修正 `RANSAC_THRESH_FT = 1.0` 后立即见效（首个 valid 段 reproj p50=7.9px）

### 5.5 时序 carry（前向填充）

标定检出失败帧复用最近有效 H（≤10 帧 ≈1.0s 相机近似静止窗），`method="carry"` + `ecc_age` 标记帧龄。
**切镜必须调 `reset_carry()`**（防跨段污染——契约 I-4 的标定层对应物）。已接入 `calibrate_video.py`。

### 5.6 band-diff 状态机教训

ESPN 比分变化带**翻牌动画**：若每帧刷新基准，渐进变化每帧增量小于阈值就永不触发（实测漏报 2/3 得分）。
→ 修复：**基准只在稳定时更新**（`|Δ| < 阈值` 才刷新 `_prev`；动画期间基准冻结，累计差持续超阈值 → 完成即触发）。

### 5.7 av / faster-whisper 版本地狱

`av 19` 移除了 `metadata_errors` 参数，与 `faster-whisper 1.2.1` 不兼容（faster-whisper 已是最新）。
→ **绕开方案**：`AudioKeywordSource._load_audio` 用 **ffmpeg 管道解码 → numpy 直喂** `model.transcribe(audio_array, ...)`，彻底不依赖 av。

### 5.8 ASR 变体与音频偏移

- 腾讯中文解说实测：ASR 把「**打进**」识别为「**打劲**」→ 变体已入 `KEYWORDS` 表。
- 中文解说无 "for three"；已补「两分/上篮/抛投/干拔/后仰」。
- **音频时间戳是相对偏移**：wav 从视频 t=X 截取 → 事件对齐必须 `--audio-offset X`。

### 5.9 姿态源误报与过滤

不设限会把观众/啦啦队举臂全判成出手（150s 段 25 个误报）。
→ `min_person_h=130px`（features_all 先验：场上球员 ph≈130-190 @1080p）+ up_hold 0.15s → 压到 22 个。
→ **剩余误报（看台近景举手）需 court 坐标过滤**（foot 在场内）——即 L2↔L4 集成点。

### 5.10 scenedetect 0.7 API 不兼容

`ContentDetector.process_frame` 逐帧 API 签名不兼容 → `SceneCutDetector` 的防御性回退已覆盖（默认走 hist）。
**改进项**：改用 `scenedetect.detect()` 视频级 API 更准。

### 5.11 域偏移实证（选素材铁律）

同一微调权重：480p 腾讯域 players/frame≈**0.1** vs 1080P CCTV 域 **2.9**。
→ 评测/基准/训练**必须以 1080P 目标域为主**，480p 只作压力测试。

### 5.12 视频内容结构（非纯比赛！）

11750s 的「全场回放」**混有赛前节目与新闻插播**：t=2060 是基德发布会、t=8000 是保罗·乔治新闻。
→ **任何"随便截一段"的假设都会失效**，必须查 `DATA_ASSETS_AUDIT.md` §3 时间线。

`.gitignore` 已排除：数据/权重/视频/`_tmp*`/`ledger.md`/`progress.md`/`scripts/*.js`/AI 工具状态目录。

### 5.13 真实产物路径

`artifacts/runs/<run_id>/`（tracks.jsonl + meta.json）、`artifacts/benchmarks/`、`artifacts/spatial/`、`artifacts/audits/gate0/`。
**注意**：`artifacts/runs/` 下同时有 benchmark 目录（如 `bench-640@10Hz-live-*`）与真实 run——取最新需按需筛选。

---

## 6. 当前实测数据（可作为回归基线）

### 6.1 L1 基准（1080P 独行侠vs火箭，CPU，10Hz）

| 配置 | state age p50/p95 | perceive p50 | 丢帧 |
|---|---|---|---|
| 640@10Hz-live | **32ms / 79ms** | 36.1ms | **0** |
| 960@10Hz-live | 47ms / 94ms | 49.4ms | 0 |
| 640 逐帧背压 | 328ms / 344ms | 32.8ms | 0（**29.8fps > 25fps 源**） |

报告：`artifacts/benchmarks/bench-20261002-145908.json`

### 6.2 L2 标定（D3，40s @10Hz）

| 指标 | 结果 | 门限 |
|---|---|---|
| 主段 coverage | 0.87 | 0.90（差 3pp） |
| valid 段 | 8/14 | — |
| 重投影 | 富点段 p50≤7.9px；全部段 p95≤15px | ≤8px ✅ |

### 6.3 L4 事件（150s Q1 实战，t=3250-3400）

- **3 个 narratable make，conf=1.00**（pose+scoreboard 双源对齐）：t≈3351.4 / 3354.7 / 3379.3
- 比分实际变化 8-13 → 11-15（3 次得分，与检测吻合）
- 孤立 make（conf=0.75 只叠加）、单源 shot（conf=0.45 不解说）按契约降级

### 6.4 权威数据划分 v2（`DATA_ASSETS_AUDIT.md` §3.2）

| 段 | 范围（源视频秒） | 状态 |
|---|---|---|
| TRAIN-A | 3880-3960（slice_q1.mp4） | **已烧毁** |
| BENCH | 0-40 / 70 / 3300 单帧 / 若干探针帧 | **已烧毁** |
| **TRAIN-B** | **3400-3500**（Q1 末段） | **待标注** |
| **HOLDOUT** | **9600-9700**（Q4 中段） | **冻结——验收管线禁跑** |
| HOLDOUT 备选 | 8490-8590 | 冻结 |

**HOLDOUT 触碰披露**：9600-9700 曾被旧权重做**检测级**特征提取（batch_state.json）；**标定/事件/指标/渲染管线零触碰**。

---

## 7. 未完成工作（按优先级）

### 7.1 🔴 P0：AWS 账号（阻塞一切云上工作）

| 项 | 动作 |
|---|---|
| Gate 0-1 | `aws bedrock list-foundation-models --region ap-southeast-1`，确认 Sonnet 4.6 / Qwen3-235B 在区 |
| Gate 0-2 | **CDK bootstrap 权限**（v3.0 复核漏查项，受限账号最常见拒点）：`agentcore deploy --dry-run` |
| Gate 0-3 | 现场/模拟网络到 ap-southeast-1 的 RTT 实测 |
| Gate 0-4 | **CLI 坑清理**：`pip uninstall bedrock-agentcore-starter-toolkit` → `npm i -g @aws/agentcore`（Node 20+） |
| D1（10/3） | hello-agent **真实部署**（CodeZip 免 Docker）；CDK alpha L2 双路径 |
| 决策点 | **R0 Region 裁定**：新加坡实测可行 → 关闭；不可行 → 按 §2.1 回退 us-east-1 |

### 7.2 🟠 P1：L2↔L4 集成（纯本地可做，**建议下一个做这个**）

**目标**：把标定结果接入事件层，打通「视频 → events 带 court 坐标」完整链。

具体工作：
1. **court 过滤事件误报**：`PoseShotDetector` 增加 court 坐标校验——用 `segments[].H` 把球员 foot（bbox 底中点）投到半场，判定是否在场内（如 Y∈[0,47] 且 X∈[0,50]，可加 margin）；非场内 → 丢弃。预期压掉看台近景举手误报（当前 22 个里大部分）。
2. **zone 回填**：`events[].zone` 当前为空字符串 → 用 `court_model.zone_of(x, y)` 填（`cv/spatial/court_model.py` 已有该函数）。
3. **offense_direction 推导**：`segments[].offense_direction`（left/right）→ 来源 `manual_anchor` 或 `rule`（该段内攻方球员 x 中位数相对半场中心的侧）；**未知置空不猜（I-2）**；为空时依赖方向的指标全部置空。
4. **`calib_origin` 传递**：段级标定来源（auto_motion/manual）写入 segments。
5. **管线合并**：把 `calibrate_video.py` 与 `detect_events.py` 串成单条命令（或让 `detect_events.py` 内部调标定）。

**验收**：150s 实战段的事件误报 < 5 个；每个 make/shot 事件带 zone；`docs/GATES_ACCEPTANCE.md` 的 D-gate 记录更新。

### 7.3 🟠 P1：D3 完全收口（目标域微调）

**差距**：主段 coverage 0.87 < 0.90，根因是碎镜/遮挡帧三档重试仍检出 <4 点（模型侧问题，非架构问题）。

**收口路径**：
1. 从 **TRAIN-B（t=3400-3500）** 抽帧（如每 1s 一帧 = 100 帧）
2. 选标注平台（`docs/REFERENCE_ASSETS.md` 已评估：Supervisely 轻量 / CVAT 需 Docker / Roboflow 云端）——**推荐 Roboflow 或 Supervisely**（Windows 本机成本低）
3. 标 48 关键点（映射表 v1-beta 的 8 个 high 点优先，其余标 `v=0`）
4. 微调 `court_kpt.pt`（当前是 Roboflow 公开权重）→ 目标域 mAP50 提升
5. 重跑 `calibrate_video.py` 验证 coverage ≥0.90

**依据**：`_annot/spatial/kpts_indexed.jpg` 是腾讯域画面已有 48 点实跑结果，说明模型在目标域**部分可用**（缺的是检出率）。

### 7.4 🟡 P2：L2 映射表精化（与 7.3 并行或替代）

当前 `keypoint_map.py` 有 8 个 high 点 + 6 个 mid 点，**其余 34 个索引未映射**（标 low）。
若微调后仍不够，可：
1. 补 mid/low 点位语义（需多视角 GT 交叉验证，方法见 `keypoint_map.py` 文档字符串）
2. 或改用 **RANSAC + 半场几何约束**（用已知的场地线方程过滤投影点）

**注意**：映射表推导方法是「Roboflow GT + flip_idx 对称结构 + v4 手动标定反推」——`_annot/spatial/spatial_pipeline.py` 的 v4 标定（P4 像素 ↔ W4 世界，禁用区四角）是可信基准。

### 7.5 🟡 P2：L3 身份层（八模块身份解析器）

`docs/TECH_STACK.md` §3 有完整设计：可读性门控 → 封闭集分类（两队名单先验）→ 号码 OCR 投票（每 5 帧投票、连续 3 次一致）→ ReID 融合仲裁 → HITL。

**已有种子**：`_annot/work/identity.json`（6 人 HITL 确认，method=`human_visual_jersey_reading`）：
- 331 = Amen Thompson #1 HOU、359 = Clint Capela #15 HOU
- 506 = Naji Marshall #13 DAL、334 = Klay Thompson #31 DAL 等

**依赖**：`videos/official_nba_cn/`（37 个官方素材）+ 两队名单先验。

### 7.6 🟢 P3：L6/L7/L8/L9（等 AWS 或时间富余）

- **L6 语义**：Bedrock 五段式解说管线（Sonnet 4.6 编排 → Qwen3-235B 中文文案 → 事实校验 pass）
- **L7 TTS**：CosyVoice3-0.5B 主选 / Polly Zhiyu 兜底（SSML `x-amazon-pinyin`）
- **L8 渲染**：Remotion（中文必须本地 woff2 + `loadFont` + `delayRender`；Lambda 选 arm64）
- **L9 部署**：CDK 单 app 多 stack + AgentCore（Strands + Gateway MCP）

**P0 下载清单**（TECH_STACK §13，除 whisper small 已下）：
1. `Systran/faster-whisper-large-v3`（~3GB，本地缓存是空壳必补）
2. `FunAudioLLM/Fun-CosyVoice3-0.5B-2512`（~3GB）
3. 中文字体 woff2（Remotion 本地打包）

---

## 8. 时间线与门禁（`GATES_ACCEPTANCE.md`）

| 日期 | 里程碑 | 门禁 |
|---|---|---|
| 10/2（已过） | Gate 0 大部 + L1/L2/L4/L5 首轮 | ✅ G0-5/6/7/8/9 |
| **10/3** | 实时链（已达标）+ **最小 AgentCore 部署** | **D1**（需 AWS） |
| 10/4 | 自动标定门禁 + 全链首通 | D2、D3 |
| 10/5 | 10 分钟 soak + 参数冻结 | D4、D5、Soak |
| 10/6 | 演练 1（全流程+发布）+ 三人互备 | D6、D7 |
| 10/7 | **候选版本** + 路演稿 | D8 |
| 10/8 | **冻结 + 演练 3**（含 holdout 真实在线首跑） | Holdout 门 |
| 10/9 | 只修 bug；离线演示包；出发 | — |
| **10/10** | **赛日**：18:00 发片 → 全流程 <30min → **19:30 提交铁律** | — |

**门禁不过的裁决**（技术路线 §7）：D1-D4 不过 → 砍王牌保主线；D5 不过 → 切 OpenCV 渲染。

**团队分工**（`GATES_ACCEPTANCE.md` §0）：轨道A（用户423773 + 亮哥，数据/指标/语料，比赛日人工校对官）、轨道B（咔咔段，AWS/Agent/渲染/前端）、演示官（待指定）。

---

## 9. 风险台账摘要（完整见 `docs/GATES_ACCEPTANCE.md` §5）

| ID | 风险 | 对策 |
|---|---|---|
| **R0** | Region 冲突（裁定新加坡 vs 赛规 us-east-1） | README §2.2 三条件回退 |
| **R1** | AWS 账号未到（CDK bootstrap 拒点） | Gate 0-1/2；10/5 升级高危 |
| R2 | 官方数据格式/粒度未知 | 适配器已就绪 + 自算兜底（L5 已消解大半） |
| R3 | 转播切镜致单应/跟踪断裂 | M0-M7 + segment 命名空间 + 切镜静默 |
| R4 | 身份错误→解说事故 | 三级融合+HITL 3 分钟闭环 |
| R5 | 现场网络不可假设 | Gate 0-3 RTT + 离线演示包（10/9） |
| R6 | v3.0 原文缺失（7 项待取证） | README §3 清单 |

**勘误表（`TECH_STACK.md` §11，7 条已证伪结论）**——勿再引用：
① Kuo Sloan 2016 查无此文 ② MediaConvert 不支持自定义字体 ③ ORT INT8 动态量化对 YOLO 无效（用 OpenVINO/NNCF）④ Keisler/Where's the Playbook 查无此文 ⑤ CPU 估算修正 ⑥ AgentCore 自建保活是反模式（V2 + 页面加载即建 session）⑦ 命名勘误（DeepSportLab→DeepSportradar 等）

---

## 10. 附件与参考资料（用户提供，`REFERENCE_ASSETS.md` 有完整映射）

| 附件 | 位置 | 用于 | 时机 |
|---|---|---|---|
| `CVPR.pdf` | D:\下载 | **《From Broadcast to Minimap》SoccerNet GSR 冠军论文** | L2 战术板管线对标（技术轮五个数字） |
| `Cui_SportsMOT_...ICCV_2023.pdf` | C:\Users\Charles\Desktop | 多目标跟踪数据集评测协议 | D2 门禁（tracker 对比实验设计） |
| `Worldpose.pdf` | C:\Users\Charles\Desktop | 世界杯转播 3D 姿态基准 | P2 / 技术轮素材 |
| `Yeung_AthletePose3D_...CVPRW_2025.pdf` | C:\Users\Charles\Desktop | 运动 3D 姿态 benchmark | P2 |
| `supervisely-master.zip` | D:\下载 | 标注平台 | D2/D3 数据标注（与 CVAT 二选一） |
| `cvat-develop.zip` | D:\下载 | 标注平台（需 Docker） | 备选 |
| `COCO-WholeBody-master.zip` / `mmpose-main.zip` | D:\下载 | 133 点姿态框架 | **P2，冻结后再说**（v3.0 明确不上） |

---

## 11. 交接检查清单（Zcode 开工前逐项确认）

- [ ] `git log --oneline -1` 应为 `22dec59`；`git log origin/main --oneline -1` 一致
- [ ] `git status` 干净（`.gitignore` 已排除数据/权重/临时文件）
- [ ] `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest cv/tests -q` → **33 passed**
- [ ] 读 `docs/README.md`（口径 + 术语表）与 `docs/DATA_CONTRACT.md`（五条不变量）
- [ ] 确认 AWS 账号状态（**最高优先级**）
- [ ] 确认 `videos/NBA常规赛_独行侠vs火箭中文解说全场回放_1080P.mp4` 在位（118MB 级，git 未跟踪）
- [ ] 确认 `artifacts/` 下基准报告与 `artifacts/audits/gate0/` 证据在位
- [ ] **不要**动 HOLDOUT 段（t=9600-9700）——留给 10/8 验收演练
- [ ] 若需清理临时文件：`_tmp*` 已被 gitignore，可安全删除

---

## 12. 建议的下一步（Zcode 开工顺序）

1. **立即**：向赛方追问 AWS 账号（R1 红色阻塞，10/5 是升级线）
2. **P1 并行**：L2↔L4 集成（§7.2）——纯本地，价值最高，可立刻开工
3. **P1 并行**：D3 收口数据准备（§7.3，TRAIN-B 抽帧 + 标注平台选型）
4. **AWS 到位后**：Gate 0-1/2/3/4 + D1 hello-agent → **关闭 R0 Region 裁定**
5. **持续**：每完成一个功能就 push（赛规只取 20:00 前最后 commit）；门禁表每日更新

---

## 13. 变更记录

| 日期 | 变更 | 作者 |
|---|---|---|
| 2026-10-02 | 初版：全会话内容交接（文档体系/代码架构/技术发现/未完成工作/门禁/风险） | 交接会话 |
