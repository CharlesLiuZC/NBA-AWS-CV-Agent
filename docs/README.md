# NBA×AWS「深度赛场」黑客松 — 规划文档中心

> 版本：v1.0 ｜ 生成：2026-10-02 ｜ 状态：**生效（团队执行基准）**
> 本目录是对工作区 5 份研究文档的收敛与定稿，冲突处以本目录为准。

---

## 1. 文档地图与阅读顺序

| 顺序 | 文档 | 角色 | 一句话 |
|---|---|---|---|
| ① | [DATA_CONTRACT.md](./DATA_CONTRACT.md) | **事实源（SSOT）** | Annotation JSON 总线 schema 定稿——一切模块的输入输出契约 |
| ② | [TECH_STACK.md](./TECH_STACK.md) | **怎么建** | 九层技术栈逐项定稿：选型/版本锁定/许可证/降级路径/Owner |
| ③ | [PRD.md](./PRD.md) | **建什么** | O1-O4 四层交付物的功能与非功能需求 + 评分工程 |
| ④ | [GATES_ACCEPTANCE.md](./GATES_ACCEPTANCE.md) | **怎么验收** | Gate 0 + D1-D8 门禁 + 赛日 Runbook + Owner 分工 + 验收表 |
| ⑤ | [DATA_AND_FEATURE_ANALYSIS.md](./DATA_AND_FEATURE_ANALYSIS.md) | **为什么这么选** | 对标官方 Gravity/Hawk-Eye 29点的数据选型论证 + F0-F4 特征金字塔 + 标注策略（2026-10-02 增补） |

**阅读规则**：
- 新成员：README → PRD → TECH_STACK → DATA_CONTRACT → GATES_ACCEPTANCE；
- 写代码前：先读 DATA_CONTRACT 中你要写的模块的输入/输出段；
- 每日开工/收工：只看 GATES_ACCEPTANCE 的门禁表与 Runbook；
- 任何文档冲突：**DATA_CONTRACT > TECH_STACK > PRD > GATES_ACCEPTANCE**（越靠近数据的事实优先级越高），仍冲突则回到本文件 §2 口径声明裁决。

## 2. 口径声明（全目录统一，任何文档不得违背）

### 2.1 执行基准

**唯一执行基准 = 《NBA-AWS-CV-Agent-v3.0手册-独立复核与执行增补.md》**（工作区根目录）。
其余文档的角色：

| 文档 | 角色 |
|---|---|
| v3.0 独立复核与执行增补 | **执行基准**：范围切割（P0/P1/P2）、实时不变量、质量门、冻结清单、风险台账 |
| NBA-AWS-CV-Agent-技术实现深度分析-主报告 | 技术参考库（模型生态/标定细节） |
| 夺冠作战手册 / 技术路线全景与决策文档 / 风险-技术解法全景映射 | 战略与方法论来源；**时间线与 Region 口径已被 v3.0 复核取代** |
| 赛事技术需求总目录 / 人体骨骼与球路预判检索 | 资源弹药库（链接清单） |
| 深度赛场黑客松-赛事分析与技术实现路径报告 | 赛制事实底座 |

### 2.2 Region 口径（R0 级风险，全目录最高优先级风险条目）

**本目录所有架构、CDK、配额、推理档案统一按 `ap-southeast-1`（新加坡）编写。** 依据：v3.0 复核 §0.4/§5.3——广州/赛场到新加坡 RTT 最低（典型 40–80ms），AgentCore 15 区域可用且 Runtime/Memory/Gateway/Identity/Observability 全齐。

> ⚠️ **已知冲突**：赛规纪要原文为「只用 us-east-1」（见《深度赛场黑客松报告》§2.1 第 5 条）。当前团队裁定以 v3.0 复核为准锁新加坡。
>
> **回退触发条件（满足任一立即回退 us-east-1，并同步更新本目录全部四份文档的 Region 字样）**：
> 1. 主办方 Portal / 赛事账号在 ap-southeast-1 无权限或明确限制区域；
> 2. `cdk bootstrap` / `agentcore deploy --dry-run` 在 ap-southeast-1 被拒（IAM 策略绑定区域）；
> 3. 模拟环境（10/4-10/8）实测 AgentCore 或 Bedrock 模型在新加坡不可用/延迟不可接受。
>
> **回退动作清单**：① 全局替换 Region 参数（CDK context/env）；② 重跑 `cdk bootstrap us-east-1`；③ 重验 Bedrock 模型 id 与推理档案（us-east-1 侧 Sonnet 4.6 须用 `us.anthropic.claude-sonnet-4-6` 推理档案 id，裸 id 会 AccessDenied）；④ 更新本 README §2.2 与四份文档内所有区域字样并打 git tag。

### 2.3 证据分级标注约定

本目录所有事实性论断统一标注四档，未标注视为【推测】：

| 标注 | 含义 |
|---|---|
| 【已核实】 | 检索时实际打开过原页面/官方文档确认 |
| 【本工作区实测】 | 在 D:\Desktop\NBA AWS 有实际产物/日志可复查（Gate 0 会归档到 `artifacts/audits/gate0/`） |
| 【待取证-v3.0原文】 | 引自 v3.0 手册但**原文不在工作区**（见 §3 清单），落地前须取得原文或实测替代 |
| 【推测】 | 依据充分但未验证，进入风险台账跟踪 |

### 2.4 与赛规硬性要求的对应关系（三个必须 + 纪律）

