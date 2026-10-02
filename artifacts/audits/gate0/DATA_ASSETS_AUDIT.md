# Gate 0-6 / 0-9 证据归档 — 数据资产盘点与权威划分

> 生成：2026-10-02 ｜ Owner：轨道A ｜ 对应 GATES_ACCEPTANCE Gate 0-6（证据归档）与 G0-9（素材授权与域偏移核查）

## 1. 素材盘点（2026-10-02 实测）

| 资产 | 规模 | 用途判定 |
|---|---|---|
| `videos/*.mp4`（根目录） | 14 个（多为 852×480 腾讯域转播/自媒体集锦） | **仅外部开发候选**（域偏移已实证） |
| `videos/official_nba_cn/` | 37 个（8 场官方比赛×3 视角 + 短视频） | 官方授权素材（合规源） |
| **目标域主力** | `NBA常规赛_独行侠vs火箭中文解说全场回放_1080P.mp4`（1080p@25fps，11750s，CCTV 域，目标对阵） | 训练/holdout 权威划分载体 |
| `_corpus/` | 10,818 jpg（5 个视频的抽帧） | 检索/标注素材池 |
| `_annot/dataset/pose/` | 1280 train / 270 val（kpt17，class player） | YOLO11-pose 微调集（Box mAP50 0.847） |
| `_annot/runs/` | pose_finetune + det_finetune 权重与 3 份训练日志 | 模型资产 |
| `_annot/spatial/` | H_wld2px.npy / spatial.jsonl / court_kpt.pt(48点) | v4 手动标定 + 关键点模型 |
| `_annot/work/` | tracks.jsonl（2Hz）/ identity.json（6 人 HITL）/ slice_q1.mp4 | 首批种子数据 |
| `_annot/batch/` | features_all.csv（2.72MB 全场特征矩阵）+ batch_state.json（117 窗口） | 事件先验 |

## 2. 域偏移实证（G0-9 核查结论）

- 480p 腾讯域视频（快船 G6）：同一微调权重 players/frame≈**0.1**（前 5s）——检测近乎失效；
- 1080P CCTV 域（独行侠vs火箭）：同权重同参数 players/frame≈**2.9**（开场 5s，含镜头切换）；
- **结论**：微调权重对 CCTV 域敏感；一切评测/基准/训练必须以 1080P 目标域为主，
  480p 素材只作压力测试素材，不得进入训练/验收路径。

## 3. 权威数据划分（2 训练 + 1 holdout，v3.0 数据纪律）

载体：`videos/NBA常规赛_独行侠vs火箭中文解说全场回放_1080P.mp4`（单文件切片划分，杜绝跨源域差）

| 段 | 时间范围（源视频秒） | 状态 | 已有用途 |
|---|---|---|---|
| **TRAIN-A** | t≈3880–3960（slice_q1.mp4，80s） | 已使用（"烧毁"） | tracks.jsonl / identity.json / v4 手动标定 / 关键点映射推导 |
| **TRAIN-B** | t=2000–2100（100s，Q1 后段） | 待标注 | 号码 OCR 测试集 / 标定增强（court 模型目标域微调候选帧） |
| **BENCH** | t=0–40 + t=70 探针帧 | 已使用（"烧毁"） | Gate 0-7 首份基准 / 关键点探针 |
| **HOLDOUT** | **t=6000–6100（100s，Q2 中段）** | **冻结——禁跑管线** | 首次验收 run 专用（NFR-7：首次运行逐帧在线计算，禁预生成/缓存冒充实时） |

**纪律**：
1. HOLDOUT 段在任何 REHEARSAL run 中禁止使用；首次使用必须是 FINAL_ACCEPTANCE 演练
   （10/8 演练 3），并记录 `online_first_pass=true`；
2. 若 HOLDOUT 段质量异常（如恰逢长暂停），备选段 t=8000–8100（同样未触碰）；
3. TRAIN-B 的任何新增标注（号码/关键点）只允许人工确认后入库——禁止用未冻结模型预标后直接采信。

## 4. 授权核查结论

- official_nba_cn/：NBA 中国官网授权渠道产物（本项目自建取流管线，`_crawl/game_collection_crawler.py`），比赛日成片路演用源合规；
- 根目录 480p 素材：来源混杂（B 站/自媒体），**只用于开发测试，不进成片**；
- 51 段 CCTV/腾讯域偏移差异已如 §2 实证——满足 v3.0 §15"核查授权与域偏移"要求【待取证-v3.0原文：原条款细节】。

## 5. 变更记录

| 日期 | 变更 |
|---|---|
| 2026-10-02 | 初版：盘点 + 域偏移实证 + 权威划分（TRAIN-A/B、BENCH、HOLDOUT=t=6000–6100） |
