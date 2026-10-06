# system-model.evidence.md — 架构模型证据索引

> 生成 2026-10-05 20:21 ｜ **21:05 按 `HEAD 3a13bb57` 复核并修正 §1/§5**（建模期间 ZCode 会话连续提交，仓库是移动靶：跟踪文件数在 3 分钟内从 19,534 变为 19,546）
> 时效校验全过程与逐条锚点复验：[architecture-health-report.md](./architecture-health-report.md)
> 口径：**当前态**（含已登记的缺口与旁路），不含建议方案；目标态节点一律标 `Target`
> 置信度定义：高=代码/配置/契约直证 · 中=多路间接证据一致 · 低=仅命名或目录推断 · 未知=待查
> 渲染：Graphviz **16.1.0**（winget 安装，安装程序哈希已校验）已就位，4 张 DOT 均经 `-Tcanon` 解析并出 SVG/PNG，`exit 0`；Structurizr 仍无本地 CLI，DSL 未做机器解析校验

## 1. 规模与构成（`git ls-files` 实测 @21:05）

| 指标 | 数值 | 说明 |
|---|---|---|
| 跟踪文件总数 | 19,546 | `knowledge_base/` 12,127 + `tools/` 7,050 ≈ 98%；主体是**语料 + 文档 + 标注数据**，不是微服务栈 |
| `.md` 7,799 / `.json`+`.jsonl` 5,906 | — | 文档与数据体量远超代码 |
| `.py` 总数 | 879 | 剔除 vendored 第三方后 **263**（616 个属 `tools/ext`、`mmpose-main`、`cvat-develop`、`supervisely-master`、`rag-frameworks`、`NBA-Data-*`、`aws-nba-hackathon`，无入边，只读参考） |
| 自有代码分布（263） | knowledge_base/scripts 71 · tools 61 · cv 42 · agent 33 · **aws 24** · skills 20 · **world_model 7** · tests 1 · schemas 1 | 感知+数据+解说三段结构；aws/world_model 为 21:01 后新入库 |
| `.gitattributes` | 不存在；`filter.lfs.*` 已配置 | 大文件靠 `.gitignore` 口径排除（`*.pt`/`*.npy`/`videos/`/`_annot/`/`artifacts/*`），LFS 实际未参与 |

## 2. 节点证据

| 节点 | 证据（sourceRefs） | 置信 |
|---|---|---|
| 感知层 `cv/` | `cv/rtchain/pipeline.py`（producer+consume 循环）、`cv/rtchain/perception/tracker.py`（YOLO11-pose+`bytetrack.yaml`）、`cv/spatial/calibrator.py`（48 点→RANSAC 单应，ECC 分支注释为"已实测停用"）、`cv/events/fusion.py:64-86`（多源投票出 `events.json`）、`cv/render/overlay.py:417`（CLI） | 高 |
| 世界模型层 `world_model/` | `world_model/schema.py:100-111`（pydantic `FrameState`）、`state_builder.py:37-102`（唯一 writer）、`docs/adr/0006-state_builder是FrameState唯一writer.md` | 高（存在）/ 明确**非"接入"** |
| Teacher 通道 | `world_model/teacher.py:106-109`（百炼 OpenAI 兼容 `/chat/completions`，`qwen3.8-max`）、`AGENTS.md` §四·五-7 | 高 |
| 解说内核 `agent/` | `agent/commentator/agent.py`、`models.py:8-26`（OpenAI 兼容快车道）、`runtime/cli.py:61`、`runtime/http_server.py:98`（:8080 `/invocations`）、`tools/_bus.py:15-27`、`voice/tts_fallback.py:13`（Polly）、`voice/bridge.py`（Nova Sonic 仅 `NotImplementedError`+`MockBridge`） | 高（文本/字幕链）/ 语音=接口占位 |
| 知识库构建 `knowledge_base/scripts` | `index_vector.py`（bge-m3 1024 维、chunk 700/overlap 120、`vectors.npy` 暴力 cosine）、`index_lightrag.py`（LightRAG 图层，glm-4-flash 抽实体）、`build_kg.py`→`kg/`、`fetch_espn.py`/`fetch_nbacn.py`/`fetch_espn_pbp.py` | 高 |
| 双层 RAG 的"两层" | L1 全量向量 `vectors.npy`(85,730×1024)+`chunks.jsonl`；L2 LightRAG 图 `lightrag_data/`（13 个 NanoVectorDB/GraphML，gitignore）；另有独立 `aws_kb/`（14,660 块） | 高（定义明确，见 `knowledge_base/scripts`） |
| 云端标注器 | `tools/fast_annotator.py:813`（`ThreadingHTTPServer 0.0.0.0:8127`，非 Flask）、`/img` 302→OSS 预签名、`/cvlogin`→`buge…:8443/api/auth/login` | 高 |
| CVAT 平台 | `tools/cloud/cvat-compose.yml`（`cvat/server:v2.77.0`，`command: init run server nginx`，OPA :8181，Postgres16、kvrocks、redis）、`tools/cloud/cvat-caddy.snippet` | 高 |
| 数据飞轮 | `tools/golden_harvest.py`→`golden_retrain.py`→`golden_queue.py --deploy`；`tools/run_batch.sh`（6 步上云）；`tools/cloud/FTV4_RUNBOOK.md` | 高 |
| 编排器 | `tools/make_demo.py:104/114/122`（subprocess 调 `cv/scripts/*`）、`:44-48`（调 agent） | 高 |
| AWS 交付栈 | `aws/cdk/nbaws/{frontend,backend,agent}_stack.py`、`aws/api-lambdas/*.py`、`aws/pipeline-worker/worker.py:54`、`aws/agent-runtime/commentator/runtime/http_server.py`（45 个 py） | 高（代码存在）/ 状态=**未入库、未部署** |
| 反事实引擎 | `find` 无 `counterfactual/` 目录；`CONTEXT.md` "反事实…当前仓库零实现"；`docs/adr/0004` 规则算数口径 | 高（缺失本身已证实） |
| `agents/player/` | 目录不存在；实际实现落在 `world_model/player_agent.py` | 高（地图 §8 落地结构已偏移） |

