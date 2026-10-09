# GATE_LEDGER — 审计线唯一台账（v0，2026-10-06 03:3x 建立）

> 维护者：审计/验收线 Agent（合同见 `docs/specs/2026-10-06-审计线自主迭代SelfPrompt.md`）。
> 规则：状态只能是 `PASS/FAIL/NOT_RUN/DEGRADED`；存在/接入/Gate通过 三层不可互换；**禁追认旧 run**（测试后调参=新版本）。
> 与主Agent分工：主Agent MAST 做状态板汇总（自我报告），本台账只记**亲手复核过的证据**；两者冲突时以本台账为准并当轮上报。

## 1. T0-T11 任务卡状态（架构令 §14.1）

| 卡 | 优先级/Owner | 状态 | 证据（审计亲核） |
|---|---|---|---|
| T0 Input Manifest | P0/A 主Agent | **PASS（10-07 04:2x 审计恢复并复验）**：主素材经 OSS 拉回 2363,175,097B，SHA256=4e805b04…c00e 与 manifest 一致（字节同源）；t0 verify 复跑 MATCH；标注器首帧 200/255KB 自愈。事故史：10-07 用户批准删除（MAST215）→ OSS UserDisable 3h（§43-15）→ 用户续费恢复 → 审计执行拉回。原 PASS 结构层证据： | 2026-10-06 03:2x 亲手复跑：`t0_manifest.py --verify` 全项 MATCH（主素材 sha=4e805b04…c00e + 四产物哈希链）；pytest test_t0_manifest 5/5。边界：exam_side=unknown 待抽签、packet 未到 official 关闭——待正式素材后须重跑 |
| T1 Episode+Gold | P0/B+C 标注线 | **draft 落盘+预检纪律全绿（10-08 09:5x 审计预检）；正式 gold 待人工复核** | cand4 冻结件亲核：schema=nba.gold_episode.v0、**source SHA=T0 主素材链一致（4e805b04…c00e）**、状态=WORKING_FROZEN_agent_待用户否决（用户一词可改 cand5，管线仅改配置）、无模型预填、9时点+9帧齐。校验器正反例双验亲跑：正例 PASS（9时点/27球员/45球场点），反例三处精确拒绝（超范围队名LAL/猜名申京/话语类型非ODSF）——**unknown 不猜纪律=校验器强制**。9tp draft 亲读：draft_mode=agent-assisted-v1 自我声明不得当人工金标/gold_role=demo_input/source SHA 回链 T0（4e805b04…）/unknown 全程不猜/比赛时钟 1:1 三重跨帧证据——纪律全绿。**🟡 集成缺口：gold_9tp/v1 schema 与 validate_gold(nba.gold_episode.v0) 不兼容（干跑 TypeError）**——人工复核回写需格式转换或校验器扩展。剩余：人工复核 draft→正式 gold → 届时审计抽验 |
| T2 Sole Builder | P0/B self-loop(conv-0321) | **PASS（切片1·结构层，独立复核 10-06 03:5x）** | 审计亲跑：①make_demo.py:126 `from world_model.pipeline_entry import build_worldstate`（进程内 import）②`world_model/no_bypass_guard.py` 亲执行 exit=0（干净5/已知缺口1=overlay归T5/新违规0）③±2s 泄漏已根治（state_builder.py:113 严格 as-of `0<=t-e_t<=窗`）④pytest tests/ 全量 **33/33**。**二次更新 10-07 11:5x：BP5 v2 shadow 已落地入库（969dc5065，第③步+BP5+T6 合并收口）——审计亲验 state_builder.py:175 保留 frame_id=v1兼容、L177 起 state_ref=StateRef 为权威（姊妹审计 A4 设计性修复）、schema.py 引入 StateRef；**BP5 前更新(10-06 13:5x)：攒批 8eeca746 入库审计亲核。仍余：既有 run worldstate.jsonl 旧版待重建；narrate fixture 迁移归 T5/T6；overlay 缺口归 T5 |
| T3 WindowRace P0 | P0/B self-loop | **实现入库+测试级验收 PASS（10-07 04:3x 审计亲跑）** | 37ec779e（842行）；pytest test_window_race 亲跑 **14/14 双跑无flake**：确定性replay hash/重叠→indeterminate禁最佳/insufficient保留原因/future隔离/五值verdict合同/guard band 双向判定/unsupported abstain/联合情景绑定（禁极值拼接）/**cand4 冻结episode实弹envelope**+gold bundle schema。整卡 Gate 仍待：冻结 run 的 envelope 产物+三指标分报（§14.3 测试≠整卡） |
| T4 Claim/Withdrawal | P0/C+A | **实现入库+六类撤回测试级 PASS（10-07 04:3x 审计亲跑）** | fef67a97（1021行）；pytest test_claim_graph 亲跑 **9/9**：**架构令§8 六类撤回全覆盖**（future隔离/走廊证据移除/几何失效/身份遮蔽/假设扰动/官方join歧义）+撤回纯函数幂等+CLI episode/gold 产物 |
| T5 Timeline/VisualSpec | P0/C+B | NOT_RUN | — |
| T6 Narration/TTS | P0/C | NOT_RUN | 训练/解说语音Agent 推进中（三verdict模板路由/数字守门） |
| T7 Official Adapter | P0/A 知识库线 | NOT_RUN | G5 合同态：packet 未到，official 显式关闭；api.nba.cn 仅 rehearsal 标签 |
| T8α AWS 探针 | P0/A 主Agent+子Agent | **PASS（历史性证据）**——⚠️试炼账号 09:00 全清（数据地图 v1），CloudFront/栈随之消失；**比赛账号到手须按 runbook 重部署+重取证**，届时审计复测 | CDK 三栈 CREATE_COMPLETE 一次成功（IAM 卡点经 NBAWS_IMAGE_SOURCE=ecr 开关绕行）；**CloudFront https://d93lj63gvn208.cloudfront.net/ 审计亲测 HTTP 200/10862B/0.71s**（本机直测，非转述）；架构裁决=ecr=部署/codebuild=CI |
| T8β 内容接入/V10 | P0/A | **DEGRADED（2/4 绿）** | ✅us-east-1 部署+✅CloudFront 外网可访问（均独立复核）；⏳Agent 实际 invoke、⏳日志/输出——A 线待办（MAST 155轮后），补齐后审计复核 V10 全项 |
| T9 E2E/Degrade | P0/A+B+C | NOT_RUN | 10/8 |
| T10 ResponseEnvelope | P1 | NOT_RUN | 仅 10/8 中午 P0 全绿才排 |
| T11 Demo/Q&A | P0/C | NOT_RUN | 10/9 |

## 2. G0-G7（WorldState 合同）

G0/G1/G2/G3/G4/G6/G7 = **NOT_RUN 或 DEGRADED**（配套②§6.2：当前 checkout 无 artifacts/runs 产物、无 RunBundle/GateReport）；G5 = **NOT_RUN**（正式 packet 缺席，official 层显式关闭）。唯一例外：T0 的 run_manifest.json 使 G0 的"输入可定位"具备**单点结构证据**（非整 Gate PASS）。

## 3. V0-V10 预注册验证（架构令 §13）

**V4 WindowRace 合同 = 测试级 PASS（10-07 04:3x）**：①同输入确定性 replay hash ②联合情景枚举绑定 ③区间重叠输出'最佳路线'=0 ④六类撤回——23/23 亲跑双跑无flake（test_window_race 14+test_claim_graph 9）。边界：测试级见证；整卡 PASS 仍需冻结 run 的 envelope/gold 产物与分报。其余 V 项 = 目标未运行。V2 候选门数值（reproj ≤8px/edge ≤15px/foot ≤0.60m）为待确认提案，非官方标准。V4/V7/V8 见证由审计线在对应 Gate 跑测时执行；**测试后调参只能产生新版本，不得追认**。

## 4. 红线扫描最新结果（2026-10-06 03:5x Round 6；Round 5 实际时间勘误：原记 04:4x 实为 03:4x）

| 项 | 最新状态 | 判定 | 证据 |
|---|---|---|---|
| **teacher.py xfg_est 契约**（Round5 🔴） | **已闭环 ✅**——三层钉死：L84 schema 恒null声明 + SYSTEM 规则②'amend + L126 话语纪律兜底函数（LLM 填了数值也钉死） | PASS（审计亲读源码确认，非转述） | grep+精读 teacher.py L6/84/92/126 |
| calibrated_probability | 全库零出现 | ✅ PASS | Round 5 grep（无新代码引入） |
| 官方指标冒名 | player_agent L120 诚实 N/A ✅；value.py 内部 `gravity`/`mate_gravity` 装 proxy 值；**T4：gatekeeper.py 无 probability 字段过滤**（N17 属短语级，24/24 仍有效；MAST 声称的字段级保护不存在） | 🟡 命名卫生+🟡 字段级防线待建（归卡3/T6） | Round5 精读+Round14 亲验 gatekeeper 源码 |
| 主链 no-bypass | **A2 已修复（10-08 02:3x a027550eb）——审计复核通过回 PASS**：正则扩 `tracks\.jsonl\|events\.json`+四模块入 CONSUMERS+KNOWN_GAPS 诚实登记 teacher.py（归属 T4 迁移后切除）。修复后守卫审计亲跑：**干净7/已知缺口3（overlay归T5/teacher归T4/fullgame_adapter）/新违规0=PASS** | ✅ PASS（Round 35 复核闭环） | 亲跑守卫+读 KNOWN_GAPS 实现 |
| future/hidden 泄漏 | **±2s 已根治**（state_builder.py:113 严格 as-of）；主Agent 132轮报 155/742 帧未来事件移除 | ✅ 修复确认（155 帧数字为主Agent自报，审计已核代码路径；帧级复跑归 V1 正式 Gate） | 亲读源码 |
| 密钥入库 | **🔴 S1 新泄密**：`tools/cloud/cvat-compose.yml:59` DJANGO_SUPERUSER_PASSWORD=NbaCvat2026!（云CVAT管理员口令）已跟踪+已推送（10-04修复时未入库，后被补交）；S2：CVAT Postgres trust+ALLOWED_HOSTS=* 公网暴露。S5 排查：LTAI/token 等已知大值其余零命中 | **🔴 已上浮（§43-9）**：用户侧轮换口令为根治+改 secret 注入；历史 purge 可选 | git grep HEAD 亲验 |

## 5. 独立复核日志（只记亲手跑过的）

- 2026-10-06 03:2x（Round 4）：t0_manifest --verify 全项 MATCH；pytest test_t0_manifest 5/5 + test_world_model 12/12。
- 2026-10-06 03:4x（Round 5，原误记 04:4x）：话语纪律扫描 v1 四项全量；产出 🔴 teacher.py xfg_est + 🟡 value.py 命名；确认 ±2s 未修（当时）。
- 2026-10-06 05:4x（Round 7）：卡3增量红线扫描（variants/templates/hero_gate）零硬编码名/零构造数字/零概率官方违例；hero 套件按其约定亲跑（cd agent && python -m tests.test_hero）**19/19 PASS exit=0**。**测试双约定备忘**：tests/=pytest（35 passed+1 known skip）；agent/tests/=自带 runner 脚本（直接 pytest 收集=0，须按其文档字符串调用）——防未来审计误读。
- 2026-10-06 07:5x（Round 8，主Agent 141轮点名复核）：①数字守门v2×标注线冻结集亲跑 **24/24=100%（V7线≥90%）exit=0**（冻结集 artifacts/gold/narration_guard/num_cases.jsonl 未改）②端到端样例 hero_demo 亲跑 exit=0，四 verdict 模板话语正确；输出审计：`role:demo_input`×2（反自证合规）、话语仅 O/D（F 关闭/S=P1，符合 packet 前诚实态）、withdraw 撤回字段在。T6 齐装判定与卡3自报一致。⚠️测试约定再次生效：test_num_guard_frozen 亦为自带 runner（cd agent && python -m tests.test_num_guard_frozen）。
- 2026-10-06 09:5x（Round 9）：①C线 claim 词表冻结稿（docs/specs/2026-10-06-C线claim词表与三verdict解说模板.md）亲读——O/D/S/F 四类+calibrated_probability 恒null 入总则+forbidden_phrases（"空了！"/谐音猜名/伪精确秒数）+status 三态降级 = **PASS（显示层纪律闸门高质量落地）** ②pro_annotate 产物抽查：counterfactual_pro.json 含 VLM 概率（alternatives.probability=0.45/0.4/0.3）、space_gravity.json 含 gravity_rank（自算 proxy 模仿官方方法论）——**均无 role/not_for_display 标记** → 🟡 建议 annotate 线补源标记 + 卡2 RAG 索引加 probability/xfg_est 过滤（显示层有词表闸门，故非🔴）。
- 2026-10-06 11:5x（Round 10）：基线 t0 MATCH + pytest 35p/1skip。**R9🟡回应复核闭环**：卡3 §52 核对"T6 防线天然免疫"（守门器 N17 获胜概率拦截=我 Round 8 亲跑的 24/24 冻结集证据；变体库构造性无数字）——与审计判定一致，PASS。源头修复仍开放（annotate 线补标记/卡2 RAG 过滤，等其管线落地时审计跟进）。正面观察：boot5 referee 一键链写入 val 纯净纪律（pseudo 全进 train/val 纯人工集）= 10-04 审计 R5 泄漏风险在数据设计层被遵守。
- 2026-10-06 13:5x（Round 11）：基线 t0 MATCH+pytest 35p/1skip；**攒批入库独立复核 PASS**——8eeca746 亲核（23文件+1318/-15 含 teacher/value/T0/守卫/metamorphic）+ 入库后 no_bypass_guard 复跑 exit=0（干净5/新违规0）。同期 AWS 探测突破（主Agent 155轮：WorkloadRole 白名单 Sonnet4.6+Qwen3-VL-235B、SageMaker Job 通道成立、S3/CloudFront us-east-1 通、g5b 验证作业 InProgress；CDK CreateRole 仍卡）——T8α 的 CloudFront 侧现实验证归 A 线，审计待其产物后复核 V10。R4 目验双标准推荐（cand5 vs cand4）仍待用户一词冻结=T1 解锁键。
- 2026-10-06 13:5x（Round 11 续）：push 通道 4 连败挂起（直连 schannel/HTTP1.1/代理7897×schannel+openssl 全部 TLS 失败；Clash curl 200 但 git 握手被切）——本地 commit 链安全待推（Round11+本条），下轮 cron 自动重试；若下轮仍败上浮🟡网络红线（影响全队 GitHub 同步）。
- 2026-10-06 15:5x（Round 12）：基线 t0 MATCH+pytest 35p/1skip；**CloudFront 亲测 200**（V10 第2项独立证据）；push 闭环（远端=本地 9f80ca33，上轮挂起解除）。跨线观察：训练/解说语音Agent **终局诚实收档**（referee 两试 FAIL 证据链全+FINAL_REPORT+循环自删+4090 可关机）——诚实失败归档符合 §14.3 Done 定义；H800 卡4 双链（m-pose✅→MB150ep→BALL50ep 排队）+Roboflow 四数据集落盘。
- 2026-10-06 17:5x（Round 13）：T1 基础设施独立核验全绿（冻结件 schema/SHA链/诚实状态/无预填 + validate_gold 正反例双验）。同期：v5 新王（锁定场44.1%超v4）、H800 批次2收官（REFEREE 0.987 清债/SHOTTYPE 99.6%/BALL2 0.921/COURTKEY 0.696）、T3 WindowRace 子Agent 在途（counterfactual/ 未落盘，MAST 定为下轮首动作验收）、标注器 v2 修坐标映射偏移。⚠️MAST 内部时间标注超前墙钟（179轮标 10-07 01:1x vs 实际 10-06 17:49），以审计墙钟为准记录。
- 2026-10-06 19:5x（Round 14，本台账最重要一轮）：姊妹审计（docs/architecture/2026-10-06/，worktree 快照 f4274ee0）交叉复核——三项亲验实锤：🔴S1 cvat-compose 口令入库、🔴A2 守卫盲区（**纠正本台账三轮 PASS 认证为 DEGRADED**）、🟡T4 gatekeeper 无字段过滤。S5 已知大值余查零命中。姊妹审计注册为本线权威参考（注意其快照早于主仓 8eeca746，D9/T5 等 stale 项不采信；A3/A4/A7/A8/T1-T3/T6-T8 待逐项复核入账）。
- 2026-10-06 21:5x（Round 15）：基线 t0 MATCH+pytest **68p**/1skip（T3/T4 开发推进+16 测试）。S1/A2 上轮🔴后 2 小时仍无认领动作（口令在 L59、PAT 仍单通道）——卡5/部署侧注意。**T4 实现期预审 PASS**：claims/claim_graph.py（1021行，未提交）红线已内化（L25 明写冒名禁令与 calibrated_probability 恒 null）；样例 claim 用 track_419 不猜名、as_of.builder_version、allowed_phrases O 类话语；JSON 零概率/官方数值命中。等 T4 完成后走 V4/撤回正式见证。
- 2026-10-06 23:5x（Round 16）：基线 t0 MATCH+pytest 68p/1skip（耗时 2.4s→9.4s，测试变重属正常）。**T3 实现期预审 PASS**：counterfactual/window_race.py（842行，未提交）五值 verdict/guard band 0.05s 预注册/联合情景判定/action!=pass→abstain，与架构令 §5 精确对齐。**⚠️卡5 会话停滞 16h**（conv-0321 目录 03:42 后无更新）——A2 守卫修复+BP5 v2 shadow 悬置，升级点名主Agent 派发（Handoff §43-11）。
- 2026-10-07 01:5x（Round 17）：基线 t0 MATCH+pytest **92p**/1skip（T3/T4 开发日测试近翻倍）。**第⑤必读入库消化**（22c1ae9e，GPT6Astra P0复核，SHA16=15349403）：七步实施顺序令=审计基线（①StateRef/unknown/单位/唯一writer→②ClaimGate→③页面读真实RunBundle→④G5/G6分离→⑤同run闭环→⑥两次彩排→⑦10/9冻结）；五处强制修改=新检查项（Fargate无CV/SageMaker仅Training/AgentCore不阻塞基线/S3 pointer唯一权威/目标态PROPOSED）；新验收门 P0-Page~P1-Search 纳入 V 跟踪。V 门编号维持架构令§13（AGENTS.md 已裁定，姊妹审计 D4 争议由此关闭）。A2/S1 悬置 6h+，维持 §43-11 升级上浮状态。
- 2026-10-07 02:3x（Round 18）：用户裁定"1"=§43-11 选项①——A2 修复正式派发卡5（DISPATCH 派发令：PAT 扩 events.json/黑名单补三模块/守卫负例；承接窗口 conv-0130-BP5v2shadow）。修后本线复核回 PASS。基线 92p/1skip。
- 2026-10-07 03:5x（Round 19，T0 断链事件）：t0 verify 首现 MISMATCH（source 视频不存在）。根因查证=**用户批准删除**（MAST 215轮"仅此一项"，D盘 552MB 危急时逐项裁决；非管线误伤；10-05 误伤事件另案在 §23 未结）。OSS 备份完好。影响面：T0 锚定链/MVP 渲染/WindowRace 实弹验证/换料演练均需原片。**选项A执行被阻（03:5x 实测）：OSS 账号 UserDisable——签名URL正确但返回 403 账号禁用页；云端标注器图片链同样 403（302→OSS→禁用），b1 审阅瘫痪。修正 Round19'备份完好'为'备份存在但不可达'。根治=用户阿里云控制台查因（欠费/风控/实名）后恢复或迁云。**同轮：T3/T4 tests 亲跑 92p/1skip 含新增 23 项（window_race 12+claim_graph 11）。
- 2026-10-07 04:0x（Round 19 续·🔴OSS 停用事故）：执行选项A——签名URL构造正确，但 OSS 返回 **UserDisable**（账号级禁用，非网络/签名问题）；连带实测：**云端标注器图片链 403 死**（UI/API 200 活、img 302→OSS 禁用页），b1/b2 团队审阅瘫痪；全部 OSS 资产不可达。垃圾响应 329B 已隔离 $TEMP。**根治归用户：阿里云控制台查停用原因（最常见=欠费，10-05 曾充值过一次）**。同轮：A2 修复仍悬（卡5），S1 口令轮换悬。
- 2026-10-07 04:2x（Round 20，事故闭环）：用户恢复 OSS 后审计执行拉回——2363,175,097B 落盘，SHA256 与 manifest 全等，t0 verify 复 MATCH，标注器 img 链 200 自愈，D盘 54G。T0 回 PASS。**同时存档的运维事实**：OSS 欠费阈值需监控（10-05 充值→10-07 耗尽，b1/b2 预签名直连流量为主因）——建议主Agent 把 OSS 余额纳入 30min 督察探针。
- 2026-10-07 04:3x（Round 21，V4 见证轮）：T3/T4 正式验收（触发=T3 落地）——亲跑 23/23 双跑无flake，V4 四子项+六类撤回全表+cand4 实弹集成全过；按 §14.3 分级记"测试级 PASS"（整卡待冻结 run 产物）。T3/T4 行+V4 段已更新。
- 2026-10-07 05:5x（Round 22）：基线 t0 MATCH+pytest 99p/1skip（+7）。**二次升级：卡5 两窗口全 stale**——原 conv-0321 停滞 26h+，承接窗口 conv-0130（BP5v2shadow）日志停 01:31 且 BP5 零产物（无 schema_v2/shadow 文件）；A2 守卫修复（派发令在卡5 状态行）4h+ 无动作。请主Agent 改派：A2（守卫 PAT 扩 events.json+黑名单+负例，改动小）建议脱离卡5 单独派发；BP5 v2 shadow 等攒批后时代另行排布。
- 2026-10-07 09:5x（Round 23）：基线 t0 MATCH+pytest **113p**/1skip（战术板新线+14 测试）。**新线增量红线扫描 PASS**：tactical_board.py（304行）+http_server.py（160行）零硬编码名/零概率；唯一 Gravity 提及=L284 docstring 明写"official and proxy values remain separate"——纪律自觉良好。新线=⑥必读蓝图实现开工（2d战术板/3d-hero-scene/附件方案融合评审多窗口并发，AWS CI gates 同步）。A2/S1 悬置 8h（维持 §43-18 升级）。
- 2026-10-07 11:5x（Round 24）：基线 t0 MATCH+pytest 113p/1skip（合并无破坏）。**BP5 v2 shadow 落地亲验**：969dc5065（第③步页面RunBundle条件发布+schema v2+StateRef四态+narration_plan）——A4 关闭（state_ref 权威化，v1 兼容保留）。GPT6Astra 附件+三图入库。A2/S1 仍悬（8h+→12h+，PAT L41 未动）。
- 2026-10-07 13:5x（Round 25，稳态轮）：基线 t0 MATCH+113p/1skip。T5 渲染接线未启动（overlay 零 world_model 引用，符合派发状态）；**T1 gold 未产**（episode_cand4 仅冻结件、gold_episodes/ 仅 fixtures——人工 A-2 未开始，是 P0 链当前最大人工依赖）。训练线交接手册入库（70作业/12坑）。A2/S1 悬置 14h+。
- 2026-10-07 15:5x（Round 26，稳态）：基线 t0 MATCH+113p/1skip。训练仪表盘（9面板）入库=内部监控工具非显示主张面，抽查从略。GPU 双姿态作业健康（ep12/27·40，loss 降）；CCTV 验证数据上 S3（g1_seg0-7.mp4+0201 帧 10420）。A2/S1 悬置 16h+。
- 2026-10-07 17:5x（Round 27，稳态）：基线 t0 MATCH+113p/1skip。AWS 合并（on-demand 适配器+run provenance+CI 修复，三冲突解决）；全链迁移评估 47 份入库；主Agent 压缩前存档（126-247 轮+恢复指令）。GPU 双姿态 ~2h 收官后暂停回收。A2/S1 悬置 18h+。
- 2026-10-07 19:5x（Round 28，稳态）：基线 t0 MATCH+113p/1skip。迁移架构升 golden contract；离线解说合同修复（agent.py +76 行纯新增，红线字段零命中）。GPU 暂停令生效（双姿态 Stopped 回收）；NBA 数据线 R12 扩展 114×200。A2/S1 悬置 20h+。
- 2026-10-07 21:5x（Round 30，稳态）：基线 t0 MATCH+113p/1skip。REPORT_BOARD 全量汇报已送达（5ab0809e2），主Agent 尚未回应；A2/S1 维持。训练线：r1c(torch2.5.1) Training 中、回收 32GB 推进、g5 备胎按裁决停。
- 2026-10-07 23:5x（Round 31）：基线双探针照跑。**A2 悬置 28h 超 24h 门槛→产出即用补丁**：artifacts/audits/proposed/a2_guard_patch.patch（PAT 扩 events.json+CONSUMERS 补 gate6_preview/space_control/fullgame_adapter/teacher 四模块）+ a2_guard_negative_test.md（三步验收负例，含 teacher.py 既有行为需登记 KNOWN_GAPS 的注意事项）。任何窗口 `git apply` 一键可修；修后审计复核回 PASS。MAST：SSO 根因链闭合等用户点击 login。
- 2026-10-08 01:5x（Round 32，冻结日）：基线 t0 MATCH；**pytest DEGRADED——test_basketjev_pipeline.py:12 import pandas 无此模块→collection error 中断全套件**（113 测试停跑，回归信号全灭，恰逢冻结日）。修复归 basketjev 线（importorskip 或迁 venv）。同轮：P0 五项修复入库（b396fe7ce，待 GPT6Astra 验收）新增行零概率字段；A2 补丁仍无人应用；S1 仍未轮换。
- 2026-10-08 02:5x（Round 35，三项连夜修复复核）：主Agent 283轮响应用户转发令→属主执行。①pytest 修复复核=**113p+2skip**（9200caf14 importorskip 守卫+ab37858c7 tests/目录约定裁定"三环境共绿/环境专属走各自包"——治本）②A2 修复复核=守卫亲跑 PASS（干净7/缺口3/新违规0；KNOWN_GAPS 登记与我负例文档提示一致）——**A2 闭环**③S1 文件层脱敏复核=compose 改 `${CVAT_ADMIN_PW:?}` env 注入（工作区 M 未提交）——**剩：服务器侧实际轮换+commit+可选历史 purge**。④T1 gold 仍=0（唯一未动）。
- 2026-10-08 03:5x（Round 36）：基线 t0 MATCH+113p/2skip。**basketjev v1 H800 首训收官入库**（113b9ce72，37文件+3618行，连夜链完训）：test 92.43%/macroF1 88.31%/ECE 0.09%（111场107k）；**T0 语义诚实标注=动作起始帧识别非提前预测**（不冒名纪律✅）；game-level split+memmap 隔离（R5 防泄漏✅）；LAYA zero-shot 24.75% 下限对照；红线快扫零命中。S1 脱敏仍未 commit（文件已净）；T1 gold 仍=0。
- 2026-10-08 05:5x（Round 37）：基线 t0 MATCH+113p/2skip；push 闭环。**AWS 试炼账号 09:00 全清**（数据地图 v1：S3 98.66GB→三副本，D盘 37G 镜像完/4090 收割中，47场mp4 唯一副本迁 4090）——T8α/V10 CloudFront 证据标注为历史性，比赛日重部署重取证。macau 四跑根因=系统代理端口拒接→显式直连修复。距冻结线 ~6h。
- 2026-10-08 07:5x（Round 38，冻结线前末轮全功能）：基线 t0 MATCH+113p/3skip。**S3 收割零遗留独立抽查**：D盘镜像 artifacts/aws_recovery_1007/（awsbatch/+recovery_manifest.json）在盘；主Agent 297轮报 125,377 对象 100% 落地+绿色信号（AWS 清空可执行→404 探针→部署块→Portal 重提）。basketjev Day2 套件+V3-B CourtRelationEdge 入库。S1 脱敏未 commit/T1 gold=0 维持。**下轮起进入冻结后只读见证模式**。
- 2026-10-08 09:5x（Round 39，冻结线前末轮）：基线 t0 MATCH；**CloudFront 000=试炼栈清空执行中**（历史性标注兑现）。T1 9tp draft 预检纪律全绿+🟡schema 集成缺口（见 T1 行）。A2 守卫已修（维持 PASS）；S1 脱敏仍未 commit。**下轮起只读见证模式**。
## ★ 冻结时点基线（2026-10-08 11:48，审计亲测四探针）
- t0 verify **MATCH** / pytest **113p+3skip** / no-bypass 守卫 **PASS**（干净7/缺口3/新违规0，A2 修复态）/ S1 工作区 **0 命中**（990340d33 已 commit 脱敏；⚠️git 历史旧 commit 仍含口令，轮换=根治，purge 可选）
- 悬置移交冻结后清单：T1 draft 人工复核 5 项裁决（gold_9tp/v1 校验已过）/ S1 服务器轮换 / T5 接线 / V10 后两项（比赛账号重部署后）
- AWS 试炼栈清空执行中（CloudFront 000）；数据三副本闭环（D盘37G+4090 56G+OSS 76.3G）
- 本线自此转**只读见证模式**

