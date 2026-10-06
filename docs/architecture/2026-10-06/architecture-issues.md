# architecture-issues.md — 本轮架构审计问题清单（2026-10-06）

> 范围：`docs/specs/` 全部 10 份方案 + 全仓自有代码 263→**337** 个 py（cv 42 / world_model 14 / agent 44 / knowledge_base 76 / tools 113 / skills 20 / aws 51 / schemas 1 / _annot 6）+ `.github/` + `docs/adr/`
> 快照：`HEAD f4274ee0`（2026-10-06 16:42）｜ 方式：**只读审计**（唯一执行过的程序是纯静态的 `world_model/no_bypass_guard.py`，只 grep 源码不写文件）
> 状态词严格按 `CONTEXT.md`：**存在 ≠ 接入 ≠ Gate 通过**；证据分级按工程版 §2.3/§2.4
> 配套图：同目录 9 张 `.dot` + `.svg`；逐条锚点见 [system-model.evidence.md](./system-model.evidence.md)

---

## P0 架构阻断：不修就过不了自己定的 Gate

| # | 问题 | 证据 | 为什么是 P0 |
|---|---|---|---|
| A1 | **渲染与解说两侧仍直读 raw tracks/events**，违反 ADR-0006 与架构令 §2.3"消费者只读 versioned WorldState"。编排器侧已修（`make_demo.py:126` 经 `pipeline_entry` 入唯一入口），但 `overlay.py:87,90` 仍自开 `events.json`/`tracks.jsonl`，解说链事实来源仍是 raw events fixture | `main-chain-bypass.dot`；`no_bypass_guard.py` 实跑 `exit 0`，`KNOWN_GAPS` 明确列 `cv/render/overlay.py` 行 [2,90] | T2 的 no-bypass 是第一工程门；门未全绿时下游一切"证据可回源"表述都不成立 |
| A2 | **守卫有盲区，PASS 是被高估的**：`no_bypass_guard.py:41` 正则只匹配 `tracks.jsonl`，而 `teacher.py:145`、`make_demo.py:115` 读的是 `events.json`；`gate6_preview/space_control/fullgame_adapter` 不在黑名单；行 2 的命中其实是 docstring | `world_model/no_bypass_guard.py:26-41,52,71-72` | 一个会漏报的门禁比没有门禁更危险——它给出虚假的 PASS |
| A3 | **"唯一 writer"名不副实：事实上有 5 个 FrameState 写入者**。`state_builder` 是唯一用 pydantic 落盘的，但 `attention_cone:57-63`、`graph_builder:75,87,112`、`ball_possession:114-119`、`space_control:67-73` 各自读改写同一 JSONL 并追加 schema 未定义字段（`edges`、`ball.confidence`、`space.grid/note`） | `module-world-model.dot`；`world_model/schema.py:101-111` 未定义这些字段 | ADR-0006 的精神被破；schema 外字段无法被校验，也无法被撤回 |
| A4 | **合同层三件套在生产代码里不存在**：`StateRef` / `EntityRef` / `occurrence_id` 全库自有 py 仅 `tools/gold/extract_heldout_points.py` 一处命中；`state_builder.py:123` 仍写 `frame_id=int(t*100)`（缺口合同 §2 明令禁止），且不输出 `seg_id` | grep 实测 + `world_model/state_builder.py:122-127` | 没有稳定键，claim→证据→画面→解说就无法共用同一 occurrence；V0"100% 可回源"必然 FAIL |
| A5 | **WindowRaceEnvelope 零实现**，而它是本轮唯一的产品级增量（"球先到还是防守先到"）。`counterfactual/`、`agents/player/` 目录仍不存在 | 架构令 §5/§6；文件系统实测 | Hero 的 5–10s 与 10–14s 两个槽位没有内容可播；T3 卡无法开工 |
| A6 | **claim 纪律是一套平行离线子系统**：`agent/commentator/hero/`（templates/gatekeeper v2/withdraw/variants/duration）功能真实且有单测，但 `agent.py`、`runtime/`、`tools/` 无任何入口触达；生产 LLM 路径输出裸 `{t,text}`，`discourse` 只会是 `O`/`D`，`S`/`F` 从未产出，`evidence_refs` 键在 `agent/` 内不存在 | `module-agent-narration.dot`；`hero/templates.py:24-66`、`agent.py:28-31` | 方案 §10 的杀手锏是"会撤回"。撤回逻辑没接线 = 现场演示不出来 |
| A7 | **`bus/default/*` 全仓无人写入**：工具 Lambda（`aws/tool-lambdas/_common.py:3-7`）与云端 worker（`worker.py:48`）都读它，但没有任何代码写 `bus/`（只有 `staging/{job}/`）→ 四个工具恒返回空默认值，而前端 `index.html:106` 宣称实时检索 | `module-aws-delivery.dot` | V10 要求"Agent 实际 invoke + 输出"。当前 invoke 出来的是空数据装出来的样子 |
| A8 | **双层 RAG 运行时不可达**：14,831 chunks 向量层 + LightRAG 图层 + 2057 节点 KG 全是离线产物，唯一接缝 `similar_plays.py:16-22` 打的 `KB_API_URL/search` **在仓库里没有任何服务端实现** → 永远降级到本地 fixture 字符重合 | `module-kb-flywheel.dot`；`knowledge_base/scripts/` 内 `fetch_*_search` 是出向抓取 | "数据运用"是评分项；把离线语料说成已接入 RAG 会被现场追问击穿 |

