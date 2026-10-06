# system-model.evidence.md — 2026-10-06 架构模型证据表

> 配套：同目录 9 张 `.dot`/`.svg` 与 [architecture-issues.md](./architecture-issues.md)
> 快照 `HEAD f4274ee0`（2026-10-06 16:42）｜ 方式：只读审计 ｜ 置信：高=代码/配置直证 · 中=多路间接一致 · 低=命名推断 · 待复核=子代理报告未逐行复验

## 0. 取证分级（先说清哪些是我亲手验的）

| 级别 | 覆盖 | 说明 |
|---|---|---|
| **V（本人实跑/实读）** | `no_bypass_guard.py` 执行输出、`git ls-files`/`git status` 计数、`world_model/` 与 `agent/commentator/hero/` 目录清单、`StateRef/EntityRef/occurrence_id` 全库 grep、`ball_possession.py:115` 的 `possessor or last_holder`、`aws/cdk/app.py:18`+`aws-ci.yml:14`+`aws-deploy.yml:16,39` 的 region 行、`tools/cloud/cvat-compose.yml` 是否被跟踪、`docs/specs/` 全部行数、架构令与现状审计两份文档全文 | 可直接引用 |
| **R（子代理只读勘察）** | `cv/`、`agent/`、`knowledge_base/`、`tools/`、`aws/` 内部绝大多数 file:line 与阈值数字 | 锚点形式可信，**具体数值进答辩前建议二次核对**（下表标 `待复核`） |
| **D（文档声明）** | 方案/合同/ADR 的应然结构 | 是"要求"，不是"事实" |

## 1. 总体图 `overall-four-planes.dot`

| 元素 | sourceRefs | 置信 | 级 |
|---|---|---|---|
| 四平面划分（Truth/Intelligence/Experience/Delivery） | `docs/specs/2026-10-06-可实现技术栈与架构方案.md` §4（**工程版独有分类**，产品版无此四分法） | 高（但属 PROPOSED） | D |
| 唯一 FrameState writer 约束 | `docs/adr/0006-*`、`world_model/state_builder.py:42-132`、架构令 §2.3 | 高 | V/R |
| 事实上 5 个 writer | `attention_cone.py:57-63`、`graph_builder.py:75,87,112`、`ball_possession.py:114-119`、`space_control.py:67-73` | 高 | R |
| StateRef/EntityRef/occurrence_id 缺失 | 全库 grep 自有 py 仅 `tools/gold/extract_heldout_points.py` 命中（另 4 处为 `tools/venv_annot` 噪声） | 高 | V |
| `frame_id=int(t*100)` 违禁 | `world_model/state_builder.py:123` ⟷ `docs/WORLDSTATE_INTEGRATION_GAPS_AND_GATES.md` §2 | 高 | R/D |
| WindowRace / ResponseEnvelope / Director 零实现 | `ls counterfactual agents` → 不存在；架构令 §5/§6/§7 | 高 | V/D |
| hero/ claim 子系统存在但未接线 | `agent/commentator/hero/{templates,gatekeeper,withdraw,variants,duration}.py`；调用者仅 `examples/hero_demo.py` 与 `tests/test_hero.py` | 高 | V/R |
| 渲染旁路 | `cv/render/overlay.py:87,90`；guard 实跑 WARN 行 [2,90] | 高 | V |
| 语音未实现 | `agent/commentator/voice/bridge.py:27-31,37-46` | 高 | R |
| CDK 3 栈（6 栈为提案） | `aws/cdk/app.py:66-87` ⟷ 工程版 §5.5；`AGENTS.md` 裁定②"三栈增量演进" | 高 | R/D |
| worker 只烧 banner | `aws/pipeline-worker/worker.py:37-103`，import 仅 boto3/subprocess | 高 | R |
| CI 区域与 deploy 区域不一致 | `aws-ci.yml:14` vs `aws-deploy.yml:16,39` | 高 | V |
| 双层 RAG 运行时不可达 | `agent/commentator/tools/similar_plays.py:16-22` + 全库无 `/search` 服务端 | 高 | R |

