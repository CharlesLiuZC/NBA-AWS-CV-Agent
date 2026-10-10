# 2026-10-07 本地最新进展 fresh snapshot

审计时间：2026-10-07 约 07:07（Asia/Shanghai）。本轮只读核验，未运行测试、CLI、训练、云 API、AWS/OSS、视频重哈希，也未读取凭据。报告目标是给三人两小时冲刺排程提供当前事实边界；“文件存在”不等于“真实接线”或“Gate PASS”。

## 1. 边界、权威输入与 Git 基线

- C 工作树：`C:\Users\Charles\.codex\worktrees\dac6\NBA AWS`，HEAD `1febbb3e08294b0c4e8275ec7ba19cb6b4602ba1`（2026-10-05 23:18:41 +08:00）。dirty：`Handoff+对话记录.md` 已修改，并有多份既有 `conversations/` 与 `docs/specs/` 未跟踪文件；本轮没有触碰这些文件。
- D 较新源码（只读）：`D:\Desktop\NBA AWS`，HEAD `faddcfdf82d4b01dc1d4185c054a4263d24deb56`（2026-10-07 05:49:46 +08:00）。dirty/untracked 很多，且 `world_model/schema.py`、`state_builder.py`、`pipeline_entry.py`、`aws/web/index.html`、CDK 等均有工作树改动；D 的 Handoff 中 10/7 后续时刻的条目只能视为台账，不能当作当前 Gate 证据。
- 已读必读链：`docs/CHAMPION_ROADMAP.md`、`docs/champion_plan/NBA_AWS_10月5日至10月9日_冠军路线研发作战手册.md`、`docs/champion_plan/NBA_AWS_CV_Agent_本次对话完整逐字稿.md`、`docs/WORLDSTATE_INTEGRATION_GAPS_AND_GATES.md`、`docs/specs/2026-10-06-P0复核与赛事服务架构升级方案.md`，以及 73KB 的 `docs/specs/2026-10-06-三人团队技术实现与两小时冲刺手册.md`。主线约束仍是 WorldState 唯一事实源、builder 唯一写者、claims 派生、Gateway optional、official aggregate 只能以带 source/grain/unit/revision 的 context 出现、exact event 未锚定就禁用；两次彩排不等于 p95。

## 2. 源视频与 T0

D 的源视频存在：`D:\Desktop\NBA AWS\videos\NBA常规赛_独行侠vs火箭中文解说全场回放_1080P.mp4`，文件大小 `2,363,175,097` bytes。C 中同一路径不存在。没有重算 2GB 文件 hash；以既有 `artifacts/gold/episode_houdal_0201/manifest.json`（SHA-256 `fdb35a0f41999663d6ff32d00d30e49f9a8255af8047ef0405274737099034b8`）中记录为准：source SHA `4e805b04fb29a2261c201a5dd1b02b79d232e9d847766d6cbc5eaa068cbdc00e`、duration `11750.144s`、fps `24.986`。该 manifest 是 `houdal_0201_rehearsal` 的预演输入，`PASS_DEGRADED_BACKUP`，不能替代正式 10/10 packet 或正式比赛输入验收。

## 3. 模块与接线状态

状态语义：`存在` 只表示路径/代码/产物能读到；`声称`表示源码 docstring、历史测试或台账中写过；`接线未知/未接`表示本轮没有可以证明生产链实际消费它的证据。

