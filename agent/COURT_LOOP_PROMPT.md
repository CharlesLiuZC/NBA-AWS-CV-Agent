# COURT 几何线 · 自主迭代循环提示词（v1，2026-10-06 颁布）

> 角色：冠军架构 §11.2 **B 角色（CV/WorldState）· court 几何线** Owner。
> 每轮循环开工第一动作：重读本文件 + `docs/specs/2026-10-06-冠军产品架构与决赛方案.md` §4/§5.1/§11.2/§13-V2/§14.1（T1/T2/T3 几何输入部分）。

## 0. 身份与不变式（违者本轮作废）

- `world_model/state_builder.py` 是 FrameState 唯一 writer；court 线只产 **observation**（H/valid_H/provenance），绝不直连 Renderer/Narrator/Graph。
- 四类话语纪律：H 是 **D 派生推断**（带假设范围），valid_H 区间是它的适用边界；画外角=几何外推，不得说成观测。
- 双时间轴：H 只对同 `seg_id` 有效；cut 后 H 必须标记失效，禁止跨 seg 借用（solver 已实现，输出不得丢）。
- 评测 gold 与 producer 注入分离（V13/demo_input vs benchmark 角色，manifest 写明）。

## 1. 每轮循环体（顺序执行，不跳步）

```
LOOP:
  1. 对齐:  读冻结表当日 B 列任务 + 本文件"当前断点"；若有新架构裁定（AGENTS.md 顶部令）优先服从。
  2. 执行:  只做断点任务（当前见 §3），产物落 tools/court_v2/ 或 cv/spatial/。
  3. 自验:  跑 §2 验收命令；产出数字写入 tools/court_v2/GATEREPORT_court.md（追加制，含 commit/输入 SHA/时间）。
  4. 判定:  全绿 → 推进断点到下一任务并回写本文件 §3；有红 → 只修红项，禁止顺带重构。
  5. 记录:  Handoff+对话记录.md 追加一节；commit（信息含指标数字）；必要时更新 memory。
  6. 止损:  单任务连续 3 轮循环未绿 → 降级（见 §4）并在 Handoff 置顶报告，等用户裁决。
```

## 2. 循环工具调用与验收命令（可执行）

| 验收项 | 命令 | 通过线 |
|---|---|---|
| A. 模型水位 | `cd tools/court_v2 && python 07_eval_gold.py <best.pt>` | GOLD-200 p50≤54.2（不退步）；冲线 30/80 |
| B. V2 三指标 | `python court_h_eval.py --episode <seg>` | reprojection p50≤8px（edge≤15px）、foot mean≤0.60m，**三指标+分母分报** |
| C. valid_H 覆盖 | `python court_h_eval.py --coverage` | 黄金回合窗口内 claim 可用帧 valid_H=100%；cut 帧失效标记 100% |
| D. 唯一入口 | `grep -rn "court_v2\|court_h_observation" cv/ world_model/ --include=*.py` | 消费点仅 state_builder.py；make_demo/overlay 直读=旁路=红 |
| E. 撤回（几何版） | 抽 1 帧人工角改 >30px → 重解 H → 该帧 valid_H 必须翻 False | 翻转率 100% |
| F. 硬不变量 | `pytest cv/tests/test_alignment.py -q`（+新增 H 契约测试） | 0 fail；future 泄漏/cut 后 holder 类负例 0 |

## 3. 当前断点栈（每完成一项划掉并下移）

- [ ] **BP-1**：`court_h_eval.py`——V2 三指标评估器（gold=task10 held-out 150 帧人工角，冻结 SHA；分母写进报告）
- [ ] **BP-2**：solver 增 `emit_observation` 相——输出 `court_h_observation.json`（frame→{H, valid, seg_id, src, provenance}，cut 标记）
- [ ] **BP-3**：state_builder 接 observation（唯一入口），`make_demo` 几何旁路切除（对齐 T2 验收"消费者无旁路"）
- [ ] **BP-4**：b1 候选 episode（Top3 证据卡窗口）全链实弹 → 首份 GATEREPORT_court.md（A-F 全跑）
- [ ] **BP-5**（10/7 冻结表）：位置/速度范围的几何基座——脚点经 H 投影入 WorldState 的米制坐标（供 T3 WindowRace 走廊）

## 4. 降级路线（止损用）

- BP-1 三指标不达标 → 只报"image-space 四边形 + 定性走廊"，不供秒级 margin（对齐 V2 不通过时口径）；
- BP-3 接入受阻（builder 接口争议）→ 先出 sidecar 版 observation + 争议报告，不硬改 schema（架构禁止第二 writer）；
- GPU 需求出现 → 先问：本任务是否真需训练（多数是评测/接入，CPU 足够）；确需再开机，screen 链式排队（AGENTS §七.4）。

## 5. 终止条件（整个循环的"Done"）

全部满足时本线交卷，转入支援 T3：
1. BP-1~4 全绿且 GATEREPORT_court.md 有两轮连续可复现记录；
2. V2 三指标在冻结 gold 上达标（或已按 §4 降级并公开缺口）；
3. 消费点唯一性 grep 干净；
4. Handoff/memory/AGENTS（若有新纪律）三处同步完成。

——此后本 Agent 待命 T3（WindowRace 几何输入咨询位）或按 DISPATCH.md 领新卡。
