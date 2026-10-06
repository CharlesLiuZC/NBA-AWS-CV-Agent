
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

## BP-2b 卡4交付② b2 收尾 · 2026-10-06T04:3x

- 链路：b2 2501 帧上传 H800（397MB/191s）→ court_v2 GPU 推理（90 秒）→ 本地 solve（COURT_BATCH=b2 参数化）→ CVAT task11（单 zip 容器内上传 2501 帧 + 预放 b2_quads_v2 + 10 job 分 5 人）
- solve 分布：refine 156 / win 881 / pooled 233 = 51% 真实解；default 1231（49%，b2 段特写/难帧占比高，预放为默认框待人工）
- 验收：task11 三 job 抽验 6/6 逐位一致（首轮 5/6 为 frame 名映射假设误，按服务器 meta 名序复验全过）；task10 更名"[⭐b1 已审完毕·补漏]"降级
- 产物：tools/pred_court/{b2_v2.csv, b2_quads_v2.json}

## 批次2 · 卡4批量训练 · 2026-10-06 晚

| # | 模型 | 验收指标 | 判定 |
|---|---|---|---|
| J1 SHOTTYPE（yolo11n-cls 机位门控） | **top1 acc=99.6%**（480 valid 图二分类） | ✅ 超预期——特写/全景帧一判即中 |
| J2 REFEREE（yolo11n 裁判检测 960px） | **mAP50=0.987 / P=0.98 / R=0.96**（527 valid） | ✅ 卡3 referee 债务直接清偿（此前 0.611） |
| J3 BALL2（BALL→nbaball 广播域二阶段） | **ball mAP50=0.921 / P=0.942 / R=0.837** | ✅ 广播域补丁成功 |
| J4 COURTKEY（yolo11s 9 类 NBA 转播地标） | mAP50=0.696 / P=0.706 / R=0.725 | 🟡 可用（9 类含小目标 elbow/block；后续作 court_v2 陪练/伪标签源） |

- 排障：分类任务 data= 目录非 yaml；yolo CLI 权重路径含 runs/{task}/ 前缀（第四次踩）
- 权重位置：runs/classify/runs/court_v2/SHOTTYPE、runs/detect/runs/court_v2/{REFEREE,BALL2,COURTKEY}

## 批次3 · 高分辨率二阶段 · 2026-10-06 深夜

| # | 模型 | 指标 vs 一阶段 | 判定 |
|---|---|---|---|
| K2 REFEREE2（1280px 30ep） | mAP50=**0.991** vs J2=0.987 | ✅ 微升——裁判检测饱和 |
| K3 COURTKEY2（1280px 50ep） | mAP50=0.685 vs J4=0.696 | 🟡 持平——数据上限已现（非分辨率瓶颈） |
| K4 SHOTTYPE2（960px 25ep 早停@9） | top1=**99.2%** vs J1=99.6% | ✅ 640px 版即最优（更大分辨率无增益且更慢） |

- 排障：referee yaml 又被 sed 覆盖首行 train: → 重写+链式重启（第三次同类坑，需固化"插入 path 而非覆盖首行"）
- 全部链完赛，GPU 归零待令