| 模块 | D 当前存在/产物 | 历史测试或 CLI 声称 | 真实接线与当前风险 |
|---|---|---|---|
| T0 manifest | `tools/t0_manifest.py`；episode manifest 存在 | `--video ... --run-dir ...`；`--verify ...` | 未运行 verify；只确认 D 视频存在与既有 manifest 记录，C 无视频 |
| T2 schema | `world_model/schema.py` v2 shadow；SHA `f2712f...` | `tests/test_schema_v2.py` | 现有合同名是 `framestate/v2`（主文计划中的 `frame_state/v2` 需迁移决策，以 existing contract 为准）；有 `StateRef`、四态 `possession_state`、`velocity_unit`；仍保留 v1 `frame_id=int(t*100)`，v2 不是全链路默认 |
| T2 builder | `world_model/state_builder.py`；pipeline 唯一 writer | shoulder/Schema 历史测试 | `state_builder` 仍以 `round(t-0.12,2)` 求速度；10Hz fullgame 因硬编码 0.12 输出 `velocity_available_ratio=0.0`。team/ball/court/official 尚未证明已合入 v2 |
| pipeline entry | `world_model/pipeline_entry.py`、`fullgame_adapter.py` | `tests/test_t2_nobypass.py`；fullgame `adapt/build-shard/full` | 入口只是薄封装；adapter 把 3 位小数规整成 2 位以适配旧速度查找，属于绕开症状，不是 cadence/PTS 修复 |
| Ball / observation | `world_model/ball_possession.py` 老原型；`world_model/observations.py` 缺失 | 无可证明的当前 v2 Gate | builder 的 BallState 仍是 `source=cv_track`、possessor 为空路径；球图像/落地/控制分离和新 Observation 合同未接通 |
| graph / event | `world_model/graph_builder.py`、`event_detector.py` 存在 v0 | event CLI 与旧世界模型文档 | graph 仍消费 `worldstate_cone.jsonl`、像素距离；event 仍按 `worldstate_space.jsonl` 读，未证明消费当前 v2 StateRef/official packet |
| T3 WindowRace | `counterfactual/window_race.py`，commit `37ec779e`；SHA `6b43e052...`；gold artifact SHA `6e75b812...` | `episode`、`single --t0 ...`；`tests/test_window_race.py` 13 项 | artifact 可读，5 envelopes，1 indeterminate/4 insufficient，`best_route=false`、`calibrated_probability=null`；历史 23/99 类通过台账不等于整 Gate 已跑 |
| T4 ClaimGraph | `claims/claim_graph.py`，commit `fef67a97`；SHA `30cbaa31...`；`claims/claim_graph.json` SHA `fabd9b5d...` | `episode`、`build --bundle`、`withdraw --graph --ablation`；`tests/test_claim_graph.py` 9 项 | 11 claims（observed 10、scenario 1），4 hide/6 show/1 limited，official claims=0；withdrawal report 台账为 PASS，但当前未重跑全 Gate |
| T5 VisualSpec | `visual_spec/spec.py`；SHA `3cadaeae...`；artifact SHA `2061fbf...` | `build`、`validate`；`tests/test_visual_spec.py` 7 项 | 4 occurrences/14 layers，V8 artifact state PASS；合同明确 Renderer sole input，但没有证据 renderer 已读它 |
| Renderer | `cv/render/overlay.py` SHA `13312925...` | `python cv/render/overlay.py --run-dir ...` | **未接 T5**：仍在 `__init__` 直接读 `meta.json`、`events.json`、`tracks.jsonl`，按 raw tracks/events 画 fan；没有 import/read `visual_spec.json`。因此“VisualSpec artifact 存在”不能宣称视频已按 claims 渲染 |
| no-bypass | `world_model/no_bypass_guard.py` SHA `accaa454...` | `python world_model/no_bypass_guard.py`；`tests/test_no_bypass.py`/`test_t2_nobypass.py` | `CONSUMERS` 有 overlay/graph/player/attention/value/event，`KNOWN_GAPS` 只登记 overlay；PAT 只匹配 `tracks.jsonl`，不扫 `events.json`，A2 可被直接事件读取绕过而误报 PASS |
| Commentary | `commentary_plan.json` SHA `159b689e...` | `tests/test_commentary_plan.py` 15 项 | 5 lines（O3/S2）且 ClaimGate 标记 PASS 的产物存在；没有 TTS/视频烧录或当前 Agent 消费证明 |
| RunBundle | `publish/assemble.py` 存在 | `--dry-run`、`--out-dir`、默认五源 bundle | `BUNDLE_SOURCES` 明确收 manifest/window_race/claims/visual_spec/commentary_plan 并算 release/ClaimGate；episode 目录未见本地 release.json，未运行 assemble，也未做云发布核验 |
| Pointer | `publish/pointer.py` 存在 | `get/create/update`，条件 ETag/CAS | 代码有 `If-None-Match`/`If-Match` 和 pointer `Cache-Control: no-cache`；CDK 默认 CloudFront cache policy 仍 `CACHING_OPTIMIZED`，所以 no-cache header 不能证明 current pointer fresh |
| Local runner / publish API | `pipeline/run_contract.py`、`pipeline/local_runner.py`、`aws/api-lambdas/publish.py` 均缺失 | 设计稿 M16/M17/M23 是拟议模块 | 不能把设计稿接口写成现有实现；两小时应以最小 existing bundle path 收口，或明确列为新增实现 |
| AWS worker | `aws/pipeline-worker/worker.py` | Step Functions→Fargate worker | `cloud-demo` 只读 `bus/default/events.json`，缺失时仅烧 demo banner；`full` 是注释中的 P2 约定，不是当前接线。输出仍是 `/staging/{job}/output.mp4` 与 events.json |
| Web | `aws/web/index.html` SHA `949085c2...` | RunBundle/current/Claim drawer | 实际是单文件 vanilla HTML/CSS/JS，无 React/Vite；读 `published/current.json`、`release.json`、`claims.json`、`window_race.json`，**不读** `visual_spec.json`/`commentary_plan.json`/facts/当前视频 artifact；视频和时间轴仍走旧 `/api/upload`→`/api/jobs`→`GET /api/jobs/{id}` |
| Agent | `aws/agent-runtime/commentator/agent.py` 存在；draft 链接 `agent/commentator/agent.py` 存在但 **0 bytes** | `agent/tests/test_repo_cognition.py` 3 项；offline/hero 是 `main()` 脚本 | `http_server.py` import AWS runtime agent；其 `_bus.py` 仍默认 `agent/eval/fixtures/plays_b1_sample.json`，chat payload 只带 prompt/session，无 run_id/revision/current pointer。当前 run 的 claims/facts 没有证明进入 Agent |
| repo_cognition | local/AWS tool 均存在 | repo cognition offline tests | 只返回 `aoci.code.txt` 的仓库背景/模块关系；它不是本场篮球事实、WorldState、官方证据或 claims 问答来源 |