## 2. 感知层 `module-cv.dot`（阈值多为 R 级）

| 组件 | 关键锚点 | 置信 |
|---|---|---|
| rtchain 管线 | `cv/rtchain/pipeline.py:63-149`、`sources/video_file.py:25-29,62-66`（唯一帧源=本地文件，`pacing=realtime` 只是 sleep） | 高(R) |
| 跟踪器参数 | `cv/rtchain/perception/tracker.py:19-45` conf=0.25 / iou=0.5 / imgsz=640 / bytetrack / device=cpu | 待复核(R) |
| 切镜 | `cv/rtchain/core/segments.py:18-20,82` ContentDetector 27、HSV corr<0.5、cooldown 0.5s | 待复核(R) |
| 新鲜度存储无消费者 | `cv/rtchain/core/state_store.py` snapshot 仅 `cv/tests/test_state_store.py:14-18` 调用 → 不变量 I-3 未被行使 | 高(R) |
| 标定阈值 | `cv/spatial/calibrator.py:32-37,84-99,109,118,125-134,176-206,216-238,241-272`（8/15px、MIN_POINTS_H=4、RANSAC_THRESH_FT=1.0、多尺度兜底、ECC 从未被调用、`self.usable` 无人读） | 待复核(R) |
| 时间线索引 | `cv/spatial/alignment.py:34,54,121` MAX_DT_S=0.5 / margin 6ft | 高(R) |
| 关键点表 | `cv/spatial/keypoint_map.py:62` 声称以 `schemas/court_keypoints.json` 为准，但该文件不存在（映射硬编码） | 高(R) |
| 事件投票 | `cv/events/fusion.py:19-21,26,61,73,84` W=.45/.55/.30、narrate 需 conf≥0.6 且 ≥2 源、硬证据 0.75、MATCH_WINDOW 3s；⛔ 无球源 | 高(R) |
| 比分牌 | `cv/events/scoreboard_source.py:11-13,23-26,43-45,98-119`（注释承诺的 official 回填从未接） | 高(R) |
| 身份聚类 | `cv/identity/team_assign.py:27-43,50,61,94-117` | 高(R) |
| 官方适配 | `cv/metrics/official_adapter.py:29-30,60-67,88-124,128-174`；唯一 import 者 `cv/tests/test_metrics_adapter.py:8` | 高(R) |
| 渲染层 | `cv/render/overlay.py:33-34,87,90,96-98,103-113,138-144,147-154,157-187,189-227,249-250,274,292,297-332,335-352,355,391,408-412` | 高(R) |
| 权重与遗留 | `_annot/runs/pose_finetune/weights/best.pt`（4 处硬编码）、`court_kpt.pt`、`court_v2.pt`/`ball_det` 权重无消费者；`_annot/{run_track,feature_pipeline,spatial/spatial_pipeline}.py` 重复实现 | 高(R/V) |

## 3. 世界模型 `module-world-model.dot`

| 元素 | 锚点 | 置信 |
|---|---|---|
| 链A 入口 | `world_model/pipeline_entry.py:31-45` ← `tools/make_demo.py:126-128` | 高(V/R) |
| 14 文件职责与 I/O | `world_model/*.py` 全量清单（`ls` 实测）+ 各文件 `--in/--out` 默认值 | 高(V) |
| 链B 靠文件名约定串 | 无任何程序化调用者；仅 `MAST-log.md`/`DISPATCH.md` 记录手工跑序 | 高(R) |
| `event_detector` 零消费者 | 全库 grep `event_candidates` 无项目内消费者 | 高(R) |
| `value.py` 被谁用 | `player_agent.py:15`、`gate6_preview.py:16`（裸 `from value import` 需调用方补 sys.path） | 高(R) |
| `fullgame_adapter` 只串到 builder | `fullgame_adapter.py:283-304,311-367,399-432`；未提交（`??`） | 高(V/R) |
| teacher sanitize | `teacher.py:125-132` 把 xfg 置 null（✅ 合规动作） | 高(R) |
| GATEREPORT 可复跑性 | 仅 BP-4b 可复跑并已确认；其余依赖 gitignore 的 `artifacts/*`；`GATEREPORT_T2.md:8` 陈述过期 | 高(V/R) |