- 2026-10-08 13:5x（Round 41，见证模式①）：**冻结纪律 PASS**——12:00 后 git 零提交；四探针与 11:48 基线零漂移（t0 MATCH/113p+3skip/守卫 PASS/S1 零）。关键路径：等用户 SSO 点击→五步发车（build→push ECR→cdk deploy→canary→Portal 重提）；10-9 彩排依赖环境就位（旧域名 000 空窗持续）。
- 2026-10-08 15:5x（Round 42，见证②）：四探针零漂移（MATCH/113p/守卫PASS/S1零）。冻结后唯一提交 949012c1e（传球目标泄漏抽检台）——**裁定不违规**：改动全在 basketjev/eval 工具+tools/target_audit 独立 UI，产品链（cv/world_model/agent/aws）零触碰，纯 QA 工具新文件。门户三区无变化（配给未到），部署块继续等。
- 2026-10-08 17:5x（Round 43，见证③）：四探针零漂移（MATCH/113p/守卫PASS）。冻结后新增 4 提交全部 `fix(audit)` 域（basketjev/eval+train+tools/target_audit，产品链零触碰）——含用户 audit_001 亲手抓出的球轨迹重建公式 bug 修复，属冻结期允许的"修错误事实"类；**裁定不违规**。门户无变化。
- 2026-10-08 19:5x（Round 44，见证④）：四探针零漂移（MATCH/113p/守卫PASS）。**泄漏抽检终报亲读（用户裁定 24 例）——疑似特征泄漏=0**，我 10-04 审计 R5 数据泄漏风险正式关闭（证据=basketjev/reports/.../TARGET_AUDIT_REPORT.md，用户三轮权威裁定+交叉核验）；副产品=ID 交换硬毛刺 10 例+轨迹断续实锤（跟踪质量欠账入档）。冻结后 11 提交全部 audit/basketjev 域，裁定不违规。门户配给仍未到（明日彩排关键依赖）。
- 2026-10-08 21:5x（Round 45，见证⑤）：冻结后提交 15 个。**02659f191"冻结完整性批①"裁定不违规**——亲验引用关系：已提交 tests/test_visual_spec.py+test_fullgame_adapter.py+守卫 CONSUMERS 均引用所入库模块，缺它们则 clean checkout 上收集/守卫崩=冻结规则明文允许的"提交阻断修复"。**新泄漏发现登记**：队友 CV 线扫描实锤 court_v8s_seg 数据划分泄漏（0.945 不可作泛化证据；初赛 court 主马=court_v2 R2FULL）——与 basketjev R5 关闭案分列，属 court 线（docs/specs/2026-10-08-队友CV线扫描…v1.md 在案）。四探针零漂移（113p/守卫/S1/MATCH）。
- 2026-10-08 23:5x（Round 46，见证⑥）：rebase 吸收远端 3 提交（含 48a0fc7ed CI 可选依赖修复——Round32 发现的 CI 连锁风险正面闭环）；**pytest 跃升 238p+3skip**（basketjev 测试本地复活）。push 再遇网络窗口挂起（本地 commit 链安全）。四探针 MATCH/守卫 PASS/S1 零。
- 2026-10-09 01:5x（Round 47，见证⑦·彩排日）：夜链 6 提交全训练/文档域（产品链零触碰，不违规）。要点入账：**LAYA FT 终局 50.5% vs BasketJEV 91.4%（张量时空编码 41pp）**=技术路线对照证据；JevOmni 12B 解锁中（aria2 16 连 11MB/s，离线 Teacher 就绪在即）；watcher 事故自愈（dawn 误发车→杀进程保 night3+watcher2 文件标志检测+pkill 纪律固化）。push 闭环。彩排仍未开局（门户配给/SSO 未到）。
- 2026-10-09 03:5x（Round 48，见证⑧·夜间）：2 提交不违规（主prompt v2.2/4090 盘点 174G+首批迁移）。四探针 MATCH/238p+3skip/守卫 PASS。门户配给仍未到（03:48 IAB 恢复渲染但三区原样）；H800 B段 12/16→dawn 链健康。彩排待配给。
- 2026-10-09 05:5x（Round 49，见证⑨）：**pytest 首现 6 FAILED——tests/broadcast_graphics/（untracked 在途线，04:16 落盘）**：NaN 守门/mask 绑定/遮挡 ledger/渲染器撤回 6 项合同测试红。归属=T5/T6 图形层在途 P0 补缺（tools/broadcast_graphics/ 实现同分钟落盘，属主活跃），非冻结违规——但**彩排日产品链测试红=V8/V4 撤回主张的依赖面未绿**。见证处置：DEGRADED 记录在案（不阻断在途开发），若今日彩排/提交含此模块须先绿。同轮：omni v9 方案+roster/trackersAB 方案（H800 拉取发车）入库，不违规。
- 2026-10-09 07:5x（Round 50，见证⑩）：**pytest 收集错误复发（第3次，同类）**——tests/quality/test_domain_bdd.py（07:48 在途落盘）裸 import botocore+pytest_bdd → 全套件再被中断；**上轮 6 红状态被遮蔽待重测**。已建立修复模式先例=9200caf14 importorskip（tests/ 约定裁定 ab37858c7 在案）——quality 线照抄即可。四探针余项：t0 MATCH/守卫 PASS；push 闭环（aba53a4f7）。
- 2026-10-09 09:5x（Round 51，见证⑪）：收集阻断持续（第3天，quality 线未接 importorskip）。**broadcast_graphics 直跑精确态：7 failed/43 passed**（测试涨至 50，红线面=NaN/mask/ledger/撤回 未绿）。新入库 547a28986 audit(p0)：同一 Run 闭环裁定合理+本树复验零漂移（14文件哈希等/四负例 REJECT/P0-012 PASS）+sync-code 7 项缺口清单——他线并行审计与卡7 互补，注册参考。v9 判定矩阵定论（2.2563 全场最优，生产切换三条件）。四探针 MATCH/守卫 PASS。
- 2026-10-09 11:5x（Round 52，见证⑫）：稳态——收集阻断第3天（quality 线未接）；broadcast_graphics 7f/43p 不变；t0 MATCH/守卫 PASS。训练线 m7=4绿1跑（court48 复现 0.995 超旧资产 0.986；courtkey 根因=陈旧 labels.cache→隔离重发）。8点验收补完（H800 九件报告+看板 v3）。门户配给仍未到。
- 2026-10-06 03:5x（Round 6）：T2 切片1 独立复核全绿——t0 verify MATCH、pytest tests/ 33/33、no_bypass_guard.py exit=0、make_demo:126 import 实证、teacher.py 三层钉死亲读、state_builder as-of 亲读。三方一致（卡5自报=主Agent 132轮验收=审计亲跑）。