## 4. 已核对产物、数据和 Gate 边界

- `artifacts/runs/fullgame-zchhf/summary.json` SHA `96038808...`：`172865` worldstate frames、`1024568` player frames、`t_sorted=true`、`duplicate_t=0`、`team_unknown_ratio=1.0`、`velocity_available_ratio=0.0`，输出由 `state_builder.py (pipeline_entry unique, fullgame_adapter build-shard)` 写出。它证明 fullgame 有输出，不能证明速度/球队/球权已可用。
- `window_race.json` 的实际结果是 evidence-bound 的不确定/不足；ClaimGraph 没有 official claims；VisualSpec 是 artifact 合同而不是渲染证明。不要把历史“23 tests passed”、Handoff 的未来时间、两次彩排或“artifact state PASS”写成完整 Gate PASS。
- 官方目录已存在 `data/nba_official/`。本轮只读 `README_知识库.md`、`digest/DIGEST_INDEX.md`、`digest/official_gravity.json`、`official_xfg.json`、`official_leverage.json` 及报告/manifest 小文件：Gravity/xFG/Leverage 是赛季/球员或 aggregate 层；`AVG_SPEED/DIST_FEET` 等是 aggregate tracking，不是逐帧轨迹；官方层当前仍需 typed adapter/builder/ClaimGate。README 的 80/152/745 等数字与 manifest 状态有历史口径差异，本方案锁 selected file manifest/hash，不能把总数当 current completeness。
- official exact event packet 未证明到场；因此只关闭同步的 exact event overlay/join，相关 claim 保持 UNKNOWN。官方 aggregate 仍可作为 typed aggregate Context，经 builder/ClaimGate 后显示；必须带 source/season/grain/unit/revision，不能冒充本场逐回合事件。

## 5. Web/AWS 实际技术栈与路径

