# system-model.summary.md — 球场之声（NBA-AWS-CV-Agent）技术架构现状

> 路由：**`system-modeler`（场景）+ `c4model` + `graphviz`（格式基础）**
> 视角：L1 系统上下文 + L2 容器/模块 + 数据血缘 + 运行时放置 ｜ 状态：**当前态**，目标态单独标注
> 快照：初建 `HEAD 3c2c2d8d` @20:12 ｜ **已按 `HEAD 3a13bb57` @21:05 复核并修正 §5/§7**（ZCode 会话期间连续提交，绝对数字属瞬时值）｜ 证据全表：[system-model.evidence.md](./system-model.evidence.md) ｜ 时效校验：[architecture-health-report.md](./architecture-health-report.md)

## 0. 一句话架构

这不是一套 Web 微服务，而是 **一条"把 48 秒转播视频压成可信逐帧状态，再在状态上做解释与呈现"的离线-在线混合管线**，
外加 **一个人肉标注驱动的模型迭代飞轮** 和 **一套尚未部署上云的 AWS AgentCore 交付壳**。
全部自有代码 263 个 `.py`，仓库其余九成是语料、文档与标注数据。

**大模型不负责看懂像素**——CV 先出结构化状态，Agent 在状态上决策，Qwen/GLM 只做语义解释（`docs/CHAMPION_ROADMAP.md` §1）。
这条立场决定了分层：感知层可复现、世界模型层可校验、解释层可降级。

## 1. 阅读顺序（先看哪张图回答哪个问题）

| 你的问题 | 看这个文件 | 格式视图 |
|---|---|---|
| 系统边界在哪、谁在用、依赖哪些外部服务？ | `system-model.structurizr.dsl` → `context` 视图 | Qoder 的 Structurizr DSL 视图 |
| 仓库里有哪些可运行单元与数据仓？ | 同上 → `containers` 视图 | 同上 |
| 这些模块**实际**是怎么连起来的？ | `module-map.dot` | Qoder 的 DOT 视图 |
| 一帧状态怎么流到成片与解说？ | `data-lineage.dot` | 同上 |
| 模型怎么变强、人在哪一环？ | `data-flywheel.dot` | 同上 |
| 跑在哪些机器上、走什么端口？ | `runtime-topology.dot` | 同上 |

小图够用就不用大图：给人讲架构从 `context` + `data-flywheel` 开始；要改代码从 `module-map` 开始。

## 2. 分层与边界（现状）

```
输入   videos/*.mp4（gitignore，只在本机）      外部数据  ESPN / api.nba.cn
  ↓
感知   cv/  rtchain(YOLO11-pose+ByteTrack) · spatial(48点→RANSAC单应) · events(pose+比分牌+音轨+VLM 多源投票) · identity(HSV三聚类) · render(overlay 九层)
  ↓        产物: tracks.jsonl · events.json · team_map.json · alignment timeline
世界模型 world_model/  schema(FrameState) → state_builder(唯一 writer) → cone/graph/ball → teacher(qwen3.8-max)
  ↓        产物: worldstate*.jsonl —— 但**无生产消费者**
解释   agent/commentator  内核循环 + 四工具(只读总线) + 人格/风格 + voice + eval + supervisor
  ↓        产物: narration.json → 数字守门 → narration_guarded.json
呈现   cv/render/overlay.py → 成片 mp4（定格/箭头/注意力锥/字幕）+ Polly TTS 兜底
旁挂   knowledge_base/scripts(双层 RAG 离线构建) · tools/fast_annotator(云端标注器) · CVAT 平台 · tools/golden_*(飞轮) · skills/6 包
```

**层间没有一条 import**：所有跨层连接靠三种机制——`sys.path.insert` + `subprocess` + **共享 JSON 文件**。
这在架构上是有意取舍（每层可独立降级、可单文件重跑），代价是**契约只能靠文档维持**（`docs/DATA_CONTRACT.md`、`docs/WORLD_STATE_SCHEMA.md`），没有校验器兜底。

## 3. 三条最重要的关系

