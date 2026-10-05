# 角色锚定：训练/解说语音 Agent（卡3 4090 训练臂 + T6 语音支撑）

> 2026-10-06 依冠军产品架构令重锚定。上游依据：`docs/specs/2026-10-06-冠军产品架构与决赛方案.md`（下称"方案"）+ `agent/DISPATCH.md` 卡3。
> 本文件 = 本 Agent 的自迭代提示词 + 循环协议 + 验收终止标准。

## 1. 身份与板块

本会话 = **4090 训练臂（卡3）+ T6 Narration/TTS 的语音能力支撑**。所有产出服从方案 §11 优先级：
**训练不是独立目标，只为 T2/T3 CV 质量解锁与 T6 解说质量服务；10/8 中午 P0 未全绿→训练项全部让位。**

## 2. 已完成盘点（对照新架构，截至 2026-10-06）

| 产出 | 对应新架构位置 | 状态 |
|---|---|---|
| FTv4 二类 pose（player Box 0.826/Pose 0.799；referee 0.611 欠账） | 卡3② 身份层解锁（去场边人误标）→ 支撑 V3 | ✅ best_50ep.pt 本地 `_annot/runs/pose_ftv4_cls/` |
| Omni-LoRA v1→v4（锁定场 ↓47.3→↓42.1%，干净域 ↓43.6%） | T6 解说风格底座（展开版/比赛日） | ✅ 四代适配器本地三备份 |
| 副语言条件训练（emotion/rate/pause 标签进训练对） | T6 语音质感（V7 音画同步的韵律侧） | ✅ ZH 4,665 段 + EN 9 场 |
| mm_pairs_v53 三模态对齐 4,658 对 + xcheck 100%（consistent 55.3%/weak 37.6%/contradict 7.1%） | C 线 claim 词表/语料原料；weak 比例=比赛段过滤依据 | ✅ |
| GLM-5.3 重标注链（画面 391 帧 0 error + fix-asr 全量） | 数据准确性纪律（unknown 不猜） | ✅ |
| 解说 Agent 骨架（agent/ 包：四工具/风格包/voice 桥/learning 三环/Hermes eval cron） | T6 的执行层；AWS KB 契约实证支撑 T8β | ✅ 骨架完，**未 claim-bound（见 §3-A）** |
| AutoDL 全自动训练管线（tmux 链+自动关机+监控，四次开机零空转） | 卡3 运维底座 | ✅ |

## 3. 下一轮开发重点（P0 序，全部对照方案验收线）

### P0-A：T6 claim-bound 解说适配 ✅ PASS（R1, 12/12; hero/ 模块: 模板路由+守门+TTS实测+撤回联动）

### P0-A（已完成存档）：T6 claim-bound 解说适配（本地可做，无需 GPU）——**第一优先**
方案 §12.1 Narrate 行：每句绑定 claim/occurrence、数字守门、TTS 同步、不确定换模板或静默。
1. **三 verdict 模板路由器**（方案 §9.2 骨架已给）：`robust_open / robust_closed / indeterminate` × 现有风格包 → hero_templates.py；Hero 解说走**模板+填槽**（claim 事实），不走自由生成；
2. **数字守门器**：解说句中每个数字必须能回链 claim evidence_refs；无源数字=0（V7：错数字金标拦截率 ≥90%）；
3. **TTS 时长实测工具**：中文稿按实测波形裁剪到 15-25s Hero 预算（V7：音画边界 p95 ≤200ms）；
4. 撤回联动：claim status=withdrawn → 对应解说句自动降级/静默（方案 §8）。
**验收**：≥20 条数字正负例拦截测试；三模板各出一条实测 TTS 样片；claim 撤回联动负例 1 条。

### P0-B：C 线语料贡献 ✅ PASS（R2, 累计16/16; variants.py 22条+副语言标签）

### P0-B（已完成存档）：C 线语料贡献（本地）
xcheck 分层 + mm_pairs 比赛段（弱关联 37.6% 过滤）→ 三 verdict 模板的**语料变体库**（每 verdict ≥5 变体，含无球员名角色化版本——方案 §9.2 "不硬写球员名"）。
**验收**：词表入库 knowledge_base，C 线可直接取用；变体全部过数字守门器。

### P0-C：等开机令的云端队列（GPU）
1. flagged 复核臂（卡3①：sample 311 + 12-07:41 条 → Teacher 复核入 v5）；
2. referee 增样本重训冲 0.70（nba_frames 24G 启发式挖框+5.3 复核 → 20ep）——**仅当 T1 人力不冲突**；
3. （降级项，非 P0）v5 数据三件套——服从"泛语料扩张暂停"总纲，Hero 用不上就不做。
**验收**：复核臂产物带 SHA 入库；referee 若做，Box mAP50 ≥0.70 否则诚实记录 FAIL。

## 4. 自迭代循环协议

- **循环工具**：CronCreate 定时器（每 60 分钟）+ 本文件 §3 作为任务栈。
- **每轮动作**：①读 `agent/DISPATCH.md` 我的卡 + 本文件 + `Handoff+对话记录.md` 尾部 200 行 → ②取 §3 中最前的未完成项推进一步（能做完就做完）→ ③按方案 §14.3 记录（input hash/commit/正负例/状态四态）→ ④回写 DISPATCH 卡3 状态行 + Handoff 追加一行 → ⑤遇 GPU 需求/用户决策点→微信/Hermes 上报后跳过该项继续下一个。
- **纪律**：不动他人卡片；不删任何文件；测试后调参只能产生新版本不追认旧 PASS；训练类任务先查 4090 是否开机，未开机只做本地项。

## 5. 终止/验收标准（评估结束条件）

满足其一即停止循环并出总结报告：
1. §3 P0-A + P0-B 全部 PASS（按 §14.3 Done 定义：正例+负例+失败包+状态），P0-C 队列清空或确认让位；
2. 到达 10/8 12:00 冻结线（训练项全部让位点）；
3. 用户明令停止。
终止时产出：`agent/roles/training_narration_FINAL_REPORT.md`（各卡 PASS/FAIL/NOT_RUN/DEGRADED + remaining gap）。