## P1 真相纪律违规：方案自己立的规矩，代码在破

| # | 问题 | 证据 | 后果 |
|---|---|---|---|
| T1 | `unknown` 被压成 `false`：`schema.py:82 possession: bool = False`；`ball_possession.py:119`、`player_agent.py:71`、`value.py:21`、`space_control.py:42`（还把 REF 当客队计入压力） | 缺口合同 §6.3-6.4 持球四态 | "没有证据"被当成"确定没有"，是 G2 矛盾帧归零的直接障碍 |
| T2 | **旧持球人沿用**：`ball_possession.py:115 possessor or last_holder`，无 TTL/reset/cut 失效；并列时 `max()` 依赖集合迭代序 | 审计 §4.3 第 3 条 | 历史 742 帧里 149 帧球点空但 possessor 非空、248 帧 possessor 不在当帧球员内 |
| T3 | **单位混用且同名**：`schema.py:27` 英尺 / `:36` 像素 / `:75` 英尺；`state_builder.py:94-99` 把 px/0.12s 写进无单位的 `velocity/speed`；`graph_builder.py:7-10` 150px 当半场；`Orientation` 声明球场系却填画面角（`attention_cone.py:35`） | 合同禁 `court_xy`/`court_m`/`image_xy` 同字段名 | 米制 claim 与秒级 margin 全部不可信；V2 几何门无法申报 |
| T4 | **规则分冒充概率**：`player_agent.py:74-99 rule_policy()` 输出字段名 `p`；`MAST-log.md:1039` 声称 gatekeeper v2 会过滤 probability 字段，而 `gatekeeper.py:105-130` 里没有该过滤 | ADR-0004；词表 L12-14 | 文档与代码互相背书了一个不存在的保护 |
| T5 | **未来事件可进当前状态**：`state_builder.py:82-85` 用 `abs(event_t - t) <= 2s` 挂事件（双向），T0 之后的结果能倒灌 | 架构令 §2.2 双时间轴 | future isolation 负例必挂 |
| T6 | **PlayerAgent 过不了自己产的数据**：`player_agent.py:102-115` 要求 `ball.source == "orange_blob"` 且 `confidence>=0.5`，但 builder 写的是 `cv_track` 且 schema 无 `confidence` 字段 | 审计 §4.4 | 链A 与链B 的字段约定已经分叉 |
| T7 | **禁语靠提示词而非架构**：`SOUL.md` 规则 1、`agent.py:31`、`official_metric.py:12,28` 全是 prose；且 `SOUL.md` 的输出示例自己编造了 `xFG% 0.42` 与球员名作为模仿模板 | 架构令 §2.1"禁编造是架构性质" | 模型可以照抄示例里的假数字；V7 错误数字拦截率无从保证 |
| T8 | **删除禁令被代码违反**：`ball_possession.py:83` 起 ffmpeg 临时 JPEG 后立即 `unlink`，失败样本无法保留；`hero/duration.py:15,34` 与 `tests/test_num_guard_frozen.py:52-55` 在"只读"路径里 mkdir/写文件 | `AGENTS.md` §六-2 | Gate 命令不能带删除副作用；审计路径不该写盘 |

## P2 一致性漂移：两份 10-06 方案互相矛盾，审计文档自己也过期了

