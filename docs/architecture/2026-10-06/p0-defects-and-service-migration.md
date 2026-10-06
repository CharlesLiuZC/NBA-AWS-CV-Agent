# p0-defects-and-service-migration.md — P0 缺陷档案 + 数据密集 → 服务密集迁移方案

> 快照 `HEAD` 2026-10-06 晚 ｜ 缺陷逐行复验于本轮（命令输出见 §1 各条 file:line）｜ 迁移方案为**提案**，全部目标态节点标 `PROPOSED`
> 约束：10/9 冻结线（只修 crash/错事实/部署阻断）、`us-east-1` + 不 bootstrap + 参赛者 boundary、比赛日 105+15 分钟、裁定 A1（页面为主）与 D1（停 Omni、Polly+缓存）已生效

---

## 1. P0 缺陷档案（`world_model/` 1,356 行内的四条，逐行复验）

### A3 · "唯一 writer"名不副实：5 个 FrameState 写入者
- 事实：`state_builder.py` 是唯一用 pydantic `FrameState` 落盘的；但四个后处理脚本**读改写同一 JSONL 并追加 schema 未定义字段**：
  - `graph_builder.py:112` `fs["edges"] = edges`（另 :113 计数）
  - `ball_possession.py:117` `"confidence": conf if possessor else (0.3 if last_holder else 0.0)`
  - `attention_cone.py:63` `"confidence": c["confidence"]`（:40 先造）
  - `space_control.py` 追加 `space.grid/note`（schema 的 `space` 是无类型 `dict`，`schema.py:101-111`）
- 后果：schema 外字段无校验、无 provenance、无法按 claim 撤回；ADR-0006 精神被破。
- 最小修法：**merge-owner 模式**——四个脚本只产 sidecar（`*_sidecar.jsonl`），由 `state_builder` 唯一 merge 进 FrameState；sidecar 进 schema 或显式标 `derived_unvalidated`。

### A4 · 无稳定键：`int(t*100)` 且无 `seg_id`
- 事实：`state_builder.py:123` `frame_id=int(t * 100), timestamp=t`；全文件 grep `seg_id` **零命中**；全库自有 py 中 `StateRef|EntityRef|occurrence_id` 仅 `tools/gold/extract_heldout_points.py` 一处。
- 后果：跨段同名 track 无法隔离、freeze/倒放无法对齐（occurrence 缺失）、V0"100% 可回源"必 FAIL；缺口合同 §2 明令禁止该伪帧号。
- 最小修法：`build()` 入口从 `meta.json` 取 `run_id/seg_id/source_frame_index/pts` 写入 StateRef；`frame_id` 改为源帧索引，`int(t*100)` 删除。

### T1 · `unknown` 被压成 `false` / 旧持球人沿用
- 事实：`schema.py:82` `possession: bool = False`；`ball_possession.py:115` `"possessor": possessor or last_holder`；`player_agent.py:71` `... if nearest else 0.0`；`value.py:21` `min(1.0, (px or 0) / cap)`。
- 后果："没有证据"被当"确定没有"；历史 742 帧 149 帧球点空但 possessor 非空、248 帧 possessor 不在当帧球员内（G2 矛盾帧归零的直接障碍）。
- 最小修法：持球改四态枚举 `observed_true/observed_false/not_visible/unknown`（缺口合同 §6.3）；删 `or last_holder`，无票即 `unknown` + `missing_reason`。

### T3 · 单位混用且同名
- 事实：`schema.py:27` `xy` 注释英尺、`:68` `open_px` 像素、`:75` `court_xy` 英尺；`state_builder.py:94,99,105-106` 把 **像素/0.12s** 写进无单位的 `velocity/speed`（:94 注释自认"球场系速度待 L2 单应接入后回填"）。
- 后果：米制 claim 与秒级 margin 不可信；V2 几何门无法申报；WindowRace 的 `pass_speed_mps` 无输入可用。
- 最小修法：字段改名分离 `image_xy_px` / `court_xy_ft(v1)` / `court_xy_m(v2 PROPOSED)`；速度字段带 `unit` 与 `source`，L2 未接入前只产 `image-space` 速度并标 `not_for_metric_claims`。