1. **总线是实际接口，WorldState 是宣称接口**。解说侧通过 `agent/eval/make_fixture_from_run.py`（`events.json`→`narr_fixture.json`）拿到事实，渲染侧直读 `tracks.jsonl`/`events.json`。WorldState 五步写链（state_builder→cone→graph→ball→teacher）在磁盘上成立，但没有任何展示/解说路径消费它——这正是 `CONTEXT.md` 用来自检的例证："**存在 ≠ 接入 ≠ Gate 通过**"。
2. **飞轮是本系统真正的进化器官**。`labels.json →(golden_harvest)→ golden_data →(golden_retrain，FTv3 暖启动)→ FTv4 best.pt →(golden_queue)→ queue.json ⚡→ 标注器 → 人审`，闭合回感知层。它受制于两条硬纪律：**基准独立性**（同一家模型不得同时充当小金标预标 + 画面标注 + Teacher 复核 + Student 蒸馏源，ADR-0005）与**质量顺序铁律**（人审 > 模型预标 > 检测器原始输出）。
3. **RAG 是离线资产，不是运行时依赖**。双层=① 全量向量层（bge-m3，85,730×1024 `vectors.npy`，暴力 cosine）② LightRAG 图层（`lightrag_data/`）。解说侧唯一的调用点 `similar_plays.py` 打的是 `KB_API_URL/search`，而**仓库内没有任何服务实现该端点**，于是静默降级到本地 fixture。"接上 KB" 是一个待办架构动作，不是一个已完成的事实。

## 4. 现状 vs 目标态（勿混读）

| 主题 | 现状（有代码/配置证据） | 目标态（设计文档声明） |
|---|---|---|
| 世界模型 | 7 个文件存在，2 个入 GitHub | WorldState = 唯一事实源，全系统消费（地图纪律 1） |
| 反事实引擎 | **计算引擎 0 实现**（`counterfactual/` 目录不存在），但教师标注 schema 已预留 `alternatives[].option/probability` 与 `counterfactual` 字段（`skills/pro-annotate/scripts/pro_common.py:63`） | 冠军核心：A/B/C 备选 + DecisionValue + CreationValue |
| Player Agent | `world_model/player_agent.py`（局部观测+规则策略） | 10× 轻量 Agent，严禁喂全局真值；`agents/player/` 结构未落地 |
| 语音 | `tts_fallback`(Polly) 可用；`bridge.py` = `NotImplementedError` + MockBridge | Nova Sonic 双向流 + barge-in 全双工 |
| 承载 | 本机 Windows + 云服务器 Docker + AutoDL + Hermes | AWS AgentCore Runtime/Gateway/Memory + CDK 三栈（synth 全绿，未部署） |
| KB 检索 | 离线语料 + 本地 fixture 兜底 | Bedrock KB / S3 Vectors 或自建 KB API |

## 5. "当前文件" 与 "GitHub 仓库" 的差（21:05 按 `HEAD 3a13bb57` 复核）

ZCode 会话在建模期间连续提交，**我 20:21 判定的多数缺口已修复**：`world_model/` 7 个文件、`CONTEXT.md`、`aws/` 的 CDK 三栈+Lambdas+worker（38 文件）、`skills/`、`agent/supervisor/`、`tools/mm/`、`docs/` 61 项均已入库，工作树已收敛到 59 `??` / 6 `M`。

**仍然只在本地、GitHub 上看不到的东西**（按交付风险排序）：

1. `.github/workflows/aws-ci.yml` + `aws-deploy.yml` —— 磁盘有、`.gitignore` 没排除、`git ls-files .github`=0，**纯漏提交**。OIDC 部署链与 CI 门对评审不可见。
2. `aws/agent-runtime/commentator/**` 共 21 个 py —— `aws/` 磁盘 45 py / 入库 24 py。AgentCore Runtime 的**应用载荷**缺失，仓库里只剩壳。
3. `docs/adr/`（ADR-0001…0006）、`docs/specs/`、`docs/champion_gap_analysis/`、`docs/WORLDSTATE_INTEGRATION_GAPS_AND_GATES.md` —— 全部 0 跟踪。**本模型引用的 ADR 与 WorldState 接口合同在 GitHub 上不存在**，不可逆决策失去外部载体（`AGENTS.md` §五-6 要求上浮的正是这批文件）。
4. 大资产按设计排除：`videos/`、`_annot/`（含全部 `.pt` 权重）、`*.npy`、`artifacts/*`、`knowledge_base/{raw,models,lightrag_data}`。