| # | 冲突 | 两处口径 |
|---|---|---|
| D1 | AWS 是否属于交付 | `docs/specs/2026-10-05-黄金回合纵向切片.md` §6-7"不做 AWS 部署交付，三栈保持 synth 全绿" ⟷ 架构令 §11.1 与工程版 V10 把"CloudFront 可访问 + Agent 实际 invoke + 日志"列为 **P0** |
| D2 | 冠军画面形状 | 黄金切片 US-57 的 20 步（第⑧步 A/B/C 排序、⑬步 Gravity 被拉走）⟷ 架构令 §9.2 的 23s Hero"一结论两证据一限定"，且模式 C 明令**禁止** A/B/C 排名 |
| D3 | verdict 值数 | 工程版 §7.3 四值 ⟷ 架构令 L219 与词表 §3.4 五值（含 `unsupported_action`）⟷ T3 卡写"三值 verdict" |
| D4 | **V 门编号错位** | 工程版 §12 的 V2=身份/V3=WindowRace/V4=撤回，与架构令 §13 的 V2=几何/V3=身份球权/V4=WindowRace 差一格；工程版**没有几何 eligibility 门**；且 G0-G7 与 V0-V10 是两套编号，画图与答辩不可合并 |
| D5 | 降级模式 C 语义相反 | 工程版 §10 C = 只讲可观察（关官方推断、不让 LLM 说话）⟷ 架构令 §11.4 C = 2D + **Teacher**（允许 LLM，关排名与反事实） |
| D6 | 词表冻结了 P0 无来源的 claim | 词表 v1 冻结 C11 必需 `ResponseEnvelope.outcome_bounds`，而 ResponseEnvelope 是 P1 |
| D7 | 回合数口径 | 核验 §6.3"选 1–3 个可回源时刻" ⟷ 黄金切片"本周期只承诺一个回合可信" |
| D8 | 比赛日时钟 | 核验 §6.3（19:50 渲染 + CloudFront）⟷ 工程版 L563（19:45–20:00 只修阻断）⟷ 架构令 §11.3（105 分钟必交 + 15 缓冲） |
| D9 | **审计文档自身已 stale** | `docs/specs/2026-10-06-仓库架构现状审计.md:143` 称 `app.py:17-34` 默认 `ap-southeast-1`、`aws-deploy.yml:35-36` 硬断言该区域；实测 `aws/cdk/app.py:18` 与 `aws-deploy.yml:16,39` 均已是 `us-east-1`。同文档 §6 的"11 个测试文件"、§4.1 的"make_demo 未 import world_model"也已过期 |

## P3 交付与仓库风险

| # | 问题 | 证据 | 建议裁定人 |
|---|---|---|---|
| R1 | **CI 在校验另一个区域**：`aws-ci.yml:14` 默认 `ap-southeast-1`，而 `app.py:18`/`aws-deploy.yml:16` 是 `us-east-1`；`validate_templates.py`/`validate_workflows.py` **不校验 region 与 account** → 错误区域的模板照样 PASS | `.github/workflows/aws-ci.yml:13-20`；`aws/scripts/validate_*.py` | A（T8α） |
| R2 | **CI 与 deploy 账号不同**：CI 默认 `405496568869`，deploy 断言 `766815611718` | `aws-ci.yml:13` vs `aws-deploy.yml:15,38,72,79` | A |
| R3 | **Linux runner 必挂**：`aws/cdk/cdk.json:2` 的 `app` 指向 `.venv\Scripts\python.exe`（Windows 路径） | `aws/cdk/cdk.json:2` | A |
| R4 | **部署链与"不 bootstrap"约束冲突**：`aws-deploy.yml:17,20` 走 codebuild + `cdk deploy`，需要 CDKToolkit 资产角色（`github-oidc-role.template.yaml:88-91` 预设 `cdk-*-deploy/file-publishing/image-publishing/lookup-role`），而参赛者 boundary 会挡（`cdk.json:40-42`）；`aws/README.md:54-55` 还在教 `cdk bootstrap` | 同左 | A + 需向主办方确认 |
| R5 | **clone 不可复现**：权重（`*.pt`）、视频、`artifacts/*`、`vectors.npy`、`lightrag_data/` 全 gitignore；`court_v2.pt`（p50 54.2px）与球检测权重（mAP50 0.923）**没有任何 py 消费者** | `.gitignore`；`module-cv.dot` 权重簇 | 知情即可（体积取舍），但答辩口径要说"本地可跑"而非"clone 即跑" |
| R6 | **`world_model/fullgame_adapter.py` 仍未提交**（`??`），且 `GATEREPORT_T2.md:8` 的"工作树未提交"陈述已过期；该报告宣称的 PASS 证据（demo mp4 9359KB、worldstate 产物）全在 gitignore 的 `artifacts/*` 下 → 报告在仓库内不可回源 | `git status`；`world_model/GATEREPORT_T2.md:14-20` | B（T2 owner） |
| R7 | **`agent/commentator/` 与 `aws/agent-runtime/commentator/` 是逐字节副本**（diff 仅多一个 `.keep`），靠 `sync-code.ps1` 手工同步 → 双份真相，静默漂移 | `aws/sync-code.ps1:9-30` | A |
| R8 | **`skills/` 6 个包与主链双向断开**：无生产代码把它们当库调用；`tools/mm/fix_asr_*.py` import 的是 `tools/mm/` 下的另一份 `pre_annotate` 副本 | `skills/*`；`tools/mm/fix_asr_resume.py:13` | C |
| R9 | **飞轮不自动闭合**：`run_pipeline.py:34`、`fast_annotator.py:31`、`fastprep_pose.py:20`、`golden_retrain.py:13` 全硬编码 FTv3 路径，FTv4 只记在 `golden_data/LAST_MODEL.txt`（仅 `golden_queue` 读）→ 重训后推理权重需手工替换 | `module-kb-flywheel.dot` | B |
| R10 | **机器绑定**：`Path(r"D:\Desktop\NBA AWS")` 出现在 `golden_harvest:26`/`golden_retrain:10`/`golden_queue:16`/`fast_annotator:30`；`RAG_PKGS=D:/Tools/py_pkgs` 出现在 5 个 KB 脚本；`run_batch.sh:7-8` 硬编码 `/d/下载/yuexiu.pem` 与 `PY312`；`teacher.py:162` 硬编码解释器绝对路径 | 同左 | 各 owner |