## 4. 智能层缺口 `module-intelligence-gap.dot` / 约束层 `constraint-gates-vocabulary.dot`

| 元素 | 锚点 |
|---|---|
| WindowRace 输入/输出合同、五值 verdict、禁独立极值拼接 | 架构令 §5.1/§5.2/§5.3 |
| ResponseEnvelope 防守响应集合与配对规则 | 架构令 §6.1 |
| Director 三步（事实门→关键度→可讲清） | 架构令 §7.2 |
| 六类 metamorphic 撤回 | 架构令 §8 表 |
| 12 类 claim_type + 禁语 + 三模板 | `docs/specs/2026-10-06-C线claim词表与三verdict解说模板.md` L20-31、§3.1-3.4 |
| G0-G7 逐门证据与回退显示 | `docs/WORLDSTATE_INTEGRATION_GAPS_AND_GATES.md` §11.2 L259-266 |
| ADR 0001-0006 | `docs/adr/`（6 文件，**至今未入 git**） |

## 5. 解说层 `module-agent-narration.dot`

| 元素 | 锚点 | 置信 |
|---|---|---|
| 生产 LLM 链 | `agent/commentator/agent.py:18-32,35-44,62-70`、`settings.py:9-23`、`models.py:6-29` | 高(R) |
| 总线缓存陷阱 | `agent/commentator/tools/_bus.py:9-12,15-28` lru_cache 按路径 → 长驻不重读 | 高(R) |
| 数字守门在链外 | `tools/make_demo.py:56-81` 内联白名单，不用 `hero/gatekeeper.py` | 高(R) |
| 四工具 vs §9.2 六签名 0/6 | `agent/commentator/tools/*.py` ⟷ 工程版 §9.2；`tools/__init__.py:2` 的自述为假 | 高(R/D) |
| eval 只软打分 | `agent/eval/run_eval.py:15-31,41-56` + `rubric.md` 单条 veto | 高(R) |
| learning 不改代码 | `agent/learning/__init__.py:28-48,51-62`；夜间调度在 `.github/` 与 crontab 中均无 | 高(R/V) |
| runtime 契约 | `agent/commentator/runtime/http_server.py:98`（:8080 `/invocations` `/ping`） | 高(R) |
| 副本风险 | `diff -rq agent/commentator aws/agent-runtime/commentator` 仅多 `.keep` | 高(R) |

## 6. 知识与飞轮 `module-kb-flywheel.dot`

| 元素 | 锚点 | 置信 |
|---|---|---|
| 抓取源与落盘 | `knowledge_base/scripts/{fetch_espn,fetch_espn_pbp,fetch_nbacn,fetch_nba_rules,bili_up_pipeline,ingest_legacy_stats}.py` + `common.py:71` | 高(R) |
| 向量层参数 | `index_vector.py:13,86` CHUNK=700/OVERLAP=120、bge-m3、`query_demo.py:22-28` 暴力 cosine | 高(R) |
| 图层参数 | `index_lightrag.py:18,63,111,125` GRAPH_CAP=300、chunk_token=1100、GLM 抽实体 | 高(R) |
| 14,831 chunks / KG 2057 节点 | `knowledge_base/corpus_stats.json`、`kg/KG_STATS.md` | 待复核(R) |
| 标注器路由与鉴权 | `tools/fast_annotator.py:33-34,43-58,99-133,648-662,675,728,746,813` | 高(R) |
| 飞轮三段 | `tools/golden_{harvest,retrain,queue}.py` 关键行 26-30/85、10/45/48、16/23/78-87 | 高(R) |
| 上云 6 步 | `tools/run_batch.sh:7-8` 及步骤体 | 高(R) |
| vendored 规模 | 1,105 跟踪 vendored 文件 vs 693 自有 `tools/*.py` | 中（口径随提交漂移） |

