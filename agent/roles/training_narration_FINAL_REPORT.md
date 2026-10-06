# 训练/解说语音 Agent — FINAL_REPORT（自迭代循环终止）

> 2026-10-06 15:1x ｜ 依锚定文件 §5 终止条件 1 出具（任务栈全部落定，无等待项）
> 循环：automation-161b5b63（*/30 → */60 期间共 12 轮有效执行，R1-R12）
> 全部状态按方案 §14.3（正例+负例+失败包+四态）落档

## 一、任务卡终态

| 任务 | 状态 | 证据 |
|---|---|---|
| **P0-A T6 claim-bound 三件套** | **PASS** | `agent/commentator/hero/`（模板路由/守门/TTS 实测/撤回联动）；`hero_gate.json` 19/19；正例=四 verdict 渲染+守门放行，负例=15 类无源数字 100% 拦截 |
| **P0-B 三 verdict 语料变体库** | **PASS** | `hero/variants.py` 22 变体（副语言标签=全场 4,665 段实测分箱）；构造性无数字实证（空证据全量过守门 22/22）；**独立冻结集交叉验证 24/24=100%**（标注线 num_cases.jsonl，V7 线 90%） |
| **P0-C① flagged 复核臂** | **PASS** | `flagged_review.py` 88/88（零 GPU）；判定=弃 44（回放/演播室 53%）/修 35（含他场画面混剪发现）/需图 9；产物各目录 `_qa_review.jsonl`；v5 净化规则入档 |
| **P0-C② referee 冲 0.70** | **PASS（第4试破关，2026-10-06 16:1x）** | 尝试 1：conf0.25 伪标签 219 帧 → referee 0.611→0.588（自蒸馏确认偏差）；尝试 2：conf0.55 → 0.601。尝试 3（用户供 Roboflow 真实标注数据 referee-detection v4 + referee-signals v3 共 3,245 帧真实标签，合并 1,981 帧）@640 → 0.591（域差：外部 FIBA/特写 vs 本 val 广角小框）。**尝试 4 = 分辨率假设成立：同数据 @imgsz960 → referee Box 0.723 ✅ / player 0.856(+3pt) ✅ 双门槛通过**。根因复盘：三代 FTv4 全按 runbook @640，小目标裁判需 960（FTv3 基线即 960）。**新生产权重 `best_rf960.pt`**（player 0.856/Pose 0.834 + referee 0.723/0.653，全面超 best_50ep）已回传 `_annot/runs/pose_ftv4_cls/`；fastprep_pose.py 建议切换并配 imgsz=960 推理；pose_v4 已恢复纯净（1899 帧），外部数据在 `/root/autodl-tmp/rf_data/`（CC BY 4.0）可复现 |

## 二、附带交付（循环期间沉淀）

1. **22 变体真波形时长表**（edge-tts 实测 4.0-10.4s）+ 预算选句器——导演侧按 Hero 时长预算选句
2. **集成样例包** `agent/examples/hero_demo.py`（demo_input 角色，T5/T6 可直接接线）
3. **withdraw 语义与标注线 A-4 撤回规格（M1-M6）对齐核对**在案
4. **审计跨线风险核对**：probability/xfg_est 漏进解说的风险——T6 守门天然免疫（N17 用例）
5. 训练基建沉淀（本会话历史）：Omni-LoRA v1-v4 四代（锁定场 ↓42.1% 历史最优）、LR 扫描（5e-5 定案）、FTv4 二类、AutoDL 全自动管线模式

## 三、Remaining Gaps（交接清单）

1. **referee ≥0.70**：需人工标注（建议 200-300 框，标注线 A 系 backlog；referee 是支撑指标非 Gate blocker——player 类已达身份层解锁目标）
2. **needs_image 9 条复核**（4 sample + 5 十二-07）：需源视频帧，12-07 源在 4090 盘/YT 档案
3. **v5 数据组装**：待 fix 35 条由 framefeat Owner 回填后可组（规则已在 §50）
4. **AWS 侧语音（Nova Sonic 桥）**：账号/IAM 解卡后按 `agent/commentator/voice/bridge.py` 协议注释接线

## 四、资源状态

- 4090：本次开机任务已清（boot5×2 + 服务器挖矿），GPU 空闲，**可关机**（数据盘全保留）
- 本地：referee_boost/ 两版伪标签集 + best_refboost55.pt 实验档
- 循环：automation-161b5b63 随本报告出具即删除

## 五、一句话总结

T6 解说层齐装且三重验证（自测 19/19 + 独立冻结集 24/24 + 跨线规格对齐）；数据侧复核/净化完成；referee 门槛两次诚实尝试后确认需人工标注——**无假绿，所有 PASS/FAIL 带证据链可复查**。
