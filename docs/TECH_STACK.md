# TECH_STACK.md — 九层技术栈定稿

> 版本：v1.0 ｜ 生成：2026-10-02 ｜ 上游：[README.md](./README.md)（口径）｜ 事实源：[DATA_CONTRACT.md](./DATA_CONTRACT.md)
> 每项格式：**选型 → 版本锁定 → 许可证 → 为什么选 → 降级路径 → Owner → 证据状态**。
> 范围切割：P0 = 比赛日必在；P1 = 时间富余则上；P2 = 冻结后再说（v3.0 口径）。

---

## 0. 总架构（R3 双轨混合流，一页图）

```
[输入: 腾讯体育 NBA 官方转播视频流/文件] 
   │
   ├─ L1 感知层  YOLO11(+pose) → ByteTrack → 像素轨迹        （蛟龙16Pro, 640@10Hz, holdout逐帧）
   ├─ L2 空间层  PySceneDetect → 48关键点自动标定 → ECC传播   （逐帧有效性门控）
   ├─ L3 身份层  球衣色板分队 → 号码OCR投票 → ReID仲裁 → HITL
   ├─ L4 事件层  姿态+比分牌+音轨词检+VLM 四源投票            （事件设计球无关）
   ├─ L5 指标层  官方数据优先 → 自算代理兜底 → 未知置空        (api.nba.cn inside/*)
   ├─ L6 语义层  Bedrock: Sonnet4.6(编排/帧理解) → Qwen3-235B(中文文案) → 事实校验pass
   ├─ L7 生成层  CosyVoice3(TTS) / Polly Zhiyu(兜底) + ducking混音
   ├─ L8 渲染层  Remotion(成片+网页同构) / OpenCV(兜底) + MediaConvert(收尾)
   └─ L9 部署层  CDK单app多stack + AgentCore(Strands+Gateway MCP) @ ap-southeast-1
                    ↓ 全程产物 = Annotation JSON（DATA_CONTRACT.md）
```

**分层责任矩阵**（谁负责准确度、谁负责惊艳）：

| 层 | 责任 | 失败容忍度 |
|---|---|---|
| L1-L2 感知/空间 | "在哪里"：坐标/轨迹/身份 —— 精确但无语义 | 位置错=叠加层崩 |
| L5 指标锚点 | "是多少"：官方数据优先，自算兜底 | 有官方数据则零风险 |
| L4/L6 语义 | "是什么/为什么"：战术命名、因果解说 —— LLM 禁止单独产出数字 | conf<0.6 只叠加不解说 |
| L9 Agent | "还能怎样"：问答、相似回合、可调重放 | 不进关键路径 |

---

## 1. L1 感知层（检测 / 跟踪 / 姿态）— P0

### 1.1 检测+姿态：Ultralytics YOLO11

| 项 | 内容 |
|---|---|
| 选型 | YOLO11n-pose / YOLO11s（640 输入）；本地微调 `runs/pose_finetune/weights/best.pt`（**Box mAP50 0.847 / Pose mAP50 0.837**，pose 数据集 1280 train/270 val，验证于 270 val 图/2571 实例；另有 det_finetune 权重 mAP50 0.765，其图片集已不在位）【本工作区实测】 |
| 版本锁定 | `ultralytics>=8.4.63,<8.5`，`pip freeze` 落锁进 repo；**禁用默认 tracker**（v8.4.63 起默认已变 TrackTrack【已核实】），代码显式 `tracker="bytetrack.yaml"` |
| 许可证 | AGPL-3.0 —— 黑客松演示无碍，决赛技术轮被问须如实说明 |
| 为什么 | 已完成微调闭环；同型号实测吞吐足够（§10） |
| 降级 | RTMO-t ONNX（rtmlib，免 mmcv，MIT）+ 4 进程 c7i；**注意 ORT INT8 动态量化只作用于 MatMul 对 YOLO 无效，CPU 加速走 OpenVINO 静态量化/NNCF**【已核实，见 §11 勘误】 |
| Owner | 轨道A（用户423773+亮哥） |
| 证据 | 【本工作区实测】`_annot/runs/`（pose+det 双权重与 3 份训练日志）、`_annot/dataset/pose/`（data.yaml：kpt_shape [17,3]，1280 train/270 val） |