实际前端是 `aws/web/index.html` 的原生 HTML/CSS/JS；`fetch()` 同源调用 `/api/*`。CDK 位于 `aws/cdk/`：S3 site bucket + CloudFront OAC，`/api/*` 走 API Gateway，Backend 是 Lambda/DynamoDB/Step Functions/ECS Fargate/EventBridge，Agent 是 AgentCore Runtime/Gateway/Memory。FrontendStack 的默认行为是 `cloudfront.CachePolicy.CACHING_OPTIMIZED`，只对 `/api/*` 设 `CACHING_DISABLED`；没有 pointer 专用 MinimumTTL=0 行为。

当前页面实际路径：

1. RunBundle：`published/current.json?t=Date.now()` → `${artifact_prefix}/release.json`、`claims.json`、`window_race.json`；Claim drawer 能显示 WindowRace 与 hide claims。
2. 旧视频流：`POST /api/upload` → presigned `PUT raw/{job_id}.mp4` → `POST /api/jobs` → `GET /api/jobs/{id}`，渲染结果使用 `job.video_url`、事件使用 `job.events`。
3. 旧 worker：S3 `raw` 下载后读 `bus/default/events.json`，ffmpeg 只按 events 做字幕/横幅，上传 `staging/{job}/output.mp4`；finalize 仍是 `/media/{job}.mp4` 的旧 job 产物。
4. Chat：`POST /api/chat` 只发 `{prompt,session_id:'web-demo'}`；Lambda/Runtime 没有当前 RunBundle 版本绑定。官方卡片是静态文案，工具名存在不代表实时证据已回流页面。

Draft 中列出的 20 个实现路径在 D 中均“路径存在”，但 `agent/commentator/agent.py` 是 0 bytes；此外设计稿提到的 `world_model/observations.py`、`pipeline/run_contract.py`、`pipeline/local_runner.py`、`aws/api-lambdas/publish.py` 实际缺失。其余拟议路径包括 `tools/t0_manifest.py`、`world_model/schema.py`、`world_model/state_builder.py`、`world_model/pipeline_entry.py`、`tools/make_demo.py`、`world_model/graph_builder.py`、`world_model/event_detector.py`、T3/T4/T5、overlay、AWS worker/contracts/web/http_server/CDK，均可定位到 D。

## 6. 应从原两小时排程删掉的重做工作

1. 删除“重新生成/重写 T3 WindowRace、T4 ClaimGraph、T5 VisualSpec”的重复工作；直接把现有金标 artifact 当输入，做完整性/引用/接线 Gate。算法只有在 Gate 失败时才修局部。
2. 本次有界只读审计不重算 2GB 视频 hash；正式输入 preflight/比赛日必须校验实际 source 与 manifest 的 hash、size、duration/fps。当前 D 视频已恢复且历史 manifest 可用，C 缺视频只是 workspace 差异，不应触发复制或清理。
3. 删除再次批量抓取/统计官方数据总数的工作；选定少量 digest/raw 文件并固定 manifest/hash，接 typed adapter，显式区分 aggregate context 与 exact event。
4. 删除 Gateway、WindowRace 额外泛化、Polly/RAG 扩建、全云 parity 和 p95 宣称；Gateway 是 optional，T3 已有，比赛日未知数据必须降级。
5. 删除“把 repo_cognition 接成篮球证据问答”的想法；只作为仓库架构背景工具。

## 7. 真实下一动作、ABC 分工与首个两小时诊断顺序

### 实现路径

`T0 source manifest → selected perception/tracks/events → state_builder 唯一生成 WorldState(v2) → graph/event 规则派生 → T3 WindowRace → T4 ClaimGraph/withdrawal → T5 VisualSpec → T6 commentary → VisualSpec-only Renderer → immutable RunBundle/release → conditional current pointer → Web RunBundle/player → Agent current-run evidence query`。

### A：WorldState/集成（必须项）

- 固定 v2 的 source/run/seg/frame/PTS 入口，消除 `0.12` 硬编码，输出明确 cadence/velocity availability；保留 unknown，不把 team/possession 填成猜测。
- 修 no-bypass guard：除 `tracks.jsonl` 外扫描 `events.json` 和所有直接 raw consumer；将 overlay 的已知缺口变成可追踪失败条件。
- 将最小 run contract/current revision 接到 builder→bundle，保证每帧只由 builder 写。

