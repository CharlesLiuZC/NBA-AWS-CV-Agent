# 三人团队技术实现与两小时冲刺手册：独立审阅

审阅时点：2026-10-07 约 07:xx（Asia/Shanghai）  
审阅范围：只读主稿 `docs/specs/2026-10-06-三人团队技术实现与两小时冲刺手册.md`；不修改主稿、Handoff、生产代码、ADR、CONTEXT 或其他会话日志。  
状态：**初审问题已发给 root；等待主稿作者更新后做一次最终检查。**

## 已读基线

已完整读取：

- `docs/CHAMPION_ROADMAP.md`（SHA-256 `25D96BFEFABC49C96197C92897972A50523BBD4696A20CD1BA2D75631B28B66A`）
- `docs/champion_plan/NBA_AWS_10月5日至10月9日_冠军路线研发作战手册.md`（`C298EF073E2B1D358122150DB8E8542171F33F5E1E292AD16737E0CC7B9575E5`）
- `docs/champion_plan/NBA_AWS_CV_Agent_本次对话完整逐字稿.md`（`5189D3C7B6EA7DEE7CF3722E795B2D4F5B6C507C3FBA80939969DE1C1CAEA79B`）
- `docs/WORLDSTATE_INTEGRATION_GAPS_AND_GATES.md`（`A5788E8B0335A24F1CB97A2507F6276896144B1B73190EE2A69B281B037FB20F`）
- `docs/specs/2026-10-06-P0复核与赛事服务架构升级方案.md`（`15349403F7A2805CE72EC056BDC946FBB4C4DC9DF19B8179F0ADECA38C2564B7`）
- 赛事培训原文 `C:/Users/Charles/Desktop/BroadcastCode「深度赛场」赛事 · 赛前培训直播 会议纪要.md`（40–100 及交付章节）与 `D:/下载/BROADCAST-CODE-12.md`
- 主稿初始 SHA-256 `D1905E9D91F669E0BA1E818275AAB3086CEC76481472FD9EAC24A6214901E506`

`conversations/conv-20261007-latest-local-snapshot/snapshot.md` 在本工作树初审时尚未出现；按任务要求不另行复扫源码，不把缺失的 snapshot 当成代码结论。

后续 fresh snapshot 已出现（`conversations/conv-20261007-latest-local-snapshot/snapshot.md`，07:07 只读核验）。它确认：T3/T4/T5、RunBundle/pointer 与官方 aggregate 资产应复用；builder 的 `0.12s` 与 10Hz 不匹配；Renderer 尚未读取 VisualSpec 仍读 raw；Agent 当前 payload 无 `run_id/revision` 且工具仍读 fixture；CloudFront pointer 尚无专用 MinimumTTL=0。最终检查必须按这些源码/产物事实审计划，不能把 artifact 存在或历史测试台账写成接线/Gate PASS。

## 主稿初审：额外问题（不重复 root 已列修订）

### R1 — 依赖图与 Pass 语义仍允许同槽倒挂

主稿 §7 的 `C01-VIEWER-CONTRACT`（08–10）写明依赖 “A01 草案”，但 A01 只在同槽尾段才会被审阅。48h 方案 10/7 13–15 的 B 项“FactBundle + LocalRunner”也会同槽消费 A 的 FactBundle，C 项的 `overlay+narrator no-bypass` 同槽消费 A/B 的结果。请改为消费上一槽已验 artifact；若只是合同样例，标 `CONTRACT_ONLY`，不能让 mock 或未完成前置成为后续 `WIRED/GATE-PASS` 的依据。建议每个槽的 Pass 明确写 `CONTRACT_ONLY / WIRED / GATE-PASS / BLOCKED`。

### R2 — B 的“独立 Gate”与 renderer/worker owner 边界不闭合

`B06-INDEPENDENT-GATE` 紧接 B 自己生产的 B03/B04/B05，却将 G0–G4 报告称为独立运行；B 既是产物 producer 又是验收者。另 §2.1 把 Pipeline Worker 的 `renderer/QA stage` 归 B，M14 又把 overlay renderer owner 归 C。应明确固定的跨人复核者及其证据链，并把 worker 的 stage 编排、renderer 的实现、QA 的判定分别落到唯一 owner；否则 C/B 可能同时改同一逻辑，报告也不能称独立。