### 1.2 跟踪：ByteTrack（显式）+ supervision

| 项 | 内容 |
|---|---|
| 选型 | supervision 的 ByteTrack 封装（`roboflow/supervision`，MIT）；**显式 bytetrack.yaml** |
| 版本锁定 | `supervision>=0.28,<0.30`（trackers 新包 API 稳定期）；与 ultralytics 版本一起 freeze |
| 备胎 | Deep-EIoU（WACV'24，SportsMOT 榜首）/ Hybrid-SORT（AAAI'24）——**赛前在两队各 10 段真实片段对比 ID switch 率，谁好用谁上**（门禁 D2） |
| 为什么 | 与叠加库同生态；ID switch 是解说事故之源（I-4 不变量的工程动因） |
| Owner | 轨道A |
| 证据 | 【本工作区实测】`_annot/work/tracks.jsonl`（17 人同框、conf 0.27–0.87 分布已知）——但注意该产物是 **2Hz 抽稀**，实时链必须逐帧重测 |

### 1.3 姿态（P2）：RTMPose / rtmlib

v3.0 复核 §1：**RTMPose 整体 P2，冻结后再说**。COCO-17 已由 YOLO11-pose 覆盖；29/133 点不做。启用时走 rtmlib（ONNX 免 mmcv）。

---

## 2. L2 空间层（场地配准 / 防镜头失效）— P0，本赛事技术灵魂

### 2.1 管线（M0–M7 抗漂移，来自《风险-技术解法全景映射》§2）

```
M0 PySceneDetect 切镜（ContentDetector(27) + AdaptiveDetector 抗 pan 误判）
M1 主视角段挑选（possession 时长占比 80% 的段）
M2 篮球场 48 关键点检测（yolo11n-basketball-court-keypoints, HF koppolusameer）
M3 索引→地标映射（HITL 补全映射表后即比赛日自动标定器）
M4 单应求解 + 场地线对齐微调（重投影误差最小化）
M5 ECC/ORB 帧间传播（cv2.findTransformECC(MOTION_HOMOGRAPHY)，热启动+周期锚定）
M6 残差监控（重投影误差突变 → 自动重锚定/降级）
M7 有效性门控（coverage≥90% / 重投影≤8px 可用、≤15px 边缘 / 脚点误差≤0.60m）【待取证-v3.0原文：门禁数值出处】
```

| 项 | 内容 |
|---|---|
| 选型 | 如上 M0–M7；48 关键点模型 **已下载实测可用**（yolo11n-pose 格式）【本工作区实测】 |
| 版本锁定 | `scenedetect>=0.6.4,<0.7`；OpenCV `opencv-python>=4.9,<4.11` |
| 许可证 | PySceneDetect BSD-3；HF 关键点模型按其 HF 页声明 |
| 为什么 | 防RPA式硬坐标失效：转播 pan/zoom 下静态单应必漂；自动运动标定为主路径是 v3.0 死守项 |
| 降级 | 手动 4–6 点单应（20 行代码，重投影可控 2–3px）——**只能 `calib_origin="manual"` 明示 fallback，不得是唯一主路径**（v3.0 复核 §1 第 7 条） |
| 砍单 | ❌ TVCalib / PnLCalib / KaliCalib 整套移植（足球向/重，12h 内不值——技术细节留作技术参考库） |
| Owner | 轨道A（映射表 HITL 补全）+ 轨道B（管线工程） |
| 证据 | 【本工作区实测】`_annot/spatial/`：`H_wld2px.npy`（世界→像素单应）、`spatial.jsonl`（182KB，含 `court_xy_ft`/`zone`/`is_three_candidate`）、`minimap/` 8 帧、`court_kpt.pt`；关键点模型已下载 |

#### L2 实测结论（2026-10-02，cv/spatial/ 首轮实现 + 40s 目标域验证）