### 同级的另外四条 P0（不在 world_model，但同批必修）
| 编号 | 缺陷 | 证据 |
|---|---|---|
| A1 | 渲染/解说仍直读 raw tracks/events | `overlay.py:87,90`；guard 实跑 WARN 行 [2,90] |
| A6 | claim 纪律（hero/）未接线，生产 LLM 输出裸 `{t,text}` | `agent.py:28-31`；`hero/withdraw.py` 仅 examples 调用 |
| A7 | `bus/default/*` 全仓无人写 → 云端工具恒空 | `aws/tool-lambdas/_common.py:3-7`、`worker.py:48` |
| A8 | 双层 RAG 无 `/search` 服务端，运行时不可达 | `similar_plays.py:16-22` |

---

## 2. 什么叫"服务密集型"：四条判定性质（不是服务数量）

1. **契约是线格式，不是目录约定**。冻结 5 个 Pydantic 线格式：`InputManifest` / `WorldState v2` / `Claim` / `VisualSpec+CommentaryPlan` / `RunBundle`（工程版 §7 已定义；`04` U6 已提议 import-linter 硬边界）。服务只是契约的执行器。
2. **状态外置且内容寻址**。S3 是唯一持久层；DynamoDB 只放 run 状态、幂等键、`published/current.json` 指针，**不存 Truth 大对象**（工程版 §5.2/§7.4）。replay-hash 回归：同 `source_sha+packet_sha+config_sha+code_sha` → 同 `state/claim/visual hash`。
3. **每个 stage 是无状态执行器**。SFN 编排，指数退避重试 + Catch→`failure.json` + 超时心跳；幂等键 `run_id+stage+config_sha`（工程版 §8-H）。
4. **可观测是一等公民**。结构化日志 + stage latency + tool 调用计数（工程版 §14）。没有 trace 的服务化只是把一个黑盒拆成多个黑盒。

**反目标**：不为服务化而服务化。CV 的帧级循环永远留在容器内（GPU/CPU 密集），不上 Lambda；"服务边界 = 事实边界"，Truth 平面内不允许第二个写同一状态的服务。

## 3. 阶段 0（现在 → 10/9）：只加三个"只读暴露型"服务，不引入新事实源

| 切片 | 做什么 | 修哪条 P0 | 部署位 | 验收信号 |
|---|---|---|---|---|
| S0-1 KB Search API | 把 `vectors.npy`+`chunks.jsonl`+LightRAG 图层用 HTTP 暴露 `GET /search?q&k`（stdlib/FastAPI 均可） | A8 | 云服务器容器或 AgentCore tool Lambda 读 S3 | `similar_plays` 不再落本地 fixture；p95 < 800ms |
| S0-2 Claim 接缝 | `hero/`（templates+gatekeeper v2+withdraw）成为**唯一** narration 出口；LLM 快车道降级为候选生成器，不过 gate 不出 CommentaryPlan | A6 | 本地进程内即可，不改部署形态 | `narration.json` 每条带 `claim_ref` + `discourse ∈ {O,D,S,F}` |
| S0-3 RunBundle/StateRef | `state_builder` 写 StateRef；run 目录加 `manifest.json`（media/config/schema SHA、producer 版本） | A4（键）、A3（merge-owner 同批） | 本地 | 同输入重跑 manifest hash 一致；`int(t*100)` 消失 |

**为什么这三件可以先做**：都不改 CV、不加机器、不碰 AWS 部署形态、不产生新事实源；S0-3 本就是 T2（BP-5 已批准）的一部分。
**停止条件**：10/8 中午 P0 未全绿 → 砍 S0-1/S0-2（架构令 §11.2 的当日停止条件），只保 S0-3。

## 4. 阶段 1（10/10 赛后一周）：事件驱动管线，把工程版 §5.5/§8 从提案变现实