### B：证据/官方/CV（必须项）

- 不重跑 T3/T4/T5 算法；对现有 artifact 做 selected manifest、cross-file SHA、ClaimGate、future isolation、withdrawal 抽检。
- 官方只接 `official_gravity/xfg/leverage` 的 typed aggregate context（source/season/grain/unit/revision）；exact event packet 缺失时只关闭同步的 exact event overlay/join，typed aggregate Context 仍可经 builder/ClaimGate 显示，不能回填本场逐回合 claim。
- 保证 event 输出使用 source_t/StateRef，unknown/indeterminate 可传递到 claims 和 commentary。

### C：Renderer/Agent/Web/AWS（必须项）

- 让 renderer 真正只读 `visual_spec.json`（或明确标记当前 overlay 仍 raw 并不计完成），再把它和对应 source video/occurrence 播放绑定。
- 页面加载 VisualSpec/commentary/video artifact 的同一 immutable prefix；Chat 请求携带 run_id/revision 或在无绑定时明确拒答。fixture 只能作为显式开发 fallback，不能冒充 current run。
- pointer 做专用 fresh 策略（MinimumTTL=0/版本化 pointer + 定向失效二选一），不能只写 `no-cache` 就声称 fresh；Gateway 保持 optional。

### 首个两小时的诊断/合同确认顺序（不承诺整链交付）

以下只是启动后的任务拆分和诊断先后，用来确认合同、缺口和证据边界；不表示两小时内能完成 renderer、builder、claims、page、Agent 的全接线或让所有 Gate 通过。最终工时、取舍和排期以主手册为准：

1. **输入固定**：锁 run_id/revision、selected manifest/hash、T3/T4/T5/official 文件清单，并把正式 source-manifest hash 校验列为 preflight；本次审计不重算视频。
2. **A 诊断**：核对 `framestate/v2` existing contract、StateRef/PTS/cadence/unknown 语义，列 no-bypass 的 raw 文件和 sole-writer 缺口。
3. **B 诊断**：核对现有 artifact 的 cross-file SHA、ClaimGate、future isolation、withdrawal；确认 exact event overlay 的关闭范围和 aggregate Context 的 typed adapter/builder/ClaimGate 条件。
4. **C 诊断**：定位 VisualSpec→renderer、immutable prefix→page、current run→Agent 的接线缺口，确认 fixture fallback 与 pointer fresh 策略。
5. **汇合记录**：只宣布有产物证据的 Gate；保留 remaining gaps、未知项和 p95 未验证状态。具体实现顺序由主手册继续裁定。

## 8. 发现的测试名与 CLI 入口/参数示意（本轮均未运行）

以下是从源码发现的入口和参数示意，不是复制即运行的命令。实际执行前必须先用 `D:/anaconda3/python.exe` 对相应脚本执行 `--help`，确认当前工作树参数；本轮没有执行任何 CLI。

- T0：`tools/t0_manifest.py`，发现 `--verify`、`--video`、`--run-dir`。
- T3：`counterfactual/window_race.py`，发现 `episode`、`single`、`--t0`、`--target`、`--action`。
- T4：`claims/claim_graph.py`，发现 `episode`、`build --bundle`、`withdraw --graph --ablation`。
- T5：`visual_spec/spec.py`，发现 `build`、`validate --spec`、`--claims`、`--worldstate`、`--out`。
- WorldState/event：`world_model/event_detector.py --run-dir`；`world_model/fullgame_adapter.py` 的 `adapt`、`build-shard`、`full`；`tools/make_demo.py` 的 `--run-dir`、`--facts-only`、`--narrate`。
- Publish：`publish/assemble.py` 的 `--dry-run`、`--out-dir`；`publish/pointer.py` 的 `get`、`create`、`update`。
- 测试集合：`tests/test_window_race.py`（13）、`tests/test_claim_graph.py`（9）、`tests/test_visual_spec.py`（7）、`tests/test_commentary_plan.py`（15）、`tests/test_schema_v2.py`（9）、`tests/test_fullgame_adapter.py`（3）、`tests/test_pointer.py`（4）、`tests/test_no_bypass.py`（4）、`tests/test_t2_nobypass.py`（4）、`tests/test_state_builder_shoulder.py`（3）、`agent/tests/test_repo_cognition.py`（3）；`agent/tests/test_offline.py`、`agent/tests/test_hero.py` 是 `main()` 脚本。数量来自源码静态读取，非本轮执行结果。