1. **M5 ECC 实测不可靠，已停用**：相邻帧相关性 cc≈0.19（未对齐）、1s 间隔直接不收敛（观众闪烁+大位移破坏灰度 ECC 假设）；GSR 冠军方案同样逐帧跑关键点。代码保留（`use_ecc=True` 实验开关），比赛日配置不启用。
2. **RANSAC 阈值单位教训**：`cv2.findHomography` 的 RANSAC 阈值作用于 **dst（世界英尺）空间**——误设 5.0 等于 5 英尺宽松阈值，错配点全成内点、误差虚高 21-41px；修正为 1.0ft 后首个 valid 段出现（reproj p50 7.9px ≤ 8px 门限）。
3. **尺度敏感**：court 模型 640 CPU=124ms/帧；960 在部分帧零检出而 640 检出 6 点——比赛日双档实测选优。
4. **映射表 v1-beta**（`cv/spatial/keypoint_map.py`）：8 个 high 点（禁区 4 角+FT 线 3 点+双 wing+弧顶）+ 6 个 mid 点经 RANSAC 兜底；数据驱动推导（Roboflow GT + flip_idx 对称结构 + v4 手动标定反推）。**D3 未整体达标**：阵地战段 coverage 0.5-1.0 ✓，但全段平均不足 0.90（碎镜头段检出<4 点属预期，切镜本该静默）；下一步补 mid/low 点位语义与检出增强（960/640 并集、kpt_conf 调优）。

---

## 3. L3 身份层（分队 / 号码 / ReID / HITL）— P0

八模块身份解析器（《风险-技术解法全景映射》§3）：可读性门控 → 封闭集分类（两队名单先验）→ 号码 OCR 投票（每 5 帧投票、连续 3 次一致）→ ReID 融合仲裁 → HITL 终审。

| 子项 | 选型 | 版本/许可 | 降级 |
|---|---|---|---|
| 分队 | 预注册球衣色板（火箭/独行侠主客各 2 套，HSV+直方图聚类——**两队已知是巨大优势**） | 自研 | SigLIP+KMeans 零样本（Roboflow 教程验证） |
| 号码 OCR | jersey-number-pipeline 思路（姿态引导裁剪+PARSeq+tracklet 投票） | CC BY-NC（演示无碍）；PARSeq 权重在 README Drive | PaddleOCR + 5 帧投票 |
| ReID | SynergyReID（数据在仓库）/ OSNet ONNX（CPU 实时） | 训练数据 436 ID/8569 图在库内【已核实】 | CLIP-ReIdent（98.44% mAP） |
| HITL | 自研校对工具（改 JSON 不改模型，3 分钟生效） | — | 比赛日"人工校对官"专岗（轨道A） |

**置空规则**：`team=null` → 该球员引力/防守压力全部置空（DATA_CONTRACT §7.4）。`work/identity.json`（6 人 HITL 确认）【本工作区实测】为首批种子。

Owner：轨道A（号码/色板/名单先验）+ 轨道B（工具链工程）。

---

## 4. L4 事件层（四源冗余投票器）— P0

| 证据源 | 实现 | 版本锁定 | 备注 |
|---|---|---|---|
| 物理规则 | 出手=球离腕 0.35m+上行+抛物线朝筐；**进球=入网减速至自由落体 10–90%（遮挡免疫）** | 自研（Shot Evaluator 思路） | 逻辑主源 |
| 姿态 | 手臂上举+起跳（kpts17 几何） | 随 L1 | 球无关判定的主源 |
| 比分牌 OCR | 固定 ROI 数字模板匹配（NBA 比分条）；每 segment 读一次 | 自研 + PaddleOCR 兜底 | **game_state 唯一来源 + make/miss 硬证据** |
| 音轨词检 | faster-whisper `word_timestamps=True`，"三分/for three"±1.5s 窗口；`initial_prompt` 注入两队球员名（WER 0.217→0.180【已核实】） | `faster-whisper>=1.0,<2.0`，模型 large-v3（本地缓存是空壳，**P0 下载项**） | Whisper Courtside 研究结论 |
| 欢呼检测 | YAMNet（AudioSet 521 类，CPU 秒级） | TF-Hub | cheering/applause 时间序列=高光锚点 |
| 动作分类（P1） | R(2+1)D 10 类（shoot/pick/ball-in-hand 85%，权重可下载） | 权重按 repo README | pick 类给挡拆投票 0.3 权重 |