## P4 安全与合规（只报路径与变量名，不报值）

| # | 问题 | 证据 |
|---|---|---|
| S1 | **已跟踪文件里含 Django superuser 口令字面量**：`tools/cloud/cvat-compose.yml:59`（`DJANGO_SUPERUSER_PASSWORD`，命中 1 处，该文件在 git 索引内）→ 建议轮换 + 改 secret 注入 | `git ls-files --error-unmatch` 确认已跟踪 |
| S2 | **CVAT Postgres `POSTGRES_HOST_AUTH_METHOD=trust` + `ALLOWED_HOSTS='*'`** 暴露在公网主机（:8443 已发布） | `tools/cloud/cvat-compose.yml` |
| S3 | **OSS AK 出现在预签名 URL 的 query string**（`fast_annotator.py:43-58` V1 签名），会进服务器/CDN 访问日志 | 同左 |
| S4 | **Provider 伪装**：`tools/make_demo.py:60-67` 解析 `knowledge_base/.env` 后把 `ZHIPU_API_KEY` 改名注入为 `DEEPSEEK_API_KEY`/base_url（`supervisor/brief.py:126-132`、`probe_two.py:85-91` 同样兜底）→ 密钥来源与模型供应商在日志里不可区分 | 同左 |
| S5 | 多份已跟踪文档含 `token=` / `密码` 字样（`docs/ANNOTATION_GUIDE.md`、`ANNOTATION_PLAYBOOK.md`、`CLOUD_DEPLOY_PLAN.md`、`CVAT标注教学指引.md`、`AUTODL_TRAINING_ENV.md`、`AWS_TEAM_RESOURCE_GUIDE.md`、`docs/audit/*`）——本轮**只确认存在该字样，未逐条判定是否为明文可用值**，需人工过一遍 | `grep -l` 结果 |
| S6 | ✅ 正面事实：`tools/*_env.local`、`tools/deploy_token.txt`、`tools/cloud/cvat_pw.json`、`tools/sso_token.json`、`tools/autodl_pw.txt` **均未被跟踪**，且仓库有 `tools/check_secrets.py` 做守卫 | `git ls-files` 实测为空 |

## P5 本轮无法核验（不得当作已确认）

| # | 未闭合项 | 缺什么 |
|---|---|---|
| U1 | GitHub 服务端真实状态 | `git fetch`/`ls-remote` 连续两日 `schannel: failed to receive handshake`；只有本地 remote-tracking ref 前进 |
| U2 | 任何 Gate 的运行证据 | 本轮未跑 pytest / CDK synth / 视频推理 / 云端 invoke；`artifacts/runs|gates` 在当前 checkout 不存在 → G0-G7 与 V0-V10 一律 `NOT_RUN` |
| U3 | 10/10 packet 的形状 | 字段/粒度/时钟/事件 ID 全 UNKNOWN（核验 §4 L103、§7 L219-223）；官方层必须按"可能拿不到"设计 |
| U4 | `aws/agent-runtime` 副本是否已漂移 | 当前 diff 干净，但无自动校验；`sync-code.ps1` 的 hash 检查未纳入 CI |
| U5 | 历史 742 帧统计 | `REPORTED_NOT_RERUN`，且其 court/ball/official 字段本就自相矛盾（审计 §6.1） |
| U6 | 会话记忆链路 | `chat.py:50-56` 传 `runtimeSessionId`，runtime 读 `payload["sessionId"]` → 推断接不上，需真实 invoke 才能定论 |
| U7 | `_annot` 遗留链与 `cv/` 的取舍 | 三处重复实现（手工4点单应 / zone_of / torso 聚类）已在图上标出，但"哪条是权威"无 ADR 记录 |