## 9. 关键小文件 SHA（D，当前工作树；不含视频）

```text
world_model/schema.py                         f2712fb845ccbcafdb767b4c77e4d1f93b9cc7093dfd0d45b427bd09a6ccb454
world_model/state_builder.py                  d74011b180eedfe1b8a4dd03df5c719419bce838079ad3a3ca6a3dbd6970e037
world_model/pipeline_entry.py                3d4569d5f0f2bc3bfc3814b75dd4ffac703e43687d74c79621478a1b4668cce9
counterfactual/window_race.py                 6b43e052df1428cf3bd58cebeb56c146f8a9fc9a8dd7c049b1698694e184e586
claims/claim_graph.py                         30cbaa319f2678932393c072801dcb521970e066e71e6577604bf7670ad9133c
visual_spec/spec.py                           3cadaeaeea138bc0e0fc2a1e626eacf2b61e0df869a16e0009f3879f7c4ab079
cv/render/overlay.py                          13312925d868a03318dbf2ac1455c71c064c57d757b3391000879290fa7ea13d
world_model/no_bypass_guard.py                accaa4545950714461d837ab0186501cc04164c8b90a3c5c2df4e9cc9a51fb04
publish/assemble.py                           31704d015726e1bc51d90cba2d4b82b2477bf729b13ec429d9c894c9f30074a6
publish/pointer.py                            f264320f0b6f0521ac981631671f88ebcf9d2e09007642d6ed68c2d40be5f705
aws/web/index.html                            949085c22146de88f738ec6b71e1e4509168d63c1ba2c625AE9733b51e31267e
aws/pipeline-worker/worker.py                 cdf6263f49968b54d017fddf71f70cc9dac27e3010bc0a6644bf2fb17e76f4e2
aws/cdk/nbaws/frontend_stack.py               62545134cb8a5119dc1caf73113f059a0d53b0e0cf9e8c36626cc13dc8c0ac5a
aws/agent-runtime/commentator/agent.py        ffb331908d486105ae27fbbcc2d83ef4d6881256fe3577500c05738b47e0947b
agent/commentator/agent.py                    e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855 (0 bytes)
artifacts/gold/episode_houdal_0201/manifest.json fdb35a0f41999663d6ff32d00d30e49f9a8255af8047ef0405274737099034b8
artifacts/gold/episode_houdal_0201/window_race.json 6e75b8123aa584e94cca042045d66f98f69395d0d0d7bc36523e48421bcc729d2d
artifacts/gold/episode_houdal_0201/visual_spec.json 2061fbf88174e8b3b109933c2dc3d3004daf34ea73909b516d964220bbeb47fa
claims/claim_graph.json                      fabd9b5db5c8cde44e123e822aa44ba8f76294426610c0adeef416226d390ab5
artifacts/gold/episode_houdal_0201/commentary_plan.json 159b689e40a5089e99ced0f788bc4a88a19bf0901bddf4a88eca4374796d197e
artifacts/runs/fullgame-zchhf/summary.json   96038808a43f405a1668e0351b87ddbe0ecf5af97789c5e9a2ff5bb459247501
```

## 10. 纪律记录

本轮没有改 C 的 Handoff/ADR/CONTEXT/生产文件、没有改 D 源码/旧报告/主文、没有删除文件、没有云调用/密钥读取/训练/pytest/CLI/commit/push。为准备获准报告，曾误在 D 新建空目录 `conversations/conv-20261007-latest-local-snapshot`，未写入文件或源码；按删除禁令不自行清理。正式报告只写 C 的本目录两份文件。