**融合规则**：`verify` 三选二起判（DATA_CONTRACT §6.1）；`conf<0.6` 只叠加不解说。**事件设计球无关**（v3.0 复核 §1：球检测 mAP≈0.18 为最弱一环）。

Owner：轨道A（规则与词检）+ 轨道B（投票器工程）。

#### L4 实测结论（2026-10-02，`cv/events/` 三源实现 + 150s 目标域实战验证）

1. **三源融合已验证**：150s 实战段（Q1，比分 8-13→11-15 期间 3 次得分）产出 **3 个 narratable make（conf=1.00，pose+scoreboard 双源）**——姿态出手与比分变化时间对齐成功；孤立 make（conf=0.75）与单源 shot（conf=0.45，只叠加）按预期降级。
2. **band-diff 状态机教训**：ESPN 比分变化带**翻牌动画**——若每帧刷新基准，渐进变化每帧增量小于阈值就永不触发（实测漏报 2/3 得分）；修复=**基准只在稳定时更新**（|Δ|<阈值才刷新，动画累计差冻结比较）。
3. **姿态源误报与过滤**：不设限会把观众/啦啦队举臂全判出手（150s 段 25 个误报）；`min_person_h=130px`（features_all 先验：场上球员 ph≈130-190）+ up_hold 0.15s 后压到 22 个，剩余误报（看台近景举手）需 **court 坐标过滤**（foot 在场内）——即 L2 标定接入事件层的集成点，下一步实现。
4. **音频链路坑**：av 19 移除 `metadata_errors` 与 faster-whisper 1.2.1 不兼容 → **ffmpeg 管道解码 numpy 直喂**（`_load_audio`），彻底绕开 av 版本地狱；whisper small int8 CPU 转写 150s 音频 33s（比赛日 large-v3 预算 ~3-5min，可接受）。
5. **词表校准**：ASR 把"打进"识别为"打劲"（腾讯解说实测）——常见变体直接入表；中文解说补充"两分/上篮/抛投/干拔/后仰"；**音频 t 必须加 `--audio-offset`**（截取段相对源视频的偏移）。

---

## 5. L5 指标层（官方口径锚点）— P0

| 指标 | 主源 | 自算兜底 | 版本/许可 |
|---|---|---|---|
| xFG% | ① Portal 官方数据 ② `api.nba.cn/nba-web/api/web/inside/shot?gameId=`【本工作区实测可用，Referer 带 china.nba.cn】 | LR/LightGBM（特征=距离/角度+最近防守距离+contest 高度代理+出手类型+分区命中率；训练集=2015-16 SportVU shot detail + 25-26 投篮日志） | `lightgbm>=4.x` MIT |
| Gravity | 官方 / `inside/def` | `gravity_proxy_eq_defenders`（Σexp(−λd)，λ=0.5–1.5m 用两段训练视频校准后**冻结**；三条形态对齐规则见 DATA_CONTRACT §7.3） | 自研 |
| Leverage | 官方 | PBP 逻辑回归胜率模型（anpatton 教程起点）→ 事件 ΔWP；**前置=game_state.score**，无比分置空 | `scikit-learn>=1.4` |
| 防守压力 | — | `nearest_defender_distance_m` 纯几何（依赖 offense_direction+team） | 自研 |

**呈现纪律**：永远带来源徽标（"NBA官方"/"自算代理"）——诚实度本身就是严谨性信号（PRD 评分工程引用）。
**校准集**：2015-16 SportVU（631 场 25fps，含火箭/独行侠真实回合）+ `nba_api` shotdetail（含 closest defender）。