---

## 一句话结论

**本轮真正该做的不是再加一个模型，而是把 A1–A8 这八条接上：一条 no-bypass 的真相链、一套能触达的 claim/撤回机制、一个能 invoke 出非空数据的云端接缝。**
P1 的八条纪律违规决定了"证据导演"这个主张是否站得住；P2 的九条口径冲突里，**D4（V 门编号错位）与 D5（模式 C 语义相反）需要主 Agent 当场裁定**，否则渲染层与答辩稿会各自引用一套编号互相打脸。

---

## 附：与同目录 `01`–`06` 报告的关系（并发会话，17:2x–17:4x）

本目录同时存在两份产物，**分工不同，不要互相替代**：

| | `03-structural-problems.md` 等 01-06 | 本报告 `architecture-issues.md` |
|---|---|---|
| 回答的问题 | "会不会让你输"（7 条，赛事一级材料驱动，配 `04` U1-U10 处置） | "代码里哪儿断了"（模块级 file:line + 9 张图） |
| 单位 | 问题 1-7 / U1-U10 / 裁定 A-D | A1-A8 / T1-T8 / D1-D9 / R1-R10 / S1-S6 / U1-U7 |

**⚠ 编号命名空间冲突**：`05-decisions-pending.md` 里的 **A1 / D1+D4 是"裁定选项"编号**，与本报告的"问题 A1（旁路）""冲突 D1（AWS 是否交付）"**毫无关系**。跨会话引用时必须写全："裁定 A1" 或 "问题 A1"。

### 裁定 A1（页面为主）生效后，本清单需这样重排

1. **A7（`bus/` 全仓无人写 → 工具恒空）从 P0 末位升到 P0 首位**：初赛无路演，评委 20:00 后自行打开 CloudFront 页面打分，页面读到空数据就是当场失分。
2. **R5 / R7 / S5 中与 `aws/web/index.html` 相关的部分升为 P0**，处置指向 `04` U1（新增 T12「页面即产品」+ V11「页面自解释性」五道子门）。本报告原先只把页面写成"单文件前端"，**低估了**——这是本清单相对 `03` 问题 1 的实质遗漏。
3. 新增一条本报告未覆盖的 P0：**页面内嵌 Hero 区的 claim trace / 证据抽屉 / 来源徽标目前无任何代码承载**（`index.html` 只有播放器+聊天），属 U1 范围。

### 裁定 D1+D4（停 Omni v5 / 批准 BP-5）生效后

- T8、S4 中涉及自训语音的部分按"10/10 用 Polly + 字幕，Omni 仅作预热音频可选音色"执行；P0 全绿前不重启 GPU 训练。
- **必要配套是内容寻址缓存**（`04` U9：`hash(claim_id, template_id, template_version, voice_id)`，赛前预生成约 120 条）。没有缓存，"当日切音色"就是无回退路径的现场赌博。
- BP-5 攒批 commit 已批准 → 本报告的 **A4（StateRef/EntityRef 缺失）与 T1/T3（unknown 压平、单位混用）从"待排期"变为"正在修"**，复核时先看 `world_model/schema.py` 是否已出现 v2 shadow。

### 三处互相印证（两份报告独立得出同一结论）

页面缺位（`03` 问题 1 ⟷ 本报告 R5/A7）、official 层默认关闭与"重点呈现"要求相悖（`03` 问题 5 ⟷ 本报告 D7/A8 侧的官方接缝缺失）、claim 纪律未接线（`03` 问题 2 ⟷ 本报告 A6）。

### 未上浮风险（本报告与 memory 记录同一件事）

两项裁定目前**只落在 `05-decisions-pending.md`**，未进 `Handoff+对话记录.md`、`docs/adr/`、`agent/DISPATCH.md` 与冠军方案 §14.1 的 T 卡表。只读 `AGENTS.md` + Handoff 的会话不知道这两项裁定，会继续按旧口径推进。落地动作在 `05` 文末「裁定后的落地清单」，**需另行批准写入授权范围外的文件**。