### R3 — C 的 AWS/Agent 关键路径太晚，缺少早期真实探活与有界换手

C 连续承担 Viewer、ClaimGate、VisualSpec/renderer、Narration、Agent local/cloud、CDK/CloudFront、两次产品彩排和最终提交。真实 AWS Agent 服务的探活只出现在 C09/C10 的 10/8 13–17 槽；权限、配额或服务身份失败后没有有效修复窗口。应把只读账号检查和一次真实 Agent 服务 canary 提前到 10/7 早槽或明确可验的替代槽；C 保持 sole owner，同时写清 A/B 只在预定阻断条件下接哪个 review/rollback，不临时多人并写。

### R4 — Agent 工具的 P0 合同与上位架构口径不一致

主稿 M20/C08 将 `get_run_manifest`、`get_claim_evidence`、`explain_degradation` 三工具当作 P0 最小闭环；P0 架构方案 §9 列出的最小集合还包括 `list_claims`、`get_official_context`、`replay_occurrence`。请明确三工具是有意的 P0 子集并把其余标 P1，或统一最小合同；每个保留工具都要写 run/version 输入、MISSING/timeout 失败语义和真实 trace。另需确认赛题的 “AWS Agent service” 硬要求确实由 AgentCore Runtime 满足，不能只用名称推断。

### R5 — Agent/页面证据引用没有形成 occurrence 回跳链

§5.5 的 Agent 返回只有 `claim_ids` 与 `state:*` 字符串，Claim 也只列 state refs；`occurrence_id` 只出现在 PresentationSpec。这样问答不能稳定跳回同一回合的 before/key/result 三个出现次序。Claim/evidence/Agent 返回应携带 typed `occurrence_id`（source interval、presentation occurrence、artifact version），并在 contract test 中验证回跳。

### R6 — 10/11 条件计划写死了未获确认的个人时长与准备容量

§12 以“距 13:30 ≥90 分钟”安排 30 分钟技术 Q&A、30 分钟效果演示、15 分钟接线和 15 分钟休息，还预设 3/5 分钟脚本；培训材料只确认 13:30–15:30，个人时长和交通/通关窗口未知。应改成按现场个人时长的短/中/长脚本和“没有准备窗口”的分支，不将 90 分钟或 3/5 分钟当已知容量。

### R7 — P0-Agent 的答辩证据必须证明真实 Agent 回路

P0-Agent 的 `WIRED/GATE-PASS` 不能由 API 直接返回预计算模板、静态 FAQ、Runtime ARN 或工具存在来满足。必须有一次真实问题处理：页面/调用携带当前 `run_id + artifact_version`，AgentCore Runtime 实际调用 run-scoped 只读工具，工具读取当前 RunBundle，Agent 根据返回证据生成带 Claim/occurrence 引用的回答，并保留 request/tool/object/response trace。预计算或静态回答只能作为 `DEGRADED` 降级。

### R8 — B06 不得重定义既有 Gate 编号

WorldState 合同的 G0–G7 是既有接口 Gate，B06 的“G0–G4 负例”不能在计划中另行赋予团队 QA 子集含义，否则 GateReport 与验收语义会混淆。可将 B06 写成“团队 P0-Truth/QA 验收组（覆盖既有 G0–G4 的选定正负例）”，并列出未覆盖项；既有 Gate 的 PASS/FAIL/NOT_RUN/DEGRADED 仍按原合同记录。

## 初审结论

主稿已具备可执行的纵向闭环骨架，但上述 R1–R3 会让 10/7–10/8 任务在真实执行中倒挂或把 C/AWS 关键硬要求推到无恢复窗口；R4–R8 会造成 Agent/页面证据、Gate 语义和决赛计划的合同歧义。作者更新后需逐条给出可定位修订，才能判断可交。

## 最终检查（待作者更新）

待确认：R1–R8；以及 root 已向作者指出的 9h/27尾段、固定互审环、C03 后置 E2E、PTS/timebase、schema 名、retrospective as-of、three occurrences/output duration、source hash 幂等、Agent 双支路、48h 前提与 official context、header“建议”口径等修订是否真正落地。