#### L5 官方适配器实测（2026-10-02，`cv/metrics/official_adapter.py`）

api.nba.cn inside API 结构已探测（全部【本工作区实测】，真网冒烟通过：火箭 gameId=0022500540，fga=88/96）：
- `shot?gameId=` → **逐投 xFG 序列**（`shots[]: {success, shotQuality}`，88-96 条/队）**但无时间/球员锚点** → 适配器内置**序列对齐**（CV 检出 make/miss 模式 + 估距 ↔ 官方序列滑窗匹配，评分 0.6×命中位 + 0.4×xFG 一致性）；
- `leader` → 四榜（sdl/mds/le/dpg）×5 条带 playerId/gameId；
- `def?gameId=` → 当前恒空（data=None，多 gameId 验证），不依赖；
- `config` → topShot 高光（带球员与 eventId）+ 使用指南新闻。
输出契约：`metrics.xFG[].src="official_cn_api"`（与 DATA_CONTRACT §7.2 枚举一致，永不冒充 Portal 的 `official` 档）。

Owner：轨道A（指标与校准，比赛日人工校对官）。

---

## 6. L6 语义层（Bedrock 全家桶）— P0

| 组件 | 选型 | 用途 | 证据 |
|---|---|---|---|
| 编排+帧理解 | Claude Sonnet 4.6（Bedrock，`us.anthropic.claude-sonnet-4-6` 推理档案形态；**ap-southeast-1 区域可用性在 Gate 0 实测确认**） | 抽帧问答、战术命名（受限词表）、事实校验 pass | 【已核实】模型卡在区 |
| 中文文案 | Qwen3-235B-A22B-2507（Bedrock，`qwen.qwen3-235b-a22b-2507-v1:0`） | ≤25 字解说微文案、三风格 | 【已核实】模型卡 |
| 战术推理（P2） | DeepSeek-R1（Bedrock） | 技术轮展示思考链 | 【已核实】在区 |
| 便宜杂活 | Nova Lite | 分类/路由 | foundation models 默认开通【已核实】 |
| 知识库 | Bedrock KB + **S3 Vectors**（❌ OpenSearch Serverless：2 OCU 常开烧钱+凑数感） | 术语表/两队资料/解说语料 RAG | 【已核实】S3 Vectors 配额页 |
| 视频 VLM（P1） | TwelveLabs Pegasus 1.2（Bedrock）或自部署 Qwen3-VL-8B | 语义验证组件（R1 降级角色，**永不单独成立**） | 【已核实】model 卡 |

**解说五段式管线**：事件时间线 → 选材（4–6 个 narratable 事件，按 leverage×视觉冲击排序）→ 逐事件微文案（Qwen3-235B，风格条件 tactical/popular/caption）→ **事实校验 pass（Sonnet：词中数字必须 ∈ JSON）** → 节奏布局（TTS 时长=字数/5.5，不重叠检查）。
**文风**：few-shot 人设提示词只蒸馏文风不克隆音色；QLoRA（Qwen3-8B+3k-8k 语料）为可选增强，**宁缺毋滥**。

Owner：轨道B（Bedrock 工程）+ 轨道A（语料）。

---

## 7. L7 生成层（TTS / 混音）— P0

| 项 | 选型 | 版本锁定 | 关键细节 |
|---|---|---|---|
| TTS 主 | CosyVoice3-0.5B（Apache-2.0） | `Fun-CosyVoice3-0.5B-2512`（HF/镜像） | **必须 3.0**（拼音读音修正）；2.x 多音字概率性读错（issue#1795 无解）；克隆只用通用音色（音色权风险） |
| TTS 兜底 | Polly Zhiyu（托管） | — | **SSML `<phoneme alphabet="x-amazon-pinyin" ph="bo2">` 修正读音**（neural 音色全支持）；config 一键切换本身是韧性演示点 |
| ❌ 排除 | Nova Sonic 家族 | — | **无中文**【已核实官方文档】 |
| ASR | faster-whisper large-v3（词检）/ SenseVoiceSmall（备胎） | large-v3 本地缓存空壳，**P0 下载**（hf-mirror ~3GB） | |
| 混音 | ffmpeg `sidechaincompress` ducking（解说出现时原声压 30%）+ loudnorm | ffmpeg>=6.0 | time_map 兜住成片时长变化 |

