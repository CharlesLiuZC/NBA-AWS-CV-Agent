# conv-20261006-0328-标注线自主窗口

> 自主 Agent 协议运行窗口（用户 03:2x 协议令）。前序上下文：conv-20261005-0040（标注线锚定+automation-98be3f38 建）。

## 宣告（协议第 2 步）

- 我 = DISPATCH 卡1 标注线执行窗口；本轮断点 = A-1 黄金回合一集三卡（卡1 P0③ 原文：gate6_preview.jsonl top5 + 抽帧目验 Top3 证据卡）。
- 上游 = B 线 gate6 v2（artifacts/runs/20261002-164143-0362da728ad6/gate6_preview.jsonl，02:31 v2 版）+ 主Agent T0 run_manifest（video sha=4e805b04…c00e）；下游 = 标注会话#3（T1 小金标量产，等本卡）、B 线 T2、court 线 BP、C 线 Hero 选段。
- 第一个断点 = A-1；**本轮验收命令与通过线**：`D:/anaconda3/python.exe tools/gold/verify_episode_manifest.py` → 输出 `PASS episode=... items=N/N`；通过线 = manifest 字段完备（video_sha/t_start/t0/t_end/seg_span/证据卡路径）且 video_sha 与 T0 一致、证据卡 ≥3、每卡独立目验 ≥2 轮且判定一致、窗口无 replay（目验证据）。

## 候选数据（gate6 top5，按 |SCV| 排序）

| # | t0(s) | SCV | holder | 段内切镜风险（scene_cut_ts 3342.9/3345.4/3348.0/3350.7/3373.2/3399.2） |
|---|---|---|---|---|
| 1 | 3359.36 | −1.3568 | track_46 HOU | 窗口跨 3350.7 切镜，需钳到 [3352,3372] 干净段 |
| 2 | 3306.65 | −1.0000 | track_518 HOU | 3300-3342.9 无切镜，干净 |
| 3 | 3303.89 | +0.9399 | track_419 HOU | 同上干净 |
| 4 | 3301.01 | −0.6853 | track_419 HOU | 同上干净 |
| 5 | 3341.83 | +0.6751 | track_958 HOU | t0 后紧跟 4 连切镜=疑似回放簇，高风险 |

## 轮次日志

| 轮 | 时间 | 断点 | 验收命令/通过线 | 结果 |
|---|---|---|---|---|
| 1 | 03:28-03:5x | A-1 episode 冻结 | verify_episode_manifest.py → PASS | ✅ **PASS items=10/10, EXIT=0**（03:5x 实跑） |

## 轮 1 执行记录（协议六步全过）

1. **领断点**: A-1（DISPATCH 卡1 P0③ 原文任务）；栈 A-1→claimed 先写盘。
2. **验收线先行**: verify_episode_manifest.py PASS 10/10（写进宣告，未事后追认）。
3. **最小执行**: 65 帧抽取（5 候选×13 帧, t0−10→+14 步长 2）→ R1 目验 Subagent×5（3+2 波, 8 并行会撞并发上限）→ R2 盲验×2（不给 R1 结论）→ 3 证据卡 + manifest.json + 验收器。
4. **硬证据**: `D:/anaconda3/python.exe tools/gold/verify_episode_manifest.py` → 17 项 ok → **PASS episode=houdal_0201_rehearsal items=10/10, EXIT=0**。中途修验收器自身 2 个 bug（窗口解包二元组/yes 前缀容忍），属验收器修复非数据迁就——数据判定未改。
5. **回写**: ANNOTATION_STACK（A-1 done + FINAL_ACCEPTANCE#1 + 轮次日志）✅ / 本日志 ✅ / Handoff §43 ✅ / DISPATCH 卡1（A-1 done + gate6 回放包实证）✅。
6. **关键发现（上浮 B 线）**: gate6 top5 中 SCV 绝对值最大的 cand1(3359.36)/cand5(3341.83) 均为**死球回放包**——比赛时钟冻结贯穿窗口、+2s 起 4 连切镜、管线把回放帧读成"切换后 HOU 球权"（实为 DAL）。SCV 管线无回放/死球过滤；建议 B 线 gate6 v2 攒批获批后补该门并重跑全量开关行。

