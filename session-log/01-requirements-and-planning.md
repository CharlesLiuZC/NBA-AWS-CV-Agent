# 01 — 需求澄清与规划（轮 1-6）

> 覆盖：用户首个请求 → 5 份研究文档研读 → 4 个口径裁定 → 规划产出（5 份文档）

---

## 轮 1 — 用户提出规划需求

### 用户原话（逐字）

> 基于附件的文档，围绕这个赛事题目先做规划，非常细化的技术栈文档和PRD
> @`d:\Desktop\NBA AWS\NBA-AWS-CV-Agent-v3.0手册-独立复核与执行增补.md`
> @`d:\Desktop\NBA AWS\深度赛场黑客松-赛事分析与技术实现路径报告.md`
> @`d:\Desktop\NBA AWS\赛事技术需求总目录.md`
> @`d:\Desktop\NBA AWS\人体骨骼与球路预判-全渠道技术检索.md`
> @`d:\Desktop\NBA AWS\夺冠作战手册.md`

> 当前模式：**Plan Mode**（只读探索 + 生成计划，不得修改系统）

### 助手思考要点

1. 处于 Plan Mode，必须"先澄清需求 → 再生成计划"，不得直接动手。
2. 需先读全部 5 份附件，理解赛事规则、技术路线、评分体系。
3. 应同时看工作区现状（是否已有产出、assets 是否到位），避免问出文档已能回答的问题。

### 工具调用