Owner：轨道B。

---

## 8. L8 渲染层（成片 + 网页同构）— P0

| 项 | 选型 | 版本锁定 | 关键细节 |
|---|---|---|---|
| 主渲染 | Remotion（React 程序化渲染） | `remotion>=4.0.164`（fonts API 版本线）；**@remotion/lambda 选 arm64**（x86_64 无 CJK，arm64 仅 Regular 无 Bold） | 同一组件=离线成片+网页叠加层；**中文必须本地 woff2 + `loadFont({family,url:staticFile(...)})` + `delayRender`**；SVG `<text>` 独立文档上下文字体回退（v4.0.525+ 缓解）；许可证：个人/≤3人公司免费【已核实】 |
| 兜底渲染 | OpenCV/FFmpeg 烧帧（NVENC 加速） | — | 与 Remotion 共用同一 JSON 的纯函数实现（DATA_CONTRACT 派生规则 1） |
| 收尾 | MediaConvert | — | 转码 + burn-in 字幕（ZH+HANS+StylePassthrough，**不能上传自定义字体**→品牌字体预烧）+ 静态角标；❌ 动态叠加（ImageInserter 仅静态 PNG）【已核实能力边界】 |
| 叠加标注 | supervision annotators | 随 §1.2 | Trace/Circle/Label/Polygon/HeatMap/PercentageBar/BackgroundOverlay 一行一效果 |

**视觉语法规范**（从 R4 转播图形学吸收）：主队色描边+名字条、轨迹渐隐尾迹、出手 0.5s 定格+画中画放大+概率条动画、切镜静默、角落 2D 战术板 PiP（与主画面同步=招牌镜头）、引力=气泡半径、防守压力=红色梯度圈、Leverage=胜率条摆动。
**视觉密度预算**：同时刻 ≤4 类标注、≤2 个文字元素——渲染层的纯函数检查（《风险映射》S23 解法）。
**铁律**：不遮挡球与持球人（官方明确警告"喧宾夺主"）。

Owner：轨道B（咔咔段，渲染层原型负责人）。

---

## 9. L9 部署层（AWS / CDK / AgentCore）— P0

### 9.1 AgentCore（硬性要求）

| 项 | 内容 |
|---|---|
| 框架 | Strands Agents SDK（AWS 自家开源，AgentCore 原生，评委亲和度最高） |
| CLI | **npm `@aws/agentcore`（Node 20+）**；**先 `pip uninstall bedrock-agentcore-starter-toolkit`**（旧 pip 包 shadow 新 CLI，Windows 高发）【已核实】 |
| 构建 | **CodeZip 默认（免 Docker）**；Container 类型才需要 Docker【已核实】 |
| 部署双路径 | ① `agentcore deploy`（内部即 CDK）② `@aws-cdk/aws-bedrock-agentcore-alpha` L2 —— 双保险，Day1 自账号验证定稿（门禁 D1） |
| 调用 | boto3 `bedrock-agentcore` client `invoke_agent_runtime(agentRuntimeArn, runtimeSessionId, payload, qualifier)`；IAM 需 `bedrock-agentcore:InvokeAgentRuntime`【已核实】 |
| 冷启动 | `platformVersion="V2"`（空代理冷启动 P75≈2s，热 <100ms）；**页面加载即建 session，自建 keep-warm ping 是反模式**【已核实】 |
| session 策略 | `runtimeSessionId` 按 `segment_id` 固定（解说连贯性），segment 切换即换 id（v3.0 复核 §5.6） |
| Gateway MCP 工具 | `query_events(t0,t1)` / `get_player(name)` / `retrieve_similar_plays(event_id)` / `get_official_metric(metric,event)` / `replay_moment(event_id,speed)` |
| Memory | 解说风格偏好+提问历史（"越用越懂你"） |