## 3. 关键边证据

| 边 | 机制 | sourceRefs | 置信 |
|---|---|---|---|
| 视频 → 感知 | 文件读帧 | `cv/rtchain/sources/video_file.py` | 高 |
| 感知 → `tracks.jsonl`/`events.json` | 写 JSONL/JSON | `cv/rtchain/writers/jsonl_writer.py`、`cv/scripts/detect_events.py:42` | 高 |
| `tracks`+`events`+`team_map` → WorldState | 读文件→写 `worldstate*.jsonl` | `world_model/state_builder.py:37-102`、`ball_possession.py:24` | 高 |
| WorldState → 渲染/解说 | **不存在**（旁路） | `tools/make_demo.py`→`cv/render/overlay.py:87`（直读 tracks/events）、`docs/WORLDSTATE_INTEGRATION_GAPS_AND_GATES.md` §1 | 高（旁路本身已证实） |
| `events.json` → 解说 | 转 `narr_fixture.json` 灌总线 | `agent/eval/make_fixture_from_run.py:29`、`agent/commentator/tools/_bus.py` | 高 |
| 解说 → GLM/DeepSeek | HTTPS OpenAI 兼容 | `agent/commentator/models.py:8-26`、`agent/commentator/settings.py` | 高 |
| 解说 → 知识库检索 | HTTP `KB_API_URL/search`，**仓库内无该服务端** | `agent/commentator/tools/similar_plays.py:18-21`、`settings.py:20`（默认 `""`）、`docs/champion_gap_analysis/2026-10-05/02-*.md:63` | 高（断链已证实） |
| 感知 → 官方指标 | `api.nba.cn/…/inside/` | `cv/metrics/official_adapter.py:76-78`；调用方仅 `cv/tests/test_metrics_adapter.py` | 高（生产未接） |
| 标注器 ↔ OSS / CVAT | 302 预签名；`/cvlogin` cookie 播种 | `tools/fast_annotator.py`、`Handoff+对话记录.md:122/161` | 高 |
| 飞轮 → 标注器 / 权重 / 云端 | GET `/api/labels`、scp、`ossutil` | `tools/golden_*.py`、`tools/run_batch.sh` | 高 |
| 本机 → AutoDL | paramiko SSH + tmux | `tools/court_v2/_remote.py`、`tools/deploy/autodl/scripts/*` | 高 |
| Hermes → AutoDL | 30min cron 巡检 + 微信 | `tools/deploy/autodl/scripts/monitor_hermes.sh`、`agent/supervisor/supervisor.py` | 高 |
| 本系统 → AWS | 部署/迁移 | `agent/ARCHITECTURE.md` §6 对齐矩阵、`.github/workflows/aws-deploy.yml`（**未入库**） | 中（设计意图明确，运行证据缺失） |

## 4. 契约声明 vs 现实（本模型最值得复核的四处）