| # | 工具 | 参数摘要 | 结果概念 |
|---|---|---|---|
| 1 | `list_dir` | `d:/Desktop/NBA AWS`（忽略 _corpus/_crawl/_pack 等） | 看到工作区结构：5 份根 md + `_annot/`、`_crawl/`、`_corpus/`、`videos/`、`out/`、`work/`、`scripts/` |
| 2 | `read_file` | `赛事技术需求总目录.md` | 含资源链接清单与附录（附录提到 `_annot/work/`、identity.json 等实际产物） |
| 3 | `read_file` | `深度赛场黑客松-赛事分析与技术实现路径报告.md` | **赛制事实底座**：三个必须、评分构成、时间线、上届教训 |
| 4 | `read_file` | `夺冠作战手册.md` | 48 秒成片 + 交互网页 + 评分工程 + 分工 |
| 5 | `read_file` | `NBA-AWS-CV-Agent-v3.0手册-独立复核与执行增补.md` | **执行基准**：实时链不变量、范围切割、质量门、7 条补强 |
| 6 | `read_file` | `人体骨骼与球路预判-全渠道技术检索.md` | 姿态/轨迹技术弹药库（含 WorldPose 等） |
| 7 | `list_dir` | `d:/Desktop/NBA AWS/minutes` | 会议纪要目录 |
| 8 | `read_file` | `progress.md` | 记录进度 |
| 9 | `read_file` | `HANDOFF.md` | **关键**：v3.0 原文位于 `C:\Users\Charles\.codex\...\nba-aws-cv-agent-v3\`（不在工作区） |
| 10 | `search_content` | `技术路线全景与决策文档.md` 的标题行 | 拿到章节骨架（含 Annotation JSON 总线设计 §3） |
| 11 | `search_content` | `风险-技术解法全景映射.md` 的标题行 | 拿到 S1-S31 风险台账骨架 |
| 12 | `read_file` | `技术路线全景与决策文档.md` §4 部分 | 三层选型细节 |

### 关键发现（梳理出的赛事硬事实）

**三个必须 + 纪律**：
1. GitHub **私有**仓库并完成 Portal 绑定（否则丢 35% 自动评分）
2. 作品发布为 **CloudFront URL**（不认 IP/ALB）
3. 用 **AWS CDK** 部署全部资源
4. Agent 部署到 **AWS 的 Agent 服务**（Bedrock AgentCore）
5. 只用 **us-east-1**（← 后续被用户改判）
6. 录像来源合规；密钥不进仓库
7. **10 月 10 日 20:00 硬截止**（只取 20:00 前最后一次 commit）

**评分**：机器 35（三个必须 + 托管服务多样性）+ 人工 55（标注准确度 + 观感/UX/UI）+ 真球迷问答 4 + 24 秒投篮 6

**时间**：考试视频 **18:00 发放、20:00 截止**（实得 ~110 分钟）；AWS 账号赛前 2-3 天发放（约 10/4-8）

**v3.0 版本口径**：10/7 候选、10/8 冻结、10/9 出发（前份报告的每日门禁表作废）

**上届教训**：第 3-4 名但被扣大量代码分；本届把"AWS 托管服务多样性"直接写进 35 分机器评分

**纠偏**：平台实际提供 Claude(Sonnet) 4.6 + Qwen3-235B；不做全参数微调；音频是加分项非硬性；**官方数据是最大捷径**

### 助手输出（正文要点）

向用户报告：5 份文档已读完，工作区状况已摸清，**发现两处需要用户裁定的口径冲突**，然后一次性提出 4 个问题。

---

## 轮 2 — 提出 4 个待裁定口径

### 助手思考要点

发现的冲突点：
1. **Region**：赛事硬性要求与《技术路线全景》《夺冠手册》都写「只准 us-east-1」，但 10/2 的《v3.0 独立复核》第 5 条建议「直接锁 ap-southeast-1（新加坡）」——**直接冲突，必须用户裁决**
2. **主线**：v3.0 手册强调「现场实时链 + freshness + 禁缓存冒充实时」，夺冠手册强调「48 秒成片 + 交互网页 + 评分工程」——两条主线需分主次
3. **交付形态**：未指定（文档形式、拆分粒度）
4. **读者侧重**：未指定（团队执行 vs 评委自证）

判断：这 4 个问题都是「需求本身不明确/多方案需选择」，符合 Plan Mode 的提问条件。**一次性问完**，不挤牙膏。

### 工具调用

| # | 工具 | 参数摘要 | 结果 |
|---|---|---|---|
| 13 | `ask_followup_question` | 4 个问题（Region 口径 / 主线取舍 / 交付形态 / 读者侧重），带选项 | 用户逐项作答（见轮 3） |

**问题原文**：
- **Region 口径**：技术栈文档与 PRD 以哪个为准？选项：① 一律 us-east-1 ② 主 us-east-1 + 新加坡备选 ③ 一律 ap-southeast-1
- **主线口径**：v3.0 实时链 vs 夺冠手册评分工程，文档主线怎么定？
- **交付形态**：两份独立文档 / 一份规划总纲 / 拆成多份 / 再加 README 摘要
- **读者侧重**：团队执行 / 评委自证 / 两者兼顾

---

## 轮 3 — 用户裁定四口径

### 用户原话（逐字，来自 question_answer）

> **region**：一律 ap-southeast-1(以最新复核文档为准，全部资源锁新加坡（风险：可能违反赛规「三个必须」）), `D:\Desktop\NBA AWS\NBA-AWS-CV-Agent-v3.0手册-独立复核与执行增补.md` 以这一份为基准

> **baseline**：v3.0 实时链为硬约束，评分策略为产品层(PRD 的功能/非功能需求以 v3.0 的实时不变量为准，评分工程（35 分自检、爆款点）单列章节)

> **deliverable**：拆成多份(技术栈 / PRD / 数据契约(schema) / 门禁与验收 各一份，互相链接)

> **audience**：团队执行为主(含模块 Owner、每日门禁 D1-D8、分工、Runbook、可勾选验收表)

### 助手思考要点

四口径全部明确。关键判断：
- Region 用户**明知违反赛规仍锁新加坡** → 我的文档**必须显式记录该风险 + 给回退判定条件**，不能悄悄埋掉
- 交付形态"拆多份 + 互相链接" → 需要一份**索引文档**统管口径，避免四份文档各说各话
- 团队执行为主 → 门禁/分工/Runbook 要落到"可直接照做"的颗粒度

### 工具调用

| # | 工具 | 参数摘要 | 结果概念 |
|---|---|---|---|
| 14 | `read_file` | `技术路线全景与决策文档.md`（offset 148, limit 200） | 拿到 Annotation JSON 总线详细设计与三层职责 |
| 15 | `read_file` | `风险-技术解法全景映射.md`（offset 180, limit 90） | 拿到 S23/S26/S30/S31 等风险解法 |
| 16 | `read_file` | `NBA-AWS-CV-Agent-v3.0手册-独立复核与执行增补.md`（全文，因上下文被清理需重读） | 复核确认全部关键事实 |
| 17 | `read_file` | `赛事技术需求总目录.md`（limit 120） | 资源清单 |
| 18 | `search_file` | `*v3.0*` 递归搜索 | **仅命中 1 份**（复核增补），确认 v3.0 原文确实不在工作区 |
| 19 | `search_content` | `夺冠作战手册.md` 的 `三个必须|us-east-1|评分|机器分|人工分` | 评分细节 |
| 20 | `search_content` | `深度赛场黑客松报告.md` 的 `赛规|硬性要求|必须|评分|奖项|Phase` | 赛规条款 |
| 21 | `read_file` | `深度赛场黑客松报告.md`（offset 45, limit 50） | 赛规"三个必须"原文 |
| 22 | `search_content` | `技术路线全景.md` 的标题行 + us-east-1 | 章节 + 区域口径 |
| 23 | `read_file` | `技术路线全景.md`（offset 18, limit 92） | 总览与核心抽象 |
| 24 | `list_dir` | `scripts/` | 脚本资产 |
| 25 | `list_dir` | `work/`、`out/` | 取流链路产物 |

**v3.0 原文缺失的确认过程**：全盘 `search_file *v3.0*` 只命中复核增补一份 → 判定 v3.0 原文不在工作区 → **文档必须自洽重建这些口径，并把"待向 v3.0 原文取证"的条目单独列表，不能假装已核实**。

---

## 轮 4 — 生成规划

### 助手思考要点

架构选择：**"一条 SSOT 数据契约 + 四份互链文档"**——先定 Annotation JSON schema，因为它被其余三份共同引用；再按层写技术栈、按需求写 PRD、按验证条件写门禁。

关键权衡：
- 证据分级标注（`【已核实】/【本工作区实测】/【待取证-v3.0原文】/【推测】`）→ v3.0 原文缺失是最大不确定源，**宁可留白也不编造**
- Region 风险显式化为 R0 级条目 + 回退触发条件 + 文档同步清单
- 勘误表前置（7 条已证伪结论），防错误互相传染

### 工具调用

| # | 工具 | 参数摘要 | 结果 |
|---|---|---|---|
| 26 | `plan_create` | 完整规划：4 份文档 + 1 份索引、每份章节骨架、技术栈选型表、实现思路、Agent Extensions | 计划生成，等待用户确认 |

### 规划核心内容（摘要）

**交付物**：`docs/` 下 5 份文件
- `README.md` — 索引导航 + 口径声明（v3.0 唯一基准 / Region / 证据约定 / 待取证清单入口）
- `DATA_CONTRACT.md` — Annotation JSON 总线 schema（SSOT）
- `TECH_STACK.md` — 九层技术栈定稿
- `PRD.md` — O1-O4 需求 + 实时链不变量 + 评分工程
- `GATES_ACCEPTANCE.md` — Gate 0 + D1-D8 + Runbook + 验收表

**架构关系图（mermaid 已写入计划）**：
```
README → DATA_CONTRACT → TECH_STACK / PRD → GATES_ACCEPTANCE
```

**五条契约不变量**（规划中已定义）：
1. `z_state="unknown"` 的球禁止映射地面坐标/画轨迹
2. 无法判定的量一律 `null` + `*_src` 空，禁止猜值
3. `stale=true` 禁止进展示与解说
4. 转场即 track reset，track_id 只在 segment 内有效
5. `run.badge` 一等状态，REHEARSAL/FINAL_ACCEPTANCE 视觉不可混淆

**TodoList（6 项）**：docs-index → data-contract → tech-stack → prd → gates → cross-audit

---

## 轮 5 — 用户确认计划

### 用户原话（逐字）

> 接受计划并立即开始

### 助手思考要点

进入执行模式。执行顺序按依赖链：README（口径先立）→ DATA_CONTRACT（SSOT）→ TECH_STACK → PRD → GATES → 交叉审计。

### 工具调用（本阶段）

| # | 工具 | 参数摘要 | 结果 |
|---|---|---|---|
| 27 | `list_dir` | `_annot/` | 看到 `batch_state.json`、`work/`、`runs/`、`out/`、`spatial/`、`dataset/` |
| 28 | `read_file` | `_annot/work/tracks.jsonl`（前 3 行） | **确认格式**：`{frame, t, players:[{id,bbox,conf,kpts17}]}` |
| 29 | `read_file` | `_annot/batch_state.json`（limit 50） | 117 个窗口统计，mean_players 8-12，部分 valid=0 |
| 30 | `write_to_file` | `docs/README.md` | 索引 + 口径声明（v3.0 基准 / Region 风险 / 证据分级 / 术语表） |
| 31 | `todo_write` | docs-index 完成 → data-contract 进行中 | — |
| 32 | `write_to_file` | `docs/DATA_CONTRACT.md` | Annotation JSON 总线 v0.1 定稿 |
| 33 | `todo_write` | data-contract 完成 → tech-stack 进行中 | — |
| 34 | `write_to_file` | `docs/TECH_STACK.md` | 九层技术栈（版本锁定/许可/降级/Owner/勘误表） |
| 35 | `todo_write` | tech-stack 完成 → prd 进行中 | — |
| 36 | `write_to_file` | `docs/PRD.md` | O1-O4 + NFR-1~7 + 降级链 + 评分工程 |
| 37 | `todo_write` | prd 完成 → gates 进行中 | — |
| 38 | `write_to_file` | `docs/GATES_ACCEPTANCE.md` | Gate 0 十项 + D1-D8 + Runbook + 验收表 |
| 39 | `todo_write` | gates 完成 → cross-audit 进行中 | — |

---

## 轮 6 — 交叉审计

### 助手思考要点

5 份文档已产出，但文档中引用了大量工作区证据（数字、路径）。**必须核实这些引用是否真实存在**，否则文档会传播错误。
判断：这属于"跨多文件/多目录的探索性任务"，适合用 code-explorer 子代理（避免主上下文膨胀）。

### 工具调用

| # | 工具 | 参数摘要 | 结果概念 |
|---|---|---|---|
| 40 | `task`（code-explorer） | 核验 11 项：`identity.json`、`features_all.csv`、`pose_finetune/best.pt`（mAP 数字）、`dataset` 计数、`spatial/` 产物、videos 数量、_corpus 数量、yolo_export、_crawl/_pack 计数、tracks.jsonl 格式与采样率、docs 文件 | **8 项一致 + 3 项需修正** |

**审计结论**：
- ✅ 一致 8 项：videos 51 个 mp4、_corpus 10,818 jpg、tracks.jsonl 格式与 2Hz 采样、identity.json 6 人 HITL、etc.
- ⚠️ **需修正 3 项**：
  1. **mAP 精确值**：Box mAP50 = **0.847** / Pose mAP50 = **0.837**（原引 0.85 是四舍五入）
  2. **数据集计数**：pose 数据集实测 **1280 train / 270 val**（原引 1318/232 来自旧文档）
  3. **路径歧义**：`features_all.csv` 实际在 `_annot/batch/`（非 `_annot/work/`）；`identity.json` 在 `_annot/work/`
- ➕ **额外发现**：`_annot/spatial/` 有 `H_wld2px.npy`（世界→像素单应）、`spatial.jsonl`（182KB，含 `court_xy_ft`/`zone`/`is_three_candidate`）、`minimap/` 8 帧、`court_kpt.pt`

### 助手回应（修正动作）

执行 4 处 `replace_in_file` 修正 `DATA_CONTRACT.md`、`TECH_STACK.md`、`GATES_ACCEPTANCE.md`，并在 `docs/README.md` 变更记录登记审计结论（v1.1）。

### 产出

`docs/README.md`、`DATA_CONTRACT.md`、`TECH_STACK.md`、`PRD.md`、`GATES_ACCEPTANCE.md`（5 份，全部完成并交叉审计修正）

---

## 阶段小结（规划期）

| 维度 | 结论 |
|---|---|
| 交付 | 5 份互链文档，口径统一（Region 锁新加坡 + 回退条件已显式记录） |
| 质量保障 | 证据四级标注；v3.0 原文 7 项待取证单列；7 条勘误表前置 |
| 审计 | code-explorer 11 项核验，3 处数字/路径修正 |
| 遗留 | v3.0 原文待取得（外部路径）；AWS 账号未到 |

**助手在阶段末向用户报告**：规划文档体系已全部交付并完成交叉审计，并给出「下一步建议」——按 Gate 0 十项执行，优先取得 v3.0 原文。