| 切片 | 内容 | 依赖 | 验收信号 |
|---|---|---|---|
| M1 入口 | `InputManifest` 落 S3 `landing/` + EventBridge 规则（**只监听 `landing/`**，排除 `runs/`、`published/`、日志防回环）→ SFN | S0-3 | 上传即触发，重复上传幂等 |
| M2 感知容器化 | `cv/scripts/run_pipeline.py` 包成 Fargate CPU stage；权重进 ECR **immutable digest**，禁 `latest` | M1 | 同视频容器内外 tracks hash 一致 |
| M3 唯一 writer 服务化 | `state_builder` 独立 stage；cone/graph/ball/space 改产 sidecar，由 builder merge（A3 根因收敛为 1 writer + N producer） | M2 | WorldState 只有一个写入进程；sidecar 字段全部进 schema 或标 `derived_unvalidated` |
| M4 智能层服务化 | WindowRace / Claim / Director 独立 stage，输出 Claim ledger 到 S3；renderer 与 narrator **只读 Claim** | M3 + T3 完成 | A1 的另一半闭合；`overlay.py` 不再 open raw 文件 |
| M5 QA/发布 | QA stage 跑 V0-V10 + GateReport，PASS 才原子写 `published/current.json` | M4 | 失败 run 有 `failure.json` 且页面显示 DEGRADED 而非假数据 |

阶段 1 的总验收：**陌生短片只换 source/packet config、零改码产出 RunBundle**（G7/V5）+ replay-hash 回归绿。

## 5. 阶段 2：把"人"和"标注"也服务化

- 飞轮队列化：`queue.json` → SQS；`golden_retrain` 完成发 EventBridge → 自动把标注器 `FTV3_WEIGHTS` 指向新权重（修 R9"环不闭合"）。
- 去机器绑定：CVAT/标注器/KB 构建容器化进同一 VPC，删掉 `D:\Desktop\NBA AWS`、`/d/下载/yuexiu.pem` 等硬编码（修 R10）。
- Agent 服务化：从"读 fixture 的 CLI"变 AgentCore Runtime + Gateway MCP **六工具**（修 §9.2 的 0/6 匹配），工具只读 RunBundle，不读 `bus/default`（修 A7）。

## 6. 决策记录（含被否选项）

| 决策 | 选择 | 被否选项与理由 |
|---|---|---|
| D-E1 顺序 | **契约先行**（先冻结 5 个线格式 + import-linter） | 容器先行：容器不解决字段语义，只会把目录约定搬进镜像 |
| D-E2 阶段 0 上不上 AWS | **不上**（S0-* 全本地/云服务器） | 上 AWS：与裁定 A1（页面优先）抢工时，且 V10 只需最小 invoke 证据 |
| D-E3 5 个 writer 收敛 | **merge-owner**（builder 唯一写，producer 产 sidecar） | 每派生层各自服务化：等于把 A3 固化成 5 个服务 |
| D-E4 语音/训练 | 不进服务化范围（Polly + 内容寻址缓存，裁定 D1） | 自训 Omni 进链路：P0 全绿前不重启 GPU |
| D-E5 编排失败的回退 | 若参赛者 boundary 不给 CDKToolkit 角色（R4），退化为**半服务化**：本地 stage 链 + S3 同步，保留契约与 replay-hash，牺牲 SFN 编排 | 硬上 codebuild：会被 boundary 挡死 |

## 7. 风险与未决

1. **服务化会放大未闭合事实链的调试面**——所以阶段 0 只加只读暴露型服务，阶段 1 以 M3（唯一 writer）为闸门：M3 不过，M4/M5 不开工。
2. `us-east-1` 跨境上传吞吐、SageMaker 配额与冷启动仍未实测（裁定 C 的输入）；阶段 1 的 Fargate 4vCPU/16GB 假设依赖它。
3. 阶段 1/2 全部在 10/10 之后；**10/9 前任何服务化动作都视为违反冻结线**，除非它同时是某条 P0 的最小修法（S0-3 是）。

## 8. 配套图

`architecture-evolution.dot/.svg`：阶段 0/1/2 切片依赖与闸门（M3 为闸）。