1. **两个"唯一事实源"并存**：`docs/DATA_CONTRACT.md:4` 称 Annotation JSON 总线为全系统 SSOT；`AGENTS.md` 与 `docs/CHAMPION_ROADMAP.md` §6 纪律 1 称 WorldState 为唯一事实源。代码里二者都成立一半（总线由 fixture 灌入、WorldState 无生产消费者）。
2. **`events` / `worldstate` 无 JSON Schema**：只有 `schemas/frame_record.schema.json` 与 `schemas/annotation.schema.json`；`schemas/validate.py` 未接入任何生产链（`cv/scripts/run_pipeline.py` 无校验调用）。
3. **单位冲突**：`world_model/schema.py:27,74` 用英尺 `court_xy`，`docs/DATA_CONTRACT.md` §4 用米制 `court`；`CONTEXT.md` 已把它登记为集成根因之一（`court_m_fullcourt` 为 PROPOSED，schema SHA `AE323B…`，未进生产）。
4. **数据字段有形状、机制未证实**：742 帧 run 中 `court_xy` 填充 0/4468、官方指标 742/742=`none`、ball source 全为 `orange_blob` 候选、149 帧球点空但 possessor 非空、248 帧 possessor 不在该帧球员列表（`docs/WORLDSTATE_INTEGRATION_GAPS_AND_GATES.md` §1.1）。这些是**字段存在**证据，不证明写入/判定机制可用。

## 5. 当前文件 vs GitHub 仓库（21:05 复核，`HEAD 3a13bb57`）

**已随 21:01 推送入库**（我 20:21 快照曾判为缺失，现已修正）：`world_model/` 全部 7 个 py、`CONTEXT.md`、`aws/` 38 个文件（CDK 三栈 + api-lambdas + tool-lambdas + pipeline-worker + tests + scripts）、`skills/` 27、`agent/supervisor/` 6、`tools/mm/` 42、`docs/` 61；`tools/court_v2/datasets/` 的 694 个删除也已落库（工作树现仅 59 `??` / 6 `M`）。

**仍未入库（只在本地，clone 者看不到）**：

| 内容 | 证据 | 影响 |
|---|---|---|
| `.github/workflows/aws-ci.yml`、`aws-deploy.yml` | 磁盘存在（17:19/17:22），`git ls-files .github`=0，且 `.gitignore` 未覆盖 | OIDC 部署链与 CI 门**纯漏提交** |
| `aws/agent-runtime/commentator/**` 21 个 py | `aws/` 磁盘 45 py vs 跟踪 24 py | AgentCore Runtime 的**应用载荷**缺失，只剩壳（栈/Lambda/worker） |
| `docs/adr/`（ADR-0001…0006）、`docs/specs/`、`docs/champion_gap_analysis/` | `git ls-files` 均为 0 | 本模型引用的 ADR-0002/0004/0005/0006 在 GitHub 上不存在；不可逆决策无外部载体 |
| `docs/WORLDSTATE_INTEGRATION_GAPS_AND_GATES.md` | `??` | `AGENTS.md` 点名的 WorldState 必读接口合同未发布 |
| `bailian_models.json`、本目录 `docs/architecture/` | `??` | 模型清单与架构资产未入库 |
| `knowledge_base/processed/bili_tactics/*` 等批次语料 | `??` | 数据增量，属可再生/分批提交范畴，非架构风险 |

## 6. 未知 / 待验证任务

| # | 待查 | 验证方法 |
|---|---|---|
| U1 | CV 侧与 Agent 侧是否共用同一时间轴（`meta.time_map` 由谁写） | 检查 `overlay.py` 定格插入后是否回写 `meta.time_map`；当前只见读未见写 |
| U2 | 比赛日 10/10 抽签视频如何进入管线（换视频即可跑的边界） | 跟踪 `run_batch.sh` 的 `<b>` 参数化程度 + `videos/` 路径是否硬编码 |
| U3 | `court_v2.pt` 与 `cv/` 的实际接入口 | 现在只被 `tools/court_v2` 消费，`cv/scripts/detect_events.py:39` 仍指 `court_kpt.pt` |
| U4 | `tools/` 内 616 个 vendored py 是否需要架构声明（参考库 vs 依赖） | 无 import 入边即应显式标"只读参考"，避免误读为依赖 |
| U5 | AWS 栈真实部署状态（账号 405496568869，region 口径 `ap-southeast-1` vs `us-east-2` 不一致） | 需云端证据；本仓库无 runtime 观测 |
| U6 | 双渲染器（OpenCV vs Remotion）契约同源是否成立 | `DATA_CONTRACT` §0 派生规则 1 声明，仓库内未见 Remotion 实现 |