结论修正：**管线主干已可 clone 读到，但"clone 即能跑"仍不成立**——缺权重、缺视频、缺 AWS 运行时载荷、缺 CI 定义、缺 ADR/接口合同。前三项是体积取舍，后两项是提交遗漏，成本几乎为零。

## 6. 已知的结构性张力（4 处，会在改代码时咬人）

1. 两个"唯一事实源"声明并存（总线 vs WorldState），且都没校验器。
2. 单位同名不同义：`court_xy`(英尺) 与 `court`(米) —— `CONTEXT.md` 已提议 `court_m_fullcourt` 但标 PROPOSED 未进生产。
3. `events.json` / `worldstate.jsonl` 无 JSON Schema，字段演化只靠约定；`schemas/validate.py` 未接入任何生产调用点。
4. 重复管线并存：`_annot/run_track.py`+`feature_pipeline.py`+`spatial/spatial_pipeline.py` 与 `cv/rtchain` 参数同源（`cv/README.md:55-57` 自认沿用 conf=0.25/iou=0.5/bytetrack）；`tools/` 内 616 个 vendored py 无入边，容易被误读成依赖。

## 7. 交付物与再生成

```
docs/architecture/2026-10-05/
  system-model.structurizr.dsl   # C4 语义源（context + containers 两个视图）— 事实源
  module-map.dot / .svg / .png   # 跨层真实耦合（含断链/旁路/缺失物）
  data-lineage.dot / .svg / .png # 数据血缘 + 742 帧实测质量注记
  data-flywheel.dot / .svg / .png# 黄金链路闭环 + 第二条飞轮 + 四条纪律
  runtime-topology.dot/.svg/.png # 四台机器 + OSS +（目标态）AWS 放置
  system-model.evidence.md       # 节点/边 sourceRefs、置信、未入库差异、U1-U6 待验证
  architecture-health-report.md  # 21:05 时效复核：7 个锚点复验、渲染校验、被推翻结论清单
  system-model.summary.md        # 本文件
```

Graphviz **16.1.0** 已装（winget，安装程序哈希已验证）。四张 DOT 全部经 `dot -Tcanon` 解析通过并出图（`exit 0`，`runtime-topology` 首轮 `shape=cloud` 告警已修）；中文经 PNG 目视确认无缺字。再生成：

```bash
DOT="/c/Program Files/Graphviz/bin/dot.exe"
cd "docs/architecture/2026-10-05"
for f in module-map data-lineage data-flywheel runtime-topology; do
  "$DOT" -Tcanon "$f.dot" >/dev/null && "$DOT" -Tsvg "$f.dot" -o "$f.svg" \
    && "$DOT" -Tpng -Gdpi=110 "$f.dot" -o "$f.png"
done
```

Structurizr 侧仍无本地 CLI（无 Java/CLI 校验器），`.structurizr.dsl` 只做了引号与括号平衡检查，**未做机器解析验证**；需要可视化时优先看 DOT 产物，DSL 作语义源保留。

## 8. 想继续深挖，走这些路由

| 下一个问题 | 技能 |
|---|---|
| 黄金回合 20 步冠军画面的调用/数据流逐步核验 | `flow-visualizer` |
| 改 `world_model/schema.py` 会波及谁（爆炸半径） | `dependency-impact-analyzer` |
| 比赛日四模式降级与部署时序核验 | `deployment-topology-analyzer` |
| 架构风险/质量属性与修复优先级（§6 四条张力的处置） | `risk-quality-reviewer` |
| P1 四件套（Graph/Agent/反事实/Student）落地顺序 | `evolution-planner` |
| 给评委/投资人讲这张架构 | `architecture-communicator` |