### 9.2 CDK（硬性要求）

单 app 多 stack：`FrontendStack`（CloudFront+S3+Cognito）/ `ApiStack`（HTTP API+WebSocket+Lambda+DynamoDB）/ `PipelineStack`（SFN+EventBridge+IAM）/ `MediaStack`（MediaConvert 自定义资源）/ `AgentStack`。
**Region = ap-southeast-1**（口径与回退条件见 README §2.2）；bootstrap 权限是 Gate 0 检查项。

**CloudFront 发布纪律**：`index.html` behavior `no-cache` 且 **min TTL 必须为 0**（官方警告 min TTL>0 会无视源站 no-cache）；哈希资产 `max-age=31536000, immutable`；invalidation 只作紧急手段；**SPA 深链 403+404 双 custom error response**（S3 REST 源站对不存在 key 返回 403）。
**Cognito**：公开只读零鉴权；前端直连才用 Identity Pool Guest access（unauth 最小权限）。

### 9.3 服务多样性清单（机器分直接来源，每项一句"为什么非它不可"）

**必须（12）**：S3、CloudFront、Cognito、Bedrock（Sonnet4.6+Qwen3-235B+KB）、AgentCore Runtime、Lambda、Step Functions、API Gateway（HTTP+WS）、DynamoDB、MediaConvert、Transcribe、Polly。
**加分（9）**：AgentCore Gateway/Memory/Observability、S3 Vectors、BDA、Rekognition、EventBridge、Secrets Manager、CloudWatch、Budgets（FinOps 叙事）、TwelveLabs Pegasus。
**勿用（评委一眼看穿的凑数项）**：OpenSearch Serverless、IVS、QuickSight/Location Service、Aurora pgvector。
**成本纪律**：`aws budgets` 建 $50 预算告警；资源打 `hackathon=true` 标签；GPU/endpoint 用完即删。

### 9.4 前端（55 分观感的主战场）

| 项 | 选型 | 版本锁定 |
|---|---|---|
| 框架 | React + Vite + Tailwind | `vite>=5`，`react>=18` |
| 播放器 | Vidstack（时间轴事件标记/章节/缩略图） | `@vidstack/react>=1.12` |
| 图表 | ECharts（概率条/投篮图/统计卡） | `echarts>=5.5` |
| 球场 | 自绘 SVG 半场 + D3 线条动画 | `d3>=7` |
| 动效 | lottie-web（进球动效）+ Framer Motion | — |

**五个必做交互**（2017 冠军"工具打败报告"模式）：① 播放器 currentTime ↔ 图表双向联动；② 图层开关（轨迹/概率/识别框/字幕分层 toggle）；③ 可调参数重放（防守强度滑块→实时重算叠加与解说建议）；④ 高光定格放大镜悬停；⑤ Agent Copilot 回答卡片带时间戳、点击自动 seek+慢放。
**首屏性能**：MP4 progressive + **faststart（moov 前置）** + poster + `preload="metadata"`；HLS ABR 仅弱网备选；自动播放 `muted autoplay playsinline` + `play()` catch NotAllowedError + `navigator.getAutoplayPolicy`。

---

## 10. 吞吐与硬件口径

| 项 | 数值 | 出处 |
|---|---|---|
| 主链硬件 | 蛟龙 16 Pro（Ryzen 9 7940HX + RTX 4070 Laptop 8GB） | HANDOFF |
| YOLO11n@640 实测 | **62–65 FPS**（同型号同行评审 benchmark，ADAS 场景） | 【已核实】ScienceDirect 2025 |
| 分析目标 | 640@10Hz 主链 / **holdout 段逐帧** | v3.0 |
| 瓶颈定位 | **解码 + 标定逐帧更新 + 队列**，不是检测（检测只占 10–30ms/帧预算小头） | v3.0 复核 §4 |
| benchmark 观测重心 | **state age p50/p95 与队列行为**（DATA_CONTRACT §4 freshness 字段），**不是裸 mAP/FPS** | v3.0 复核 §4（写死） |
| TensorRT 约束 | engine 与 CUDA 版本/GPU 架构强绑定——**必须蛟龙本机导出本机用**，禁止拷贝 | v3.0 复核 §4 |
| CPU 降级 | RTMO-t ONNX + 4 worker：实测口径 1–4 分钟（48s=1440 帧），最坏 13 分钟（c7i.2xlarge 8vCPU） | 《风险映射》§5（修正早期"5-12 分钟"估算） |
| 现有离线追踪 | 2Hz 抽稀、17.8fps 处理速率（160 帧/9s） | 【本工作区实测】`_annot/work/tracks.jsonl` ——**不得冒充在线采样** |

