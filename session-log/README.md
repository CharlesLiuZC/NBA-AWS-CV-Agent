# session-log — 会话全量记录（NBA-AWS-CV-Agent 第一阶段）

> 生成：2026-10-02 ｜ 用途：完整复盘、交接、审计
> 本目录记录从「赛事规划」到「四层管线首轮实现」的全部会话过程。

## 目录结构

| 文件 | 内容 | 对应会话轮次 |
|---|---|---|
| `README.md`（本文件） | 索引 + 阅读指南 + 代码产出清单 | — |
| `01-requirements-and-planning.md` | 需求澄清 → 四口径裁定 → 规划产出（5 份文档） | 轮 1-6 |
| `02-phase1-realtime-chain.md` | 第一阶段：L1 实时链 + 契约 + 基准（含 GPU/CPU 发现） | 轮 7-8 |
| `03-l2-spatial-calibration.md` | L2 空间层 M0-M7 + 48 关键点映射表推导 + D3 收口 | 轮 9-10 |
| `04-l4-events-l5-metrics.md` | L4 三源事件投票器 + L5 官方指标适配器 + G0-9 重划 | 轮 11-12 |
| `05-handoff-and-closeout.md` | 交接文档产出与会话收尾 | 轮 13-15 |
| `06-model-reasoning-digest.md` | **思考过程提炼**（13 条技术发现 + 决策推理链） | 全会话 |
| `07-tool-invocations.md` | **工具调用与执行结果汇总**（271 次调用的分类统计与关键项） | 全会话 |
| `08-artifacts-index.md` | 全部产出物清单（代码/文档/证据/提交） | 全会话 |

## 阅读指南

**只想快速接手** → 读仓库根目录 `HANDOFF-ZCODE.md`（提炼版，451 行）
**要完整复盘** → 按 01→05 顺序读，每份含：用户原话、助手回复全文、工具调用、执行结果、小结
**要理解为什么这么定** → `06-model-reasoning-digest.md`（决策推理链与踩坑记录）
**要审计做了什么** → `07-tool-invocations.md` + `08-artifacts-index.md`

## 记录体例

每轮按以下结构记录：

```markdown
### 轮 N — <标题>
**用户原话**（逐字引用，含附件引用）
**助手思考要点**（内部推理的关键判断）
**助手回应**（正文摘要 + 关键段落原文）
**工具调用**（工具名 + 参数摘要 + 结果摘要）
**产出**（文件路径）
**小结**
```

> **保真声明**：本记录基于会话上下文重建。用户消息逐字保留；助手回复保留关键段落原文，
> 长篇代码/文档内容以「文件路径 + 结构摘要」替代（正文已在仓库中）。
> 工具调用的**输入参数摘要与输出结论**如实记录；超长终端输出（如完整目录树、大段日志）
> 以结论替代——需要原文请用 `git log -p` 或直接读仓库文件。
> **思考过程**部分为重建，力求反映当时的判断依据与权衡，非逐字原始思维流。

## 会话统计

| 项 | 值 |
|---|---|
| 会话开始 | 2026-10-02（比赛日 10/10 前 8 天） |
| 用户消息数 | 6 条主消息 + 1 条问答回答 |
| 阶段 | 规划期 → 第一阶段开发（T0/T1） |
| Git 提交 | 7 次（`ad49ab4` → `a6b5263`） |
| 新增代码文件 | 29 个 py（cv/）+ 3 个 JSON Schema |
| 新增文档 | 6 份 docs/ + 1 份附件映射 + 1 份交接 + 本记录 8 份 |
| 单元测试 | 33 个（全过） |
| 工具调用 | ~271 次（读写/执行/搜索/子代理） |

## 代码产出清单（29 个 py）

```
cv/rtchain/contracts.py                帧记录契约（FrameRecord/PlayerState/RunMeta）
cv/rtchain/pipeline.py                 双线程编排（NFR-1 解耦 + warmup）
cv/rtchain/core/bounded_queue.py       NFR-2 有界队列
cv/rtchain/core/state_store.py         NFR-5 freshness
cv/rtchain/core/segments.py            NFR-3 切镜检测
cv/rtchain/perception/tracker.py       YOLO11-pose + ByteTrack
cv/rtchain/sources/video_file.py       帧源（asap/realtime + seek）
cv/rtchain/writers/jsonl_writer.py     产物落档
cv/rtchain/benchmark/metrics.py        state age p50/p95 采集
cv/spatial/court_model.py              NBA 半场英尺几何
cv/spatial/keypoint_map.py             48 点→世界坐标映射表 v1-beta
cv/spatial/calibrator.py               M2-M7 标定管线 + carry
cv/events/pose_shot_detector.py        姿态源出手检测
cv/events/scoreboard_source.py         比分牌 band-diff
cv/events/audio_keyword_source.py      音轨词检
cv/events/fusion.py                    三源投票器
cv/metrics/official_adapter.py         api.nba.cn 适配 + 序列对齐
cv/scripts/run_pipeline.py             L1 CLI
cv/scripts/benchmark.py                Gate 0-7 双档基准
cv/scripts/calibrate_video.py          L2 验证 CLI
cv/scripts/detect_events.py            L4 三源融合 CLI
cv/tests/test_bounded_queue.py         队列单测
cv/tests/test_state_store.py           状态库单测
cv/tests/test_segments.py              切镜单测
cv/tests/test_contracts.py             契约单测
cv/tests/test_spatial.py               空间层单测
cv/tests/test_events.py                事件层单测
cv/tests/test_metrics_adapter.py       适配器单测
schemas/validate.py                    契约校验 CLI
```