## 7. 云交付 `module-aws-delivery.dot`

| 元素 | 锚点 | 置信 |
|---|---|---|
| 栈与区域解析 | `aws/cdk/app.py:18,24-34,38-46,60-64,66-87` | 高(V/R) |
| Backend 资源 | `aws/cdk/nbaws/backend_stack.py:60-66,69-96,108,130-302` | 高(R) |
| Frontend | `aws/cdk/nbaws/frontend_stack.py:39-129` | 高(R) |
| Agent 栈 | `aws/cdk/nbaws/agent_stack.py:39-85,173-196,201-241`；`roles.py:28-32,69-73,102` | 高(R) |
| 镜像保护 | `aws/cdk/nbaws/infra.py:30-49,70-74` | 高(R) |
| worker 行为 | `aws/pipeline-worker/worker.py:13-23,28,37-52,54-71,79-88,96-103`、`Dockerfile:14-17` | 高(R) |
| Lambda | `aws/api-lambdas/{submit,status,chat,finalize,raw_event,contracts}.py` 关键行 51-58/60-91、11-27、42-61、22-53、5-23 | 高(R) |
| Runtime SDK 与降级 | `aws/agent-runtime/commentator/runtime/http_server.py:27,37-46,62-64,85-95` | 高(R) |
| 前端 | `aws/web/index.html:74,79-81,88,94-101,103-109,111-116,128,141-149` | 高(R) |
| CI/CD | `.github/workflows/aws-ci.yml:3-20,43-59`、`aws-deploy.yml:3-9,15-20,38-39,72-79,86`、`aws/github-oidc-role.template.yaml:88-91`、`aws/cdk/cdk.json:2,40-42` | 高(V/R) |
| CI 校验范围 | `aws/tests/{test_job_contracts,test_static_contracts}.py:13-33/9-35`、`aws/scripts/validate_templates.py:30-151`、`validate_workflows.py:24-43` | 高(R) |

## 8. 结构性统计（V 级）

| 指标 | 数值 | 备注 |
|---|---|---|
| 跟踪文件 | 30,725（10-06）vs 19,546（10-05 21:05） | 一天内 +57%，多为批次语料 |
| 自有 py | cv 42 · world_model 14 · agent 44 · knowledge_base 76 · tools 113 · skills 20 · aws 51 · _annot 6 · schemas 1 | 排除 venv/cdk.out/vendored |
| vendored py | 616（`tools/ext`、`mmpose-main`、`cvat-develop`、`supervisely-master`、`rag-frameworks`、`NBA-Data*`、`viz_ref`、`aws-nba-hackathon`） | 无入边，只读参考 |
| `docs/specs` | 10 份 / 2,529 行 | 架构令 653、工程版 718、现状审计 239、核验 237、黄金切片 274 |
| 渲染 | 9 张 DOT 全部 `dot -Tcanon`+`-Tsvg` exit 0、0 告警；长宽比 0.8–2.5 | Graphviz 16.1.0 |

## 9. 本证据表的已知不足

1. **R 级锚点未逐行复验**：`cv/`、`agent/`、`aws/`、`knowledge_base/` 的多数 file:line 来自只读子代理，数值（阈值、行数、mAP）进答辩材料前建议按 §2-§7 抽查复跑。
2. **无运行证据**：未跑 pytest / synth / 推理 / invoke，故所有"Gate 通过"类判断缺席，只给"存在/接入"两级。
3. **无结构化 sourceRefs 文件**：图内证据写在节点标签里；若要进 CI 溯源门，需要一份与图同 ID 的 `nodes.json`（建议但未建，需你点头）。
4. **移动靶**：并发会话在持续提交，本文所有绝对数字都是 16:42 快照的瞬时值。
