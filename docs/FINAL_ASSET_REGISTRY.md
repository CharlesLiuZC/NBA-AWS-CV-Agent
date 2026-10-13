# 最终资产登记表（FINAL_ASSET_REGISTRY）

> 2026-10-13 收尾产线产物 · conv-20261011-2215 R11 · 用途：项目封存后唯一资产索引
> 快照目录：`artifacts/registry_20261013/`（含 H800/4090 实例资产清单快照，实例释放后即唯一索引）

## A. 本地已核指纹权重（md5 实算 2026-10-13）

| 资产 | 本地路径 | 字节 | md5 | 云副本 | 裁决 |
|---|---|---|---|---|---|
| court_v2.pt（初赛主马，GOLD-200 p50=54.2） | `_annot/spatial/court_v2.pt` | 20,988,417 | `ef137ee2ef746327a52ae5a37396755e` | S3 court 王朝 12 权重批 | **存档保留** |
| best_rf960.pt（生产 referee） | `_annot/runs/pose_ftv4_cls/best_rf960.pt` | 6,084,609 | `6248c8393b79d04eb5972acf192a140f` | S3 CV 权重批 | 存档保留 |
| best_rc960_candidate.pt（清洗退火候选，域内 mAP50 0.877） | `_annot/runs/pose_ftv4_cls/best_rc960_candidate.pt` | 6,070,785 | `fc7a8669ca5a79e6b67653b3f8512fa9` | 未确认在 S3 ⚠️ | **比赛已结束，候选永不转正→存档** |
| playnet.pt（外部权重登记防丢，sha256=179adc63… 见 experiments/basketevent/README.md） | `experiments/basketevent/checkpoints/playnet.pt` | 1,813,273,995 | md5 `67bcdf9749dfc5456d23e5d4244e5417` | HF 可按 revision 重下 | 可弃（登记即保命） |
| omni LoRA v1-v4 本地四代 | （已删） | — | — | S3 七代覆盖 | 已随删批2 处置 |

## B. S3 已核验资产（10-10 四实例推送批 head 逐对象核验）

桶：`s3://nba-hackathon-489230204058-team41/`（us-east-1，主办方账号，何时失效听主办方）

| 前缀/类目 | 规模 | 备注 |
|---|---|---|
| Qwen2.5-Omni-7B 基座 5 分片 | 20.8G | 与本地 aws_recovery 档案 20.83G 逐字节同尺寸 |
| omni LoRA 七代 adapter | ~40MB/代 | v5/v7/v9 最优代只在此处 |
| court_v2 王朝 12 权重 + CV 权重批 | — | ftv4_rf960/ball_det/ftv3/yolo26n |
| BasketJEV best.pt | 196,267,775B | = v3B seed51（acc 0.91442 锁定评测本尊）；4090 上 188M 副本一致 |
| 数据集 39G 批 | 39G | rf_6sets/ftv4_cls/en_archive/nba_frames24.7G/referee_clean 等 |
| 媒体 11G | 11G | CCTV/比赛素材 8.2G/ wx/B站16部 |
| kb/chunks.jsonl + S3 Vectors | 82.6MB + 85,730 向量 | 检索实测过的 KB 底座 |
| h800-westb-42877/ 归档 | 123.1G（8/10 段） | **datasets 段缺 80-90G（见 D-3）** |

## C. 实例资产（快照在 artifacts/registry_20261013/，2026-10-13 实测两台均为无卡模式+零任务）

**H800 westb:42877**（数据盘 261G 用 82%）：datasets 177G / v9 30G / basketjev 24G / runs 8.7G / mig4090 4G / laya 1.6G / bj_aws_migrate.tgz 1.6G
**4090 westb:24485**（数据盘 145G 用 58%）：nba(回收镜像) 91G / models 21G / **match_videos_20261009 17G** / **houdal_20261009 16G** / basketjev_v3b_last.pt 188M / referee_clean 156M

## D. 裁决单（等用户拍板）——⭐2026-10-13 更新：AWS S3 权限确认失效，归档目的地改道百度网盘

