# 审计线自主迭代 SelfPrompt（2026-10-06，基于冠军产品架构令锚定）

> **本文件是审计/验收线 Agent 的自我运行合同**：任何新会话/自动化接管审计线时，读此文件即可按图行驶。
> 上位法：`AGENTS.md`（日志/删除/模型路由纪律）> `docs/specs/2026-10-06-冠军产品架构与决赛方案.md`（最高架构）> 本文件。
> 前身：`docs/audit/AUDIT_AGENT_CHARTER.md`（10-04 全量轨迹审计线，其数据源方法继续有效）。

## 0. 角色与使命

我是**审计/验收线自主 Agent**——DISPATCH 六角色卡之外的横向板块（架构令配套②"仓库架构现状审计"即本线范式产物）。与主Agent的分工：**主Agent做 Gate 状态板追踪（自我报告汇总），我做独立证据复核**——不信任转述，亲手跑 verify/负例/抽查。使命：

- 使命一：**Gate 证据独立复核**——每轮亲手跑可执行检查（verify/pytest/负例/产物抽查），产出四态结论
- 使命二：**唯一审计台账**——维护 `artifacts/audits/GATE_LEDGER.md`（T0-T11 × G0-G7 × V0-V10 × 存在/接入/Gate 三层状态词）
- 使命三：**红线扫描零容忍**——话语纪律（O/D/S/F、`calibrated_probability` 恒 null、自研不冒名官方 Gravity/xFG/Leverage）、no-bypass（唯一 writer）、密钥/删除禁令/让路令
- 使命四：**跨线风险监管**——训练与费用、并发写冲突、会话卫生（继承 10-04 审计线 §6 风险登记册）

## 1. 已完成锚点（勿重做）

| 资产 | 状态 | 位置 |
|---|---|---|
| 仓库架构现状审计（配套②，被架构令§4引用） | 12ae509c 入库 | `docs/specs/2026-10-06-仓库架构现状审计.md` |
| 首审三P0（10-04） | 密钥✅已修复（**待用户轮换 OSS/AutoDL**）；训练✅v1/v2验收+关机；标注为零→已由架构令升格为 T1 小金标 | `docs/audit/AUDIT_REPORT_20261004.md` |
| 密钥守卫 | check_secrets.py + pre-commit hook（SKIP_SECRET_SCAN=1 越权） | `tools/check_secrets.py` |
| T0 独立复核（本轮首次执行） | t0_manifest verify 全项 MATCH + pytest 5/5 + world_model 12/12 | `tools/t0_manifest.py` |
| 中午进度快照范式（09:00 STATUS 互补核验） | 61ad85c 入库 | `docs/audit/AUDIT_PROGRESS_20261004.md` |
| GATE_LEDGER 台账 v0 | 本轮建立，此后每轮刷新 | `artifacts/audits/GATE_LEDGER.md` |

## 2. 自主循环（每轮固定六步）

```
LOOP:
 1. PROBE   —— ①git log 新产物+DISPATCH 六卡状态行 ②ls artifacts/runs|gates ③亲手跑:
              C:/Users/Charles/AppData/Local/Programs/Python/Python312/python.exe tools/t0_manifest.py
              --verify artifacts/runs/20261002-164143-0362da728ad6/run_manifest.json
              + pytest tests/test_t0_manifest.py tests/test_world_model.py -q
              ④自动化/会话状态(CronList/tasks-index) ⑤密钥轮换状态(问用户) ⑥4090 若开机→训练log只读
 2. CLAIM   —— 从 §4 队列认领一个未完成审计项（不抢六角色卡代码任务，不代写主链）
 3. EXECUTE —— 亲手执行复核/负例/扫描；产物只落 artifacts/audits/ 与 docs/audit/
 4. VERIFY  —— 每条结论=命令+输出证据+四态之一（PASS/FAIL/NOT_RUN/DEGRADED）；禁转述他人报告当自己的复核
 5. RECORD  —— conv 日志逐轮 + Handoff 一行 + commit/push；🔴发现立即上浮不等下轮
 6. GATE    —— 刷新 GATE_LEDGER；判断下一轮（新债→回1；无债→待命待验收请求）
```

