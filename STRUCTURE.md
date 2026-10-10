# 仓库结构地图（STRUCTURE.md）

> 给人与 AI 的快速扫描层：每个顶层目录一行——是什么 / 状态 / 去向。
> 生成于 2026-10-09（决赛前夜版）；物理重组方案见 `docs/specs/2026-10-09-仓库目录重组方案.md`（决赛后执行）。
> 机器可读认知层（文件级 Entry/Tag/F/R/A/S）由 AOCI 维护：`.aoci/` + `aoci.txt`，365 Entry 覆盖产品链。

## 🏀 产品链（赛题四环节——评审优先看这 11 个）

| 目录 | 环节 | 是什么 |
|---|---|---|
| `cv/` | input+analyze | 感知链与事件融合：rtchain(rt 链)/events(三选二融合)/identity(L3 身份)/spatial(球场投影)/render |
| `world_model/` | analyze | 唯一 writer 世界模型：state_builder(唯一写入者)/player_agent(有限感知球员 Agent)/attention_cone/gaussian_control/space_control/value/window_race |
| `basketjev/` | analyze | 自研决策模型 BasketJEV（acc 91.4%，T0-2s 感知→概率决策） |
| `viz_pack/` | visualize | 可视化包构建器："计划即合同"——同一渲染计划→成片+网页 viewer+字幕 |
| `tools/broadcast_graphics/` | visualize | FFmpeg 广播图形引擎（证据绑定 native 渲染器，201 合同测试） |
| `agent/` | narrate | 解说 Agent（commentator/personality/MCP 工具层）+ 项目指挥看板（DISPATCH/REPORT_BOARD/MAST-log） |
| `narration/` | narrate | 解说计划编排（commentary_plan） |
| `knowledge_base/` | narrate | 双层 RAG：语料 7536 篇/向量 84k/LightRAG 图/kg 实体图/技战术术语表(kg/tactics_glossary.*，166 条中英对照) |
| `aws/` | 交付 | CDK 三栈+api-lambdas+pipeline-worker+agent-runtime+web(作品页) |
| `schemas/` | 契约 | JSON Schema 合同（tactical_board 等） |
| `visual_spec/` | 契约 | T4-T6 可视化规范层 |

## ✅ 质量与测试

| 目录 | 是什么 |
|---|---|
| `tests/` | 主测试面（四环境共绿：本地/CI/venv/干净树） |
| `quality/` | 质量策略（mutation 目标/features/policy） |
| `counterfactual/` | 反事实与 WindowRace 包络（window_race.py） |
| `claims/` | Claim 图（claim_graph：证据→结论可撤回链） |
| `publish/` | RunBundle 组装+S3 current pointer 条件发布（If-Match） |

## 🔬 研究与过程（背景层）

| 目录 | 是什么 |
|---|---|
| `analysis/` | 赛前冠军研究包（2026-10-01） |
| `experiments/` | 实验支线（basketevent 对照） |
| `docs/` | 全部正式文档：specs(方案)/adr(架构决策)/assets(图)/champion_plan |
| `conversations/` | 会话日志（每会话 conv-*/Input&Output.md，纪律载体） |
| `minutes/` | 会议纪要 |
| `session-log/` | 历史会话状态 |

## 🛠 工具与外部

| 目录 | 是什么 |
|---|---|
| `tools/` | 30+ 工具链：标注(golden_*)/训练(launch_*)/审计/爬取(bili_*)/blender_pipeline(3D)/broadcast_graphics(渲染引擎) |
| `scripts/` | 根级脚本杂项 |
| `skills/` | 本地 skill（pre-annotate 等） |
| `external_repos/` | 外部参考仓库 |
| `vendor/` | AOCI 工具源码（本地参考，不入库） |
| `cvat_rescue/` | CVAT 低置信救援产物 |

## 💾 数据与媒体（大体量，gitignore 区，不入库）

| 目录 | 是什么 |
|---|---|
| `videos/` | 比赛视频原文件 |
| `videos_2026-10-09_火箭vs独行侠/` | 10-09 赛题比赛素材（爬取中） |
| `多平台采集_20261009/` | 多平台集锦采集 |
| `培训视频/` | 官方培训材料 |
| `_corpus/ _annot/ _crawl/ _pack/ _staging/ _tmp_court/` | 过程数据区（语料/标注/爬取/打包/暂存/临时） |
| `data/teammate_cv/` | **队友四仓整合数据（72 文件 ~13MB，✅入库零权重）**：pose17 骨骼三视图/球 GT 2,150 条/LLM gold50/court_v8s 基线/38 人 HOU-DAL roster/smoke fixture——逐文件清单与六条引用红线见 `data/teammate_cv/_INTEGRATION.md` |
| `data/` | 数据杂项（draft_repo/nba_official，本地不入库；teammate_cv 除外） |
| `artifacts/` | 运行产物（审计/benchmarks 入库，其余本地） |
| `out/ work/ wasm/ Codex/ _skills_inspect/` | 输出/工作区/逆向产物/历史会话物 |

## 决赛后重组去向预告

数据媒体 11 个目录 → `data/`(统一) ；过程区 `_` 前缀 6 个 → `data/staging/`；`out/work/wasm/Codex/_skills_inspect` → `archive/`；`minutes/session-log` → `conversations/archive/`。详见重组方案 spec。