| 赛规要求 | 本目录落点 |
|---|---|
| GitHub 私有仓库 + Portal 绑定 | GATES_ACCEPTANCE Gate 0 检查项 |
| CloudFront URL 发布（不认 IP/ALB） | PRD O2 / TECH_STACK 部署层 |
| AWS CDK 部署全部资源 | TECH_STACK 部署层（CDK 单 app 多 stack） |
| Agent 部署到 AWS Agent 服务（AgentCore） | PRD O3 / TECH_STACK Agent 层 |
| Region（原 us-east-1，现裁定 ap-southeast-1） | 本文件 §2.2 风险条目 |
| 录像来源合规 / 密钥不进仓库 / 10月10日 20:00 硬截止 | GATES_ACCEPTANCE 纪律红线与赛日 Runbook |

## 3. v3.0 原文待取证清单（重要：防"假装已核实"）

v3.0 原文《NBA-AWS-CV-Agent_冠军冲刺工程执行手册_v3.0.md》位于外部路径（`C:\Users\Charles\.codex\...outputs\nba-aws-cv-agent-v3\`，见 HANDOFF.md），**不在本工作区**。以下内容被复核增补引用但本目录无法二次核验，凡引用处均标注【待取证-v3.0原文】：

| # | 引用项 | 复核增补出处 | 处置 |
|---|---|---|---|
| 1 | v3.0 §8.1 benchmark 方案细节 | §4 | 10/3 benchmark 以本目录 GATES_ACCEPTANCE D-gate 重写为准 |
| 2 | v3.0 §13 `schemas/` 目录结构 | §3 | DATA_CONTRACT.md 即替代物，schema_version 从 0.1 起版本化 |
| 3 | v3.0 §15 素材授权与域偏移核查条款 | §3 | GATES_ACCEPTANCE Gate 0 检查项重写 |
| 4 | v3.0 Gate 0 完整检查表 | §0.6 | GATES_ACCEPTANCE Gate 0 重写（含复核新增：CDK bootstrap + 网络连通） |
| 5 | v3.0 P0/P1/P2 完整范围切割表 | §1 对照表 | TECH_STACK 以复核可见的切割结论重建；P2 项（RTMPose/训练型投篮模型）冻结后再说 |
| 6 | v3.0 冻结清单原文 | HANDOFF 时间线 | 以 10/7 候选、10/8 冻结、10/9 出发为口径 |
| 7 | 质量门数值（coverage≥90%、重投影 ≤8/15px、脚点误差 ≤0.60m） | §5 补强引用的 v3.0 门禁 | GATES_ACCEPTANCE D-gate 采纳为标定验收标准 |

**取得原文后动作**：diff 本文档清单逐条核对，冲突处更新对应文档并在变更记录注明。

## 4. 术语表（一处定义，四处引用——禁止混用）

| 统一术语 | 禁止的变体 | 定义 |
|---|---|---|
| **xFG%** | xFG、expected FG%、预期命中率（可出现在解说词） | Expected Field Goal Percentage，官方口径见 nba.com/news/intro-to-expected-field-goal-percentage |
| **Gravity** | 引力（解说词可用）、GRAV | Average defensive pressure drawn above expected，仅 5 人+球在前场且非篮板时计算，20ft 分内外线 |
| **Leverage** | 胜负影响率、LVG | 1.0 ≈ 摆动 10% 胜率；子类 OFF/DEF/SHOT/CREATION/REB/TOV |
| **gravity_proxy_eq_defenders** | gravity proxy、引力代理 | 本项目自算代理指标 Σexp(−λd)，λ=0.5–1.5m 校准后冻结；**永不冒充官方 Gravity** |
| **segment** | 镜头段、shot（与投篮 shot 冲突，禁用）、scene | PySceneDetect 切出的连续单机位片段；track_id 只在 segment 命名空间内有效 |
| **run** | 处理轮、批次 | 一次完整管线执行；`run.badge` ∈ {REHEARSAL, FINAL_ACCEPTANCE} 为一等状态 |
| **Annotation JSON** | 标注 JSON、结果 JSON | 本项目 SSOT 数据契约，见 DATA_CONTRACT.md |
| **蛟龙 16 Pro** | 本机、主机 | Ryzen 9 7940HX + RTX 4070 Laptop 8GB，主链开发机 |
| **holdout 段** | 第 3 段、验证视频 | 赛方验证视频段；首次运行逐帧在线计算，禁预生成/缓存冒充实时 |

## 5. 变更记录

| 日期 | 版本 | 变更 | 作者 |
|---|---|---|---|
| 2026-10-02 | v1.0 | 初版：四份文档体系建立，口径收敛（Region 裁定 ap-southeast-1 + 回退条件，v3.0 为唯一基准） | 规划 agent |
| 2026-10-02 | v1.1 | 交叉审计修正（code-explorer 11 项核验，8 项一致）：① mAP 精确值 Box 0.847/Pose 0.837（原引 0.85 为四舍五入）；② pose 数据集实测 1280 train/270 val（原引 1318/232 来自旧文档口径，已修正）；③ features_all.csv 实际路径 `_annot/batch/`；④ identity.json 确认位于 `_annot/work/`（勿与根目录 `work/` 混淆）。新增现实资产引用：`spatial.jsonl`（含 court_xy_ft/zone/is_three_candidate）、`H_wld2px.npy`、`_annot/batch/features_all.csv` | 规划 agent |