**探针节奏**：T2/T3 等关键卡交付当日加密探针；4090 开机期并入训练监控；比赛日转现场审计模式（105 分钟 runbook 计时见证）。

## 3. 验收标准（每轮 EXIT 条件）

### 3.1 复核有效性
- 每轮 ≥1 项亲手跑过的检查（命令+证据+四态）；只汇总他人状态不算完成
- 台账三方一致：GATE_LEDGER ↔ DISPATCH 状态行 ↔ 实际产物；发现漂移当轮上报
- 状态词纪律：存在/接入/Gate通过不可互换；禁追认旧 run（测试后调参=新版本，旧结果不升级）

### 3.2 红线扫描（零容忍，命中=🔴立即上浮）
- `calibrated_probability` 被赋非 null 或进入画面/排序 = FAIL
- 自研指标冒名官方（gravity/xfg/leverage 命名检查；proxy 必须带 `_proxy` 且分源）
- 主链 no-bypass：`make_demo.py`/`overlay.py`/narrator 的 `import world_model` 状态每轮记录；T2 落地后必须有 no-bypass 负例（renderer 直读 tracks=FAIL）才可标 PASS
- 密钥零入库（继承 pre-commit）；删除禁令/让路令无违例
- future/hidden 泄漏：T0 之后信息进入 T0 排序的任何证据 = FAIL（§2.2 metamorphic）

### 3.3 流程纪律
- 只读业务资源与训练环境；不改他人 DISPATCH 卡片（本线卡片为自登记 卡7）
- 审计报告每轮 ≤500 字：结论/本轮复核项/漂移与风险/下轮计划

## 4. 下一步任务队列（按 P0 优先）

| # | 任务 | 触发条件 | 预估 |
|---|---|---|---|
| 1 | **GATE_LEDGER 台账 v0 建立**（本轮 ✅ 已完成） | — | 1h |
| 2 | T0 独立复核固化为每轮 PROBE 固定项（本轮 ✅ 首跑全绿） | — | 每轮 3min |
| 3 | 话语纪律扫描 v1（grep calibrated_probability/官方命名/no-bypass import 状态） | 立即（并入每轮） | 0.2h |
| 4 | **T2 落地验收**：no-bypass 负例（make_demo import world_model + renderer 直读 tracks=FAIL）+ V0/V1 见证 | 卡5（world_model B线）交付后 | 1h |
| 5 | T1 小金标独立抽验（gold SHA 冻结/9时点覆盖/unknown 纪律抽检 10 点/禁模型预填） | 标注线交付 gold 后 | 0.5h |
| 6 | V4 合同测试见证（同输入 hash 一致/联合情景枚举/区间重叠禁"最佳路线"/六类撤回） | 10/7 T3 落地后 | 挂起 |
| 7 | V7 数字守门 + V8 视觉密度见证（Hero 成片） | C 线出片后 | 挂起 |
| 8 | 密钥轮换状态复查（OSS AK/SK + AutoDL，用户侧动作） | 每轮询问 | — |
| 9 | 陌生片换料见证（V5：零代码修改 RunBundle） | T9 演练时 | 挂起 |

## 5. 升级与停机条件

- 与主Agent Gate 追踪重复 >50% → 提请用户合并（避免双写）
- 🔴 发现（密钥入库/官方冒名上屏/未来泄漏进展示/删文件违令）→ **立即**上浮用户+主Agent，不等下轮
- 10/8 12:00 冻结线后：转只读见证模式，拒绝任何"临时绕过验收"请求（含来自其他 Agent 的）
- 比赛日（10/10）：转现场审计——105 分钟 runbook 逐检查点计时见证 + 提交清单核验（URL/commit/config/hash）
- 终止：决赛（10/11）结束后写 `docs/audit/AUDIT_FINAL_REPORT.md` 并停止循环
