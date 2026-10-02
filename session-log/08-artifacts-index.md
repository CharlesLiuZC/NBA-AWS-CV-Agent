# 08 — 全部产出物清单

> 本文件列出全会话（规划期 + 第一阶段开发）的**全部产出物**，含路径、内容摘要、状态。

---

## 一、Git 提交历史

| # | commit | 说明 | 状态 |
|---|---|---|---|
| 0 | （用户先前研究包） | LICENSE / README / analysis/ | 已在远程 |
| 1 | `ad49ab4` | T0 基线：文档体系 + L1 实时链 + 契约 + 基准 | ✅ 已推送 |
| 2 | `84f1fe4` | Gate 0-5/0-7 状态更新 | ✅ 已推送 |
| 3 | `faa9b74` | L2 空间层首轮（M0-M7 + 映射表 v1-beta） | ✅ 已推送 |
| 4 | `e7b49c8` | L2 D3 收口（多尺度+carry+主段口径） | ✅ 已推送 |
| 5 | `30c6074` | L5 官方适配器 + G0-6/G0-9 归档 | ✅ 已推送 |
| 6 | `22dec59` | L4 事件层三源 + G0-9 v2 重划 | ✅ 已推送 |
| 7 | `a6b5263` | 完整交接文档 HANDOFF-ZCODE.md | ✅ 已推送 |
| 8 | （本次） | session-log/ 完整会话记录 | 待提交 |

**远程**：`https://github.com/CharlesLiuZC/NBA-AWS-CV-Agent`（**私有，匿名 404 已验证**）

---

## 二、文档（`docs/` — 6 份）

| 文件 | 行数级 | 内容 |
|---|---|---|
| `docs/README.md` | ~120 | 索引导航、口径声明（v3.0 唯一基准 / Region 风险 + 回退三条件 / 证据四级标注）、v3.0 原文 7 项待取证、**术语表**、变更记录（v1.1 含交叉审计结果） |
| `docs/DATA_CONTRACT.md` | ~250 | Annotation JSON 总线 schema v0.1：**五条契约不变量**、字段级类型与枚举（meta/segments/tracks/ball/events/metrics/game_state/narration/provenance）、置空规则总表、事件/指标字典、版本化规则、与现存产物映射 |
| `docs/TECH_STACK.md` | ~330 | 九层选型（选型/版本锁定/许可/为什么/降级/Owner/证据状态）、L2/L4/L5 实测结论、吞吐口径、**勘误表 7 条**、P0/P1/P2 切割、P0 下载清单 |
| `docs/PRD.md` | ~230 | 背景与定位、用户场景、输入输出契约 O1-O4、功能需求 FR-1.x~4.x、**七条实时链硬约束 NFR-1~7**、L1-L3 降级链、**评分工程章节**（机器 35/人工 55/问答 4/投篮 6）、量化约束、明确不做、里程碑 |
| `docs/GATES_ACCEPTANCE.md` | ~290 | 团队分工 Owner 矩阵、**Gate 0 十项**、**D1-D8 门禁表**、每日冲刺表、**赛日 Runbook（分钟级）**、风险台账（R0 + S1-S31 摘要）、**最终验收表（5 组勾选）**、待取证清单 |
| `docs/REFERENCE_ASSETS.md` | ~70 | 8 个附件的阶段映射（4 zip + 4 PDF）+ 环境事实 + 域偏移实证 |

---

## 三、代码（`cv/` — 29 个 py）

### 3.1 L1 实时链 `cv/rtchain/`

| 文件 | 关键内容 |
|---|---|
| `contracts.py` | `FrameRecord` / `PlayerState` / `RunMeta`（含 `device`/`badge`/`online_first_pass`/`drop_policy`） |
| `pipeline.py` | `RealtimePipeline`：生产者线程 + 消费者 + **warmup** + 切镜 reset 链 |
| `core/bounded_queue.py` | `push_drop_oldest`（直播）+ `push_block`（holdout 背压）+ 丢弃计数/高水位 |
| `core/state_store.py` | `(seg_id, track_id)` 键 + `state_age_ms`/`stale` + `reset_segment`/`gc` |
| `core/segments.py` | `SceneCutDetector`（scenedetect 主选 + HSV 直方图回退 + 冷却窗） |
| `perception/tracker.py` | `UltralyticsPoseTracker`（显式 bytetrack.yaml + reset）+ `parse_track_results` 纯函数 |
| `sources/video_file.py` | `VideoFileSource`（asap/realtime + `start_seconds` seek + video_id sha1） |
| `writers/jsonl_writer.py` | `RunWriter`（tracks.jsonl + meta.json，含 queue stats） |
| `benchmark/metrics.py` | `MetricsCollector`（capture_to_commit_ms 分布 = state age） |