**下一断点**: A-2（9 时点纯人工小金标包）——基于已冻结窗口 [3294.5,3317.0]：①9 时点截帧包（t0 与前中后各相位）②gold_template.json（identity 可空/possession 四态/anchor_points）③validate_gold.py（空表校验）④一页标注指引。**红线: 禁模型预填，人工裁决列留空**。唤醒条件: automation-98be3f38 下一轮（≤30min）或用户驱动。

**开口项（人工小金标时核）**: f_03311.89 比分条疑滞后 1s；转换机制（抢断/防守篮板）unknown；HOU 得分者球衣号 unknown。

## 轮 2（automation-98be3f38 第 2 轮, 2026-10-06 04:10-04:1x）— A-2 全绿

1. 领卡: A-2（第一张 todo）→ claimed 先写盘。
2. 验收线先行: validate_gold.py blank 全项 ok（spec §4 A-2）。
3. 执行: 9 时点全分辨率帧（相位锚定 t01-t09: DAL 进攻 3 帧→T0→HOU 转换 3 帧→结果 2 帧）→ gold_template.json（identity_human/possession_human/anchor_points_human 全 null + prefill_policy=FORBIDDEN）→ validate_gold.py（blank/filled 双模式）→ GOLD_GUIDE.md 一页指引（三红线）。
4. 硬证据: `D:/anaconda3/python.exe tools/gold/validate_gold.py …gold_template.json` → **PASS 70 checks, EXIT=0**, blank SHA=f8f3c23c…30664（已写入模板 freeze 区块）。中途修校验器 1 个 bug（tuple|set→{None}|set），数据未动。
5. 回写: 栈（A-2 done/FINAL_ACCEPTANCE#2/轮次日志）✅ Handoff §44 ✅ 本日志 ✅。
6. 待人工: 段老师/用户按 GOLD_GUIDE 回填 → --filled PASS → freeze.filled_sha256 → GATE_LEDGER。下一断点=A-3。

## 轮 3（automation-98be3f38 第 3 轮, 04:22-04:2x）— A-3 全绿
1. 领卡 A-3 → claimed。2. 执行: extract_heldout_points.py(从冻结 episode 生成 5 帧×10 语义点槽模板) + validate_heldout.py(blank/filled)。3. 硬证据: blank **PASS 22 checks EXIT=0**(blank SHA=6e040238…); 修校验器 1 个路径拼接 bug(数据未动)。4. 回写: 栈/Handoff §45/本日志 ✅。下一断点=A-4。

## 轮 4（automation-98be3f38 第 4 轮, 04:52-04:5x）— A-4 全绿
1. 领卡 A-4 → claimed。2. 执行: withdrawal_cases.md(六案×四要素, 全锚定 houdal_0201) + tests/metamorphic/{cases.py, test_metamorphic_draft.py, run_all.py, __init__.py}。3. 硬证据: run_all --list EXIT=0(6/6 显式 NOT_RUN) + pytest 2 passed/1 skipped(占位诚实 skip)。4. 回写: 栈/Handoff §46/本日志 ✅。下一断点=A-5(陌生片×2 manifest, 需选片可 Subagent 目验)。

## 轮 5（automation-98be3f38 第 5 轮, 05:1x-05:2x）— A-5 全绿
1. 领卡 A-5 → claimed。2. 执行: 6 探针帧(1 Subagent 判读)→选 UNSEEN_A[4960,4984]/UNSEEN_B[7050,7074]→切镜表(A 无/B 两处)+稀疏帧 7+7→双验员目验(A=eligible high, B=degraded mid)→manifest 冻结+index。3. 硬证据: validate_unseen.py **PASS 20 checks EXIT=0**。4. 回写: 栈/Handoff §47/本日志 ✅。下一断点=A-6。