## 11. 勘误表（已证伪结论，全目录禁止再引用）

| # | 已证伪/修正 | 事实 | 修正 |
|---|---|---|---|
| 1 | "Kuo Sloan 2016 挡拆识别" | 查无此文 | 挡拆=几何规则自研(0.7)+R(2+1)D pick 类(0.3) |
| 2 | "MediaConvert 可上传自定义字体" | 不支持 | ZH+HANS+StylePassthrough；品牌字体预烧 |
| 3 | "ORT INT8 动态量化加速 CPU" | 只作用 MatMul，对 YOLO 无效 | OpenVINO 静态量化/NNCF |
| 4 | "Keisler TCNNI / Where's the Playbook?" | 均查无此文 | 标定参考用 KaliCalib/TVCalib/PnLCalib |
| 5 | CPU 估算"5–12 分钟"（早期保守值） | 实测口径 1–4 分钟，最坏 13 分钟 | 按 §10 更新 |
| 6 | "AgentCore 需自建保活 ping" | V2 runtime P75≈2s | V2 + 页面加载即建 session |
| 7 | 命名勘误 | — | DeepSportLab→**DeepSportradar**；TrackLab=`TrackingLaboratory/tracklab`；"深度赛场"专题页 SPA 未收录、无需提前找 |

## 12. P0/P1/P2 总表与砍单顺序

| 级别 | 内容 |
|---|---|
| **P0（比赛日必在）** | YOLO11+ByteTrack、M0–M7 标定、身份八模块、四源事件投票、指标瀑布+置空、解说五段式、CosyVoice3/Polly 双 TTS、Remotion+OpenCV 双渲染、CDK 全栈、AgentCore 真实部署调用 |
| **P1（富余则上）** | Deep-EIoU 对比替换、R(2+1)D、TwelveLabs/Qwen3-VL 验证组件、Play Finder 相似回合检索（**第一王牌**，10/5–10/6）、号码真名映射 |
| **P2（冻结后再说）** | RTMPose、训练型投篮模型、Ghosting 影子防守（**第二王牌**，条件=D1–D4 全绿）、ball3d 物理弧线、QLoRA 文风、Neptune GraphRAG |
| **永不砍** | live 标识、有界队列、freshness、迟到丢弃、AgentCore 真实调用、质量置空、10 分钟 soak、3 次演练（v3.0 复核口径） |
| **砍单顺序** | 姿态 → 球 → 第三指标 → 动画 → 实名 → 知识库 |

## 13. P0 下载清单（赛前必须完成）

1. `Systran/faster-whisper-large-v3`（hf-mirror ~3GB）——本地缓存是空壳
2. `FunAudioLLM/Fun-CosyVoice3-0.5B-2512`（~3GB）
3. `koppolusameer/basketball-keypoint-detection-yolov8` 数据集（补 48 点索引→地标映射表）
4. SynergyReID 训练数据（git clone 即得）
5. 2015-16 SportVU（按需场次）
6. 中文字体 woff2（Remotion 本地打包）

镜像速查：HF→`hf-mirror.com`；ModelScope→`modelscope.cn`；GitHub→直连或 ghproxy。

## 14. 变更记录

| 日期 | 版本 | 变更 | 作者 |
|---|---|---|---|
| 2026-10-02 | v1.0 | 初版定稿：九层选型、版本锁定策略、勘误表、P0/P1/P2 切割 | 规划 agent |