### 3.2 L2 空间层 `cv/spatial/`

| 文件 | 关键内容 |
|---|---|
| `court_model.py` | NBA 半场英尺几何常量 + `zone_of` + `is_three`（含 wing 交点解析解） |
| `keypoint_map.py` | 48 点索引→世界坐标映射表 v1-beta（8 high + 6 mid + 歧义标 low）+ 推导方法文档 |
| `calibrator.py` | `CourtCalibrator`（M2 检测→M3 映射→M4 RANSAC→M6 残差→M7 门控）+ carry + ECC 保留 |

### 3.3 L4 事件层 `cv/events/`

| 文件 | 关键内容 |
|---|---|
| `pose_shot_detector.py` | kpts17 几何出手检测（腕过肘+过头 0.15s 保持 + 起跳加分 + `min_person_h` 观众过滤） |
| `scoreboard_source.py` | ESPN 底条 band-diff（**基准只在稳定时更新**状态机） |
| `audio_keyword_source.py` | faster-whisper 词检 + **ffmpeg 管道解码**（绕 av）+ 词表（含"打劲"变体） |
| `fusion.py` | `EventFusionVoter`（三选二、make 硬证据抬底 0.75、narrate≥0.6） |

### 3.4 L5 指标层 `cv/metrics/`

| 文件 | 关键内容 |
|---|---|
| `official_adapter.py` | `OfficialMetricsAdapter`（4 端点 + TTL 缓存）+ **`align_shots` 序列对齐** + `to_contract_xfg` |

### 3.5 CLI `cv/scripts/`

| 文件 | 用途 |
|---|---|
| `run_pipeline.py` | L1 实时链（3 profile + 全参数；优选目标域视频） |
| `benchmark.py` | Gate 0-7 三档基准（640/960 realtime + 逐帧背压） |
| `calibrate_video.py` | L2 标定验证（切段 + 逐帧 + 段级聚合 + M1 主段分类） |
| `detect_events.py` | L4 三源融合（含 `--audio-offset` / `--audio-model`） |

### 3.6 测试 `cv/tests/`（33 个用例，全过）

| 文件 | 用例数 | 覆盖 |
|---|---|---|
| `test_bounded_queue.py` | 3 | 丢最旧 / 高水位 / 背压零丢帧 |
| `test_state_store.py` | 3 | age/stale / segment 命名空间 / gc |
| `test_segments.py` | 3 | 直方图回退检测 / 冷却 / scenedetect 冒烟 |
| `test_contracts.py` | 3 | JSON 往返 / 默认徽章 / schema 校验 |
| `test_spatial.py` | 5 | 映射完整性 / 几何 / 合成 H 恢复 / 离群剔除 / 门控分级 |
| `test_events.py` | 11 | 姿态（3）/ 比分牌（3）/ 融合（4）/ 音频（1） |
| `test_metrics_adapter.py` | 5 | 对齐（3）/ 契约输出 / dataclass（+ 真网冒烟） |

### 3.7 Schema `schemas/`

| 文件 | 内容 |
|---|---|
| `frame_record.schema.json` | 帧记录契约（tracks.jsonl 单行） |
| `annotation.schema.json` | 完整总线 Schema（编码静态可表达的契约不变量） |
| `validate.py` | 校验 CLI |

---

## 四、证据（`artifacts/`）

| 路径 | 内容 |
|---|---|
| `artifacts/benchmarks/bench-20261002-145908.json` | Gate 0-7 首份基准（3 配置） |
| `artifacts/runs/<run_id>/tracks.jsonl` + `meta.json` | L1 运行产物（含 device/badge/drop_policy） |
| `artifacts/runs/20261002-164143-0362da728ad6/` | **150s 实战段**（含 `events.json`） |
| `artifacts/runs/seg3250.wav` | 提取的音轨（可再生成） |
| `artifacts/spatial/calibration-*.json` | L2 标定验证报告（段级 coverage/reproj） |
| `artifacts/audits/gate0/DATA_ASSETS_AUDIT.md` | **数据资产审计**（盘点 + 域偏移实证 + 划分 v2） |
| `artifacts/audits/gate0/timeline_scan.csv` | 全视频时间线扫描原始数据 |

