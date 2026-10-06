# T1 候选回合目验材料包（卡1 / 方案 §14.1 T1）

> 生成: 2026-10-06 conv-20261006-0345 | 帧源: sample 1s 帧窗口(±10s) | **人工目验 Top3 后冻结 episode**
> 帧在本地 artifacts/gold_prep/frames/(未入 git, 21MB); 本目录 candidates.json 为机读清单

## cand1: t=3359.36s holder=track_46(HOU) scv=-1.3568
- best_pass: target=track_47 dist_px=303.4 v=0.59 components={'open': 0.532, 'risk_norm': 1.0, 'gravity': 0.0}
- 窗口: 3349-3369s → frames/frame_003349…frame_003369

## cand2: t=3306.65s holder=track_518(HOU) scv=-1.0
- best_pass: target=track_519 dist_px=344.9 v=0.528 components={'open': 0.397, 'risk_norm': 1.0, 'gravity': 0.0}
- 窗口: 3296-3316s → frames/frame_003296…frame_003316

## cand3: t=3303.89s holder=track_419(HOU) scv=0.9399
- best_pass: target=track_388 dist_px=565.4 v=0.28 components={'open': 0.159, 'risk_norm': 0.597, 'gravity': 0.0}
- 窗口: 3293-3313s → frames/frame_003293…frame_003313

## cand4: t=3301.01s holder=track_419(HOU) scv=-0.6853
- best_pass: target=None dist_px=None v=None components=None
- 窗口: 3291-3311s → frames/frame_003291…frame_003311

## cand5: t=3341.83s holder=track_958(HOU) scv=0.6751
- best_pass: target=track_1021 dist_px=401.7 v=0.256 components={'open': 0.142, 'risk_norm': 0.548, 'gravity': 0.0}
- 窗口: 3331-3351s → frames/frame_003331…frame_003351

## 目验操作（B+C 人工）
1. 逐候选翻帧, 判: 攻防清晰度/身份可辨度/是否含 replay/cut/死球
2. 选 Top1 冻结为 episode(记录 seg 与 9 时点), Top2/3 备份
3. 冻结后用 validate_gold.py 产金标(工具: tools/mm/validate_gold.py, fixture=gold_episodes/gold_ep_001.fixture.json)