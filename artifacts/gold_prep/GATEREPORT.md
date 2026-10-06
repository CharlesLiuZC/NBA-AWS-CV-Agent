# 标注线 GATEREPORT（conv-20261006-0345 · 持续追加）

## R1 flagged 复核臂（质量门第②层）— 2026-10-06 03:3x
- 预注册验收: results_review.jsonl 覆盖 ≥95% flagged(352) + 复核后 flagged 显著下降
- 执行: review_flagged.py @ Hermes, qwen3-vl-plus 带原标注重读, 链式 sample(311)→12-07(41)
- 证据: `<见下方复核完成补笔>`（状态: 进行中→完成后补记）

## R2 T1 金标校验器（卡1 工具包）— 2026-10-06 03:3x
- 预注册验收: 正例 fixture PASS + 反例 fixture 正确 FAIL
- 命令: `D:/anaconda3/python.exe tools/mm/validate_gold.py …/gold_ep_001.fixture.json` → **PASS(9 时点/27 球员/45 court 点) exit=0**
- 反例 `_bad.fixture.json`（7 时点/模型 annotator/ground_xy 泄漏/holder 空/jersey 猜名/LAL 越界/词值 Z）→ **正确 FAIL exit=1**
- Schema: nba.gold_episode.v0（validator docstring 即规格）

## R3 候选目验材料包 — 2026-10-06 03:4x
- gate6_preview top5 → candidates.json + 65 帧窗口(±10s)本地就位(21MB, 未入 git)
- 断点: **episode 冻结需 B+C 人工目验**（材料已备到"人来即标"）；唤醒条件=目验完成

## R1 完成补笔（03:5x）— ✅ PASS
- 覆盖: 224/224 唯一 flagged 帧 = **100%**（≥95% 线）
- 效果: sample **311→83 (3.0%→0.8%)**；12-07 **41→5 (16.6%→2.0%)**——双双 <5% 验收线
- 命令: validate_framefeat.py 复跑（flagged 清单已刷新至各目录 _qa_flagged.json，残余 88 帧转下轮/人工）
- 溯源: results_review.jsonl @Hermes(sample_run/review, gameday/20251207_full/review) + 本地 _review_*.jsonl + 逐帧 `_review` 标记

## R4 Agent 目验臂（建议性质）— 2026-10-06 03:5x
- eyetest_candidates.py: 5 候选×4 帧 qwen3-vl-plus 打分 → eyetest_agent.json + eyetest_recommendation.json
- 关键发现: 污染=yes 全员一致(CCTV5/ESPN 台标为转播固有,不构成淘汰项——已写入推荐注记防误用)
- **Agent 建议 Top1 = cand4 (t=3301.01, 挡拆+轮转防守, clarity 8/identity 9)** —— 最贴合方案 §5 WindowRace 挡拆传球窗口;Top2 = cand5 (t=3341.83, clarity 9)
- 状态: 待人工确认冻结（一个确认词即触发小金标量产）