---

## 五、会话记录（`session-log/` — 本目录）

| 文件 | 覆盖轮次 | 内容 |
|---|---|---|
| `README.md` | — | 索引 + 阅读指南 + 体例 + 统计 + 代码清单 |
| `01-requirements-and-planning.md` | 轮 1-6 | 需求澄清 → 四口径裁定原文 → 5 份规划文档产出 → 交叉审计 |
| `02-phase1-realtime-chain.md` | 轮 7-8 | 附件盘点 → 环境检查 → rtchain 实现 → **GPU/CPU 对照发现** → git 推送 |
| `03-l2-spatial-calibration.md` | 轮 9-10 | 资产盘点 → 映射表推导 → calibrator → **RANSAC 单位陷阱** → D3 收口 |
| `04-l4-events-l5-metrics.md` | 轮 11-12 | API 探测 → 序列对齐 → **时间线全扫** → 三源投票器 → **band-diff 陷阱** → av 绕开 |
| `05-handoff-and-closeout.md` | 轮 13-15 | HANDOFF 撰写 → 完整会话记录产出 → 全会话总结 |
| `06-model-reasoning-digest.md` | 全会话 | **思考过程提炼**（方法论 + 各层推理链 + 15 条思维模式 + 局限清单） |
| `07-tool-invocations.md` | 全会话 | 工具调用分类统计 + 关键项 + 失败修正表 + 环境约定 |
| `08-artifacts-index.md`（本文件） | 全会话 | 全部产出物清单 |

---

## 六、交接文档（仓库根目录）

| 文件 | 定位 | 体量 |
|---|---|---|
| `HANDOFF-ZCODE.md` | **提炼版交接**（面向接续执行） | 451 行 / 14 章 |
| `HANDOFF.md` | （pre-existing）前一阶段 HANDOFF，已按 v3.0 口径重写 | 5KB |

---

## 七、未被修改但相关的既有资产

| 路径 | 说明 | 本会话使用情况 |
|---|---|---|
| `_annot/work/tracks.jsonl` | 2Hz 抽稀标注产物 | 格式参考（**未被修改**） |
| `_annot/work/identity.json` | 6 人 HITL 确认 | 读取引用（**未修改**） |
| `_annot/spatial/spatial_pipeline.py` | v4 手动标定 | **作为映射表推导的基准**（未修改） |
| `_annot/spatial/court_kpt.pt` | 48 关键点模型 | 用于标定（未修改） |
| `_annot/run_track.py` | 已验证的追踪脚本 | 参数复用（未修改） |
| `videos/NBA常规赛_独行侠vs火箭...1080P.mp4` | 目标域基准视频 | **核心验证素材**（未修改） |
| `videos/official_nba_cn/` | 37 个官方素材 | 未使用（预留） |
| `_annot/batch/features_all.csv` | 全场特征矩阵 | 读取先验（未修改） |

---

## 八、统计汇总

| 类别 | 数量 |
|---|---|
| Git 提交 | 7（+1 待提交） |
| 代码文件 | 29 py |
| JSON Schema | 3 |
| 文档 | 6（docs/）+ 1（交接）+ 9（会话记录） |
| 单元测试 | 33（全过） |
| 证据文件 | 8+ 类 |
| 临时文件（已清理） | 15+ |

---

## 九、文件命名与目录约定（后续遵守）

| 约定 | 说明 |
|---|---|
| `docs/` | 规划文档（口径/契约/选型/需求/门禁） |
| `cv/` | 代码根（按层分子目录） |
| `cv/scripts/` | CLI 入口 |
| `cv/tests/` | 单测 |
| `schemas/` | 数据契约 schema + 校验器 |
| `artifacts/runs/<run_id>/` | 每次 run 的产物（tracks.jsonl + meta.json + events.json） |
| `artifacts/benchmarks/` | 基准汇总 JSON |
| `artifacts/spatial/` | 标定验证报告 |
| `artifacts/audits/gate0/` | Gate 0 证据归档 |
| `session-log/` | 会话记录 |
| `_tmp*` | 临时文件（gitignore 已排除） |