1. **两台实例释放**：两台均无卡+零任务，纯烧无卡费率——**建议全部关机/释放**（控制台操作，不可逆）。
2. **4090 match_videos_20261009 17G + houdal_20261009 16G**：S3 媒体批只有 8.2G——实例版可能更全。~~S3 补传~~ → **改道：实例装 BaiduPCS-Go（已就绪）直传百度网盘**，等用户 BDUSS 登录态后一键跑（实例→百度国内骨干通常 5-20MB/s，33G≈0.5-2h）。
3. **H800 datasets 缺段 80-90G**：BasketJEV 线已收官（AWS job8 acc 0.9150↔H800 0.9151 全绿），SportVU linouk23 源可重取——**建议弃**；若要保：BaiduPCS-Go 同法可传（H800 侧工具已装）。
4. **OSS nba-aws 76.3G**：nba-frames/b1/b2/kb/train_data 活体验证在。KB 底座若长期保留→留（月费低）；否则清空。
5. **aws_recovery_1007 档案 ~37G**：含 omni 基座 20.8G 三重冗余可修剪（会破 recovery manifest 完整性）——建议上百度网盘后本地释放（本地上传受 2.5MB/s 出口天花板，37G≈4h 过夜跑）。
6. **腾讯云 buge/Hermes**：buge 挂着作品最终入口(/console/games/ 200)，Hermes 200——不再演示即可下线。
7. **工具就绪状态（2026-10-13）**：BaiduPCS-Go v4.0.2 三端部署完成=本地 `D:\tools\baidupcs\`（exe 已解压）+4090 `/root/baidupcs/`（--version 过）+H800 `/root/baidupcs/`；唯一缺口=BDUSS 登录态（等用户提供，凭证入 tools/baidu_env.local gitignored，不入库不入日志）。

## E. 百度网盘归档终态（2026-10-13 18:2x 完成 · 账号 yabimozhi · 6TB）

| 批次 | 内容 | 状态 | 远端位置 |
|---|---|---|---|
| P0-4090 | match_videos_20261009 + houdal_20261009（tar 分卷 10 卷） | ✅ 32.58GB 全落盘 | `/NBA-AWS-Archive/4090_24485_tars/` |
| P0-4090 直传 | basketjev_v3b_last.pt 187M + referee_clean.tar 155M | ✅ | `/NBA-AWS-Archive/4090_24485/` |
| P1-本地 | datasets_bundle 3卷 + annot_dataset_bundle 2卷 | ✅ 16.25GB | `/NBA-AWS-Archive/local/` |
| P1-本地 | g2-other / proof / bili_up_tmp / model_small / recovery_manifest / train_omni.tar(472M) | ✅ | `/NBA-AWS-Archive/local/` |

**分卷重组说明**：`cat match_videos.tar.part-* > match_videos.tar && tar -xf match_videos.tar`（houdal 同理；datasets/annot 同理）。
**P2 v8 ✅完成（18:45-21:2x）**：4090 nba 剔除 soccernet_reid 28G（公开）+ ext_repos 7.8G（GitHub）后 15 分卷 ~48G 全落盘 `/NBA-AWS-Archive/4090_24485_nba/`（15/15 对账 DONE flag）；**勘误：media 41.9G 不在此机**（10-08 回收时"有本地/OSS原件不拉"，CCTV 全场 OSS 双备份），"唯一副本"警报解除；models 21G 公共可重下不传。H800 datasets 缺段 80-90G 建议弃（SportVU 源可重取）。
**实例状态：🟢🟢 全绿灯——P0/P1/P2 全部落盘百度（合计 ~97G），4090/H800 已无任何唯一副本，两台 AutoDL 实例可立即释放（控制台操作）。**

## F. 四台 AutoDL 实例归档全终态（2026-10-14 03:1x 全部完成 · 百度网盘合计 ~253GB）

| 实例 | 批次 | 内容 | 落盘 | 远端位置 |
|---|---|---|---|---|
| 24485(队友4090) | P0+P2 | 比赛素材+v3B权重+referee_clean+nba镜像 | 32.58G+54.45G | `/NBA-AWS-Archive/4090_24485_tars|4090_24485|4090_24485_nba/` |
| westb:35048(H800) | v10 | 全盘(court/sportcenter/datasets/web/referee/b2等) | 16.79G(5卷) | `/NBA-AWS-Archive/h800_35048/` |
| westc:33115(旧4090) | v9b | recovery_1007镜像(**media 39G**)+runs训练史+frames+data等 | **133.27G(35卷)** | `/NBA-AWS-Archive/westc_33115/` |
| 本地 | P1 | aws_recovery段+标注数据集+bili素材 | 16.7G | `/NBA-AWS-Archive/local/` |

**未传（有意剔除，均可重下/冗余）**：venv×3 22G / models 21G / nba_frames 解压目录 24G（tar 包已传）/ soccernet_reid 28G（公开）/ ext_repos 7.8G（GitHub）/ torch wheel。
**westc 特记**：132G 打包遇盘满（92G 余量），救援 v9b=已有 24 完整卷直传+传后删卷腾空间+剩余源二批重打（截断卷 part-ae 跳过，其内容=nba_frames.tar.gz 前缀，二批以解压目录整体重打覆盖）；media 39G 实锤在 westc recovery_1007 内已归档。
**🟢🟢🟢🟢 四台全绿灯：AutoDL 全部实例（24485/42877/33115/35048）均可立即释放。**
