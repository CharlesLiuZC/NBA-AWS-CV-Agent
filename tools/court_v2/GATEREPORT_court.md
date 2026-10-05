
## BP-1 V2 三指标分报 · 2026-10-06T03:32:48

- ① corner_err_px: p50=None / p90=None / mean=nan ｜ 分母 0/200 GOLD-200 帧任务帧(剔除 B0 帧) ｜ gold sha=b0a63fa6fb55c0b8 quads sha=06a7872c7aea799b
- ② line_dist: p50=0.7ft / p90=2.7ft｜ 像素回投 p50=0.0px ｜ 分母 15 簇 × 8 线点 ｜ model sha=680f85f1bf687fc1 ｜ 待预注册
- ③ foot_err_m: N/A（需脚点世界真值——等卡1(T1 小金标线)的 V2 几何 held-out 金标）

## BP-1 V2 三指标分报 · 2026-10-06T03:33:38

- ① corner_err_px: p50=57.6 / p90=171.2 / mean=105.0 ｜ 分母 190/200 GOLD-200 帧(gold键strip前缀对齐quads_v2;B0帧天然不在b1段=自动剔除) ｜ gold sha=b0a63fa6fb55c0b8 quads sha=06a7872c7aea799b
- ② line_dist: p50=0.7ft / p90=2.7ft｜ 分母 15 簇 × 8 线点 ｜ model sha=680f85f1bf687fc1 ｜ 待预注册
- ③ foot_err_m: N/A（需脚点世界真值——等卡1(T1 小金标线)的 V2 几何 held-out 金标）

## BP-2 court_h_observation 产品化 · 2026-10-06T03:5x

- 产物：`tools/pred_court/court_h_observation.json`（`COURT_MODEL=v2 COURT_OBS=1 solve`；QUADS 不重写，基线 sha=06a7872c 保持）
- 结构：frames×2500 {seg_id, H(world_ft→px), quad_px, valid, src, invalid_reason} + segs×206 切镜段表(起止帧/has_H) + provenance
- 验收证据：①原子内验 H@ft四角 vs quad_px 5帧 max=0.047px（≤0.1px 舍入上界，线由 1e-3 修正——原线未计 quad 0.1px 舍入）②跨 run 确定性 vs 部署 quads p50=0/max=0px（solve 完全可复现实证）③valid 2497/2500（refine 1426/win 1029/pooled 42；invalid 3=b0 兜底，原因字段完整）
- 教训：obs 初版 H 方向注释反（实证法定位：ft 四角双向投影）；验收线必须先推数学上界再定
