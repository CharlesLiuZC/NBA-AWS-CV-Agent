# GATE_LEDGER — 审计线唯一台账（v0，2026-10-06 03:3x 建立）

> 维护者：审计/验收线 Agent（合同见 `docs/specs/2026-10-06-审计线自主迭代SelfPrompt.md`）。
> 规则：状态只能是 `PASS/FAIL/NOT_RUN/DEGRADED`；存在/接入/Gate通过 三层不可互换；**禁追认旧 run**（测试后调参=新版本）。
> 与主Agent分工：主Agent MAST 做状态板汇总（自我报告），本台账只记**亲手复核过的证据**；两者冲突时以本台账为准并当轮上报。

## 1. T0-T11 任务卡状态（架构令 §14.1）

| 卡 | 优先级/Owner | 状态 | 证据（审计亲核） |
|---|---|---|---|
| T0 Input Manifest | P0/A 主Agent | **PASS**（结构层） | 2026-10-06 03:2x 亲手复跑：`t0_manifest.py --verify` 全项 MATCH（主素材 sha=4e805b04…c00e + 四产物哈希链）；pytest test_t0_manifest 5/5。边界：exam_side=unknown 待抽签、packet 未到 official 关闭——待正式素材后须重跑 |
| T1 Episode+Gold | P0/B+C 标注线 | NOT_RUN | Top3 证据卡未冻结；9 时点小金标未产。前置：gate6 v2 攒批待用户批 commit |
| T2 Sole Builder | P0/B（DISPATCH 卡5 待认领） | NOT_RUN | 配套②实证 make_demo 不 import world_model（旁路在）；world_model 五文件 gate6 v2 攒批在途（tests 12/12 本轮亲跑通过） |
| T3 WindowRace P0 | P0/B | NOT_RUN | 10/7 行程 |
| T4 Claim/Withdrawal | P0/C+A | NOT_RUN | — |
| T5 Timeline/VisualSpec | P0/C+B | NOT_RUN | — |
| T6 Narration/TTS | P0/C | NOT_RUN | 训练/解说语音Agent 推进中（三verdict模板路由/数字守门） |
| T7 Official Adapter | P0/A 知识库线 | NOT_RUN | G5 合同态：packet 未到，official 显式关闭；api.nba.cn 仅 rehearsal 标签 |
| T8α AWS 探针 | P0/A | **BLOCKED(IAM)** | region guard 已修（a294e244 亲核入 git log）；IAM CreateRole 显式拒绝=等用户联系主办方；runbook 预置 |
| T8β 内容接入 | P0/A | NOT_RUN | 等 T5/T6 |
| T9 E2E/Degrade | P0/A+B+C | NOT_RUN | 10/8 |
| T10 ResponseEnvelope | P1 | NOT_RUN | 仅 10/8 中午 P0 全绿才排 |
| T11 Demo/Q&A | P0/C | NOT_RUN | 10/9 |

## 2. G0-G7（WorldState 合同）

G0/G1/G2/G3/G4/G6/G7 = **NOT_RUN 或 DEGRADED**（配套②§6.2：当前 checkout 无 artifacts/runs 产物、无 RunBundle/GateReport）；G5 = **NOT_RUN**（正式 packet 缺席，official 层显式关闭）。唯一例外：T0 的 run_manifest.json 使 G0 的"输入可定位"具备**单点结构证据**（非整 Gate PASS）。

## 3. V0-V10 预注册验证（架构令 §13）

全部 = **目标未运行**。V2 候选门数值（reproj ≤8px/edge ≤15px/foot ≤0.60m）为待确认提案，非官方标准。V4/V7/V8 见证由审计线在对应 Gate 跑测时执行；**测试后调参只能产生新版本，不得追认**。

## 4. 红线扫描最新结果（2026-10-06 04:4x Round 5，working tree 含攒批）

| 项 | 最新状态 | 判定 | 证据 |
|---|---|---|---|
| **teacher.py xfg_est 契约** | SCHEMA_DESC L83 `xfg_est: 0.0-1.0或null` 邀请 Teacher 填未校准概率；配套③§6.3 裁定 not_for_display | **🔴 FAIL（契约层）→已上浮，修复权=world_model/知识库线（攒批在途，审计不代改）** | 本轮 grep+精读 L1-30/75-95 |
| calibrated_probability | 全库（py）零出现 | ✅ PASS（字段未实现，无违规赋值） | grep world_model/cv/agent/tools/tests |
| 官方指标冒名 | 无裸官方名赋值；`player_agent.py:120` gravity/xfg 输出诚实 N/A；`value.py` 内部键名 `gravity`/`mate_gravity` 装 proxy 值（头部注明 provenance） | 🟡 命名卫生建议（改 `_proxy` 后缀），非违例 | grep+精读 |
| 主链 no-bypass | make_demo/overlay/commentator 均无 `import world_model` | NOT_RUN（T2 前预期，旁路已知，等卡5交付后验收负例） | grep 三文件 |
| future/hidden 泄漏 | `state_builder.py:85` `abs(e["t"][0]-t)<=2.0` 确认仍在（攒批未触及 state_builder） | 已知硬伤在案，归 T2 修复 | grep+git diff --stat（仅 player_agent/schema 改动） |
| 密钥入库 | 0（pre-commit 守卫在岗）；**用户侧 OSS/AutoDL 轮换仍未确认** | ⏳ 每轮复查 | 10-06 无新增 |

## 5. 独立复核日志（只记亲手跑过的）

- 2026-10-06 03:2x：t0_manifest --verify 全项 MATCH；pytest tests/test_t0_manifest.py 5/5、tests/test_world_model.py 12/12（Python312）。命令与输出见 conv-20261004-0415-审计 Round 4。
- 2026-10-06 04:4x（Round 5）：话语纪律扫描 v1 全量四项（命令与命中见同日志 Round 5）；产出 🔴 teacher.py xfg_est 契约发现 + 🟡 value.py 命名建议；确认 ±2s 泄漏未修。