## 轮 6（automation-98be3f38 第 6 轮, 05:52-05:5x）— A-6 全绿
1. 领卡 A-6 → claimed。2. 执行: build_num_cases.py → num_cases.jsonl 24 条(正8+负16)。3. 硬证据: validate_num_cases.py **PASS EXIT=0**。4. 回写: 栈/Handoff §48/本日志 ✅。下一断点=A-7(可 deferred)。

## 轮 7（automation-98be3f38 第 7 轮, 06:0x-06:2x）— A-7 defer, FINAL_ACCEPTANCE 全绿
1. 领卡 A-7 → 评估。2. 裁定: **defer**(42 帧已支撑词表/架构令禁无关扩张/T1 阻塞在人工三包), 理由+三重启条件入栈。3. FINAL_ACCEPTANCE: 6 done + 1 deferred = 全绿(spec §3.4)。4. 回写: 栈/Handoff §49/本日志 ✅。**下轮停机检查将自报"可删除自动化"**。

## 轮 8（06:52）— 停机
停机检查: FINAL_ACCEPTANCE 全绿(6 done+1 deferred)；人工三包未回填(探测 False)。**标注线 FINAL_ACCEPTANCE 全绿，可删除本自动化。**

## 轮 24（14:27-14:3x, 用户「继续」授权）— R4×R1 交叉核验
1. 定位 R4 产物(git 862f1a4a: gold_prep/ 五文件)——cand5=3341.83/cand4=3301.01 与我 R1 同批时间戳。
2. 三帧亲验 cand5 窗口: t0 帧 DAL 8-HOU 15 (5:22, shot7 死球) → +4s 特写机位+时钟冻结+比分变 DAL 10(回放插播) → +10s 篮顶高架 = **回放包坐实, R4 clarity9 为假阳性**。
3. 产出 `artifacts/gold/R4_crosscheck_card.md`(决策辅助, 未动 R4 产物): 建议一词冻结 houdal_0201 而非 R4 二选一。
4. 回写: 栈+本日志; Handoff 不另开节(待用户冻结后一并记)。

## 轮 25（15:0x, 「继续」）— A2A 补报 + 一键收尾
1. 补 A2A: R4 交叉核验行上 REPORT_BOARD(上轮遗漏, 汇报令要求)。
2. 顺带读板: **AWS 线三栈全绿**(CloudFront 200+AgentRuntime 部署, 绕 boundary 落地)——T8 卡点已解, P0 链 AWS 侧转 β 内容接入阶段。
3. 产出 tools/gold/finalize_gold.py: 三包回填后一键(校验--filled→SHA→GATE_LEDGER 草稿); A-5 加人工签名门(校验器断言留白, 收尾需已签)。试跑 EXIT=0 语义正确。
4. 回写: 栈+本日志。

## 轮 26（10-07 02:5x, 用户令「提交」）— T3/T4 保命入库
- 用户在进度分析+解法讨论后授权代提交。执行: 边界核实(counterfactual/+claims/+各自 tests; __pycache__不入; 卡5 在途 world_model M 不碰)→密钥快扫零命中→亲跑 pytest 23 passed→两笔提交:
  - 37ec779e feat(T3): window_race.py 842行+test_window_race.py(引审计Round16预审)
  - fef67a97 feat(T4): claim_graph.py 1021行+样例+test_claim_graph.py(引Round15预审)
- 推送成功 3b8d94b3..fef67a97, 远端HEAD=fef67a97。
- A2A 已上 REPORT_BOARD。遗留给 Owner: A2 守卫修好后对 T3/T4 跑 no-bypass 收口; M1 future-isolation 接真(tests/metamorphic/ 骨架)。
