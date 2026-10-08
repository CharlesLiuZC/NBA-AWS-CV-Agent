# 云端训练全景 + H800 过夜批量训练规划（2026-10-09 00:5x）

> 主Agent 汇编。来源：conversations/ 全量 32 个训练相关会话精读 + agent/MAST-log/REPORT_BOARD + 记忆 6 份 + docs/AWS训练22坑手册/DATA_MAP + **H800/4090 实机探测（10-09 00:2x-00:4x）**。
> 用途：H800 对话窗过夜批量执行的总底座。**夜链已发车**（见 §6）。

---

## 0. 一句话总览

**H800（westb:42877）实测开机且完全闲置（80G 显存 0% 占用）——已发车 auto_night2 过夜链（LAYA FT 修复 + BasketJEV 显著性 16 连 + shift 鲁棒增训，预计 ~6.5h 后自动关机）；4090（westc:33115）=新实例 ab4341a2e0 密码锁住（旧免密钥随实例重置失效），盘上 170G 数据待用户给密码后核验。**

## 1. 实机现状（10-09 00:2x-00:4x 亲测）

| 机 | 状态 | 关键事实 |
|---|---|---|
| **H800 westb:42877** | **开机·闲置→已发车夜链** | 80GB 显存 0MiB/0%；/root/autodl-tmp 320G 用 176G（145G 剩）；无 tmux 只有 screen；三 conda 环境 basketjev/jevomni/laya 齐备；连接=`ssh -p 42877 root@connect.westb.seetacloud.com`（密钥 `~/.ssh/id_h800_basketjev`） |
| **4090 westc:33115** | **开机但密码锁** | SSH `Permission denied (publickey,password)`——10-08 实例重置为 ab4341a2e0（系统盘 30G 无数据盘），旧密钥失效；与 westb 同挂**文件存储 fswestb1（20T/用1.6T）**但 SSH 认证独立 |
| AWS SageMaker | 账号被组织方重置 | 训练线不可用（等重新配给），过夜主战场=H800 |

**H800 盘上数据实测**：datasets/ canonical 20G + decision_v1 51G + decision_v1_shift300 13G + shift500 13G + raw 3.6G + laya_ft_train(_clean).jsonl 120M；runs/ 12+ 次 finetune 产物（最新 20261008-234737）；checkpoints/ 空；basketjev/models/jevomni = **1.1G 只有配置壳（权重 403 没下来）**。

## 2. 训练线全景总表（12 条线终态）

| 线 | 机 | 终态 | 关键指标 | 卡点/未完成 |
|---|---|---|---|---|
| **BasketJEV 决策模型** | H800 | ✅ **day5 干净终局 ADOPT_V3B**（commit 04a8309d7） | v2-clean 91.37/.8826 vs **v3B-clean 91.44/.8850**；v3 污染版曾 93.2/.891；T0 前移 -0.5s 仍 83.6%（真预测能力）；no-graph -35.7pp；p50 7.85ms | **优势单 seed 未过显著性→夜链 Stage B 补 8 seeds**；shift 鲁棒未训→Stage C |
| **LAYA 对照基线** | H800 | ⏸️ FT 崩 | zero-shot 24.75%≈随机；62k 导出+bench 通道就绪 | **laya 0.4.0 库 bug**：calibration 路径 device='cpu' 传给 _forward（weight 在 cuda）→FT 必崩→模型没存→bench FileNotFoundError。**补丁已写好随夜链 Stage A 自动应用** |
| **JevOmni 离线 Teacher** | H800 | ⏸️ **权限阻塞** | 底座=Gemma4UnifiedForConditionalGeneration（非 Qwen），72GB | **HF 403=gated 模型权限拒绝（非网络）**，hf-mirror 同样受限；需用户提供有权限的 HF token 才能继续；夜链仅做 20min 试探留证 |
| **omni 解说 LoRA v1-v5** | 4090（旧） | ✅ v5 新王 | v5 锁定场 ↓44.1%（zh4089+en2000，15min） | runs/omni_lora_v1（135 ckpt 含 ckpt-6648 终版 5.1G）在 4090 旧盘**待核验** |
| **omni v7（AWS 复刻）** | SageMaker | ✅ Completed | -43.5%/-39.4%，50.5min/$1.2 | boot8（en 主导）/boot9（中文扩量 v9）备选未跑 |
| **RF-DETR PK + r1i** | SageMaker | ✅ r1i 终局 | **PK：RF-DETR IoU 0.842 > YOLO 0.788**；r1i ep2 mAP50:95=0.9512，2.55GB 产物已落 4090 | test116 关键点精度 harness 复评未做；九车八坑全档在 22 坑手册 |
| **pose-s/pose-n** | SageMaker | ✅ 三车撞闸 Stopped | **n-121617 最优：ep34/40，Pose-mAP50 0.785/50-95 0.438**（val 已平台，补 6ep≤0.4%增益=噪声） | r2/fast checkpoint 从未落 S3（Stopped 即丢）；n 线差 6ep 属噪声级，不再续 |
| **court_v2（27kpt）** | 旧 H800 | ✅ 现役主马 | GOLD-200 R2FULL p50=54.2/p90=124.9 | court_v2.pt 在本地 `_annot/spatial/`；队友 court_v8s_seg 0.945 有划分泄漏不作数（分析方案 v1 §5.1） |
| **court_v3（33kpt）** | SageMaker | ✅ 完训但换装否决 | B 框 mAP50=0.9916 但澳门 16 帧 31.25%<75% | 已被 court_v2 取代 |
| **referee 裁判** | 旧 H800 | ❌ 伪标签路线撤回→数据已清洗 | best_rf960 基线 0.723/0.856；referee_219 复核完成（DEL 35.2% 噪声剔除） | **清洗后重训待排期**：需本地把 219 决策回灌组装成训练集再上传（回灌组装未做）；伪标签路线勿再烧 GPU |
| **ball_det 球检测** | 4090→H800 | ✅ 收官 | mAP50=0.905（H800 60ep/9.5min） | opencv_abu 14,985 图 662MB 增强数据在哪台待核（find 未见于 westb datasets/） |
| **FTv4 姿态/18模型链** | 4090/旧H800 | ✅ 定版/⏸️丢失 | FTv4 player 0.826；18 模型 runs 随 westb:35048 释放全丢（COURT48 0.986 等） | **7 模型重训链 ~3h：数据已重建但建在 westc（4090）**，等 4090 解锁；court_big/ball_big/player_big 大数据集未拉取 |

## 3. 4090 卡点专项（你点名的）

1. **当前卡点=SSH 密码锁**：实例重置后（ab4341a2e0）旧免密钥失效，`Permission denied`。**解锁只差你在 AutoDL 控制台给一次密码/注入公钥**。此前 21:5x 的 Connection closed=Clash 假 IP（另一现象，等 30-60s 重试即过）。
2. **盘上应有**（DATA_MAP+日志推断，待实机核验）：nba_aws/recovery 56G（S3 收割 125,377 对象 100%：media 47 场解说 mp4 唯一副本 39G/frames/proof/code）；model 五件（r1i 2.55G/r3b 110M/n-121617 36M/s-121618 112M）；旧线资产（omni v1-v5 runs+Qwen2.5-Omni-7B 21G+nba_frames 24.76G+pairs 全量+pending_4090 包）。D 盘另有核心 37G 镜像（**含 omni 基座唯一完整副本 21G**）。
3. **未完成任务**（对话记录全量）：①7 模型重训链（court48/courtkey/shottype/referee/nbaball/ball3，数据已在 westc 建好）②court48 重训→b1/b2 全量推理→伪标签扩量 ③boot7/boot8 omni（pending_4090 包就绪）④referee 清洗重训 ⑤YOLO26 冻结 A/B（批过未执行）⑥court_big(8640)/ball_big(14881)/player_big(9900) 未拉取。
4. 历史事故教训：v5"早夭"=guard 自动关机撞探针窗口（假故障）；boot5 首发撞 RF key 401→自动关机止损（零损失）。

## 4. H800 坑清单（过夜执行必读，浓缩 15 条为 8 组）

①关机只有 `/usr/bin/shutdown`；banner 立失=已下电，控制台为最终权威。②cgroup 内存 **128G**（非 1T）→ 已用 memmap 方案；**无卡模式仅 2G**。③pkill/pgrep -f 自匹配自杀（4 踩）→kill/convert/start 三独立调用。④npz 随机访问饿死 GPU→mmap_convert 拼大 npy。⑤系统盘 30G→产物全数据盘+链头 disk gate。⑥GitHub 1KB/s→`source /etc/network_turbo`；HF→hf-mirror（gated 模型照样 403）。⑦yaml 内嵌绝对路径上传必被覆盖→目标机生成。⑧`ls -dt` 取最新 run 有 race→从各自 log grep RUN_DONE。

## 5. 夜链先例（auto_night 模式已完整走通一次）

`basketjev/scripts/auto_night.sh`（10-07 实战闭环）：Gate 判据（不达标自动重试一次）→ split 隔离 mmap 重建（防泄漏）→ finetune → 校准 → test 独立重算 → SUMMARY.json 落数据盘 → 自动关机；10h 硬超时兜底。**auto_night2 直接继承全部纪律。**

## 6. 已发车：auto_night2 过夜链（screen 9420.night2，00:43 启动）

**设计原则：全部数据已在 H800 盘上，零外部依赖、零网络依赖；GPU 串行独占不双跑；CPU 并行做 JevOmni 试探；每段 Gate 降级不阻塞；预计 ~6.5h → 明早 ~07:1x 自动关机，报告全部落数据盘。**

| Stage | 内容 | 预计 | Gate/验收 |
|---|---|---|---|
| A | LAYA device 补丁（幂等 sed 进 laya/train.py `_forward` 首行强制 model 设备）→ clean FT（61550 items, 1ep, micro32×accum4）→ bench 800 条 test | ~1h | 模型目录存在才 bench；补丁锚点缺失则跳过留证不阻塞 |
| B | **BasketJEV 显著性 16 连**：v2 与 v3B(`--court-edges`) × seeds 43-50，各 6k 步@batch512（单次实测 13min）+ calibrate + test 评估 → `SEED_VARIANCE.txt`（mean±std + Welch t，纯手写） | ~4.8h | 单 seed macroF1>0.85 防训崩；verdict=V3B 显著(t>2)/不显著但零成本保留 |
| C | shift 鲁棒：mmap shift300/500（CPU）→ v3B 热启动 3k 步 on shift300 → shift300+shift500 双 eval → SHIFT_ROBUST | ~0.5h | 目录/split 缺失自动 SKIP 留证 |
| 并行CPU | JevOmni hf-mirror 权限试探（20min 超时，HEAD config.json） | - | 403 则记录 `JEVOMNI_GATED`（结论=gated 需 token，非网络） |
| 尾部 | SUMMARY_NIGHT2.json 汇总 → `/usr/bin/shutdown` | - | watchdog 10h 硬超时（杀进程也出报告关机） |

心跳：`/root/autodl-tmp/logs/night2/night2_status.json`（stage 级）；日志 `/root/autodl-tmp/logs/night2/`+`/root/autodl-tmp/reports/ftn_*`；**取消命令=`pkill -f auto_night2`（注意自匹配坑，用独立 ssh 调用）**。三件套源码：本地 `basketjev/scripts/{auto_night2.sh, laya_patch_device.py, seed_variance.py}`。

## 7. 未纳入过夜的任务与原因（明日决策清单）

| 任务 | 未纳入原因 | 解锁条件 |
|---|---|---|
| JevOmni 72G 底座 | **HF gated 权限 403**（Gemma4Unified），mirror 同样拒 | 用户提供有权限的 HF token（或换非 gated 底座重议 P5 轨） |
| 7 模型重训链 + court48/b1/b2 推理 | 数据建在 westc（4090）盘上 | **4090 解锁**（用户给密码）→ 若给，可 4090 跑 3h 链与 H800 并行 |
| referee 清洗重训 | 219 决策回灌组装（本地把 KEEP/FIX/ADD 转训练集）未做 | 本地组装（~半天）→ 打包上传 H800/4090 |
| omni boot8/boot9 | 4090 旧环境+pending 包在 westc | 4090 解锁后按 boot7 一键包跑 |
| V3-C | 环境互斥+AGPL | 冻结期不动 |
| AWS 全线 | 组织方账号重置未配给 | 门户出现 AWS console 链接 |

## 8. 明早收账清单（~07:1x 后，开机即取，数据盘保留）

1. `cat /root/autodl-tmp/reports/SUMMARY_NIGHT2.json` + `SEED_VARIANCE.txt` + `SHIFT_ROBUST` 两 eval + `laya_basket_ft_clean.json`
2. 判定：①V3-B 显著性 verdict（t>2 → 决赛叙事可写"显著"；不显著→如实标"零成本采纳"）②shift 增训对 T0 前移口径提升幅度 ③LAYA clean FT vs zero-shot 24.75% 提升
3. 产物回传本地 + commit 报告 + REPORT_BOARD 登记
4. 若 Stage A 仍崩：拉 `logs/night2/laya_ft.log` 新栈（补丁未覆盖的第二路径）

## 9. 4090 解锁待办（用户给密码后立即可做）

核验 56G+旧线资产完整性 → 7 模型重训链 3h（screen 链）→ b1/b2 全量推理 → omni boot7 包 → 大数据集三件拉取（turbo/镜像）。4090（24G）与 H800 并行不抢卡。


## 10. 状态勘误与解锁（2026-10-09 01:5x 追加）

- **JevOmni 解锁**：`akhilaaa3/Jev-Omni` 为 apache-2.0 公开模型（非 gated，§2 表中"gated 权限阻塞"作废）；token+aria2 16 连接已开下载（11MB/s，ETA ~30min）。训练/评测计划见编排合同 §T6（J0-J3）。
- **夜链事故与修复**：dawn watcher 因非交互 shell 无 SCREENDIR 误判 night3 结束 → 00:53 dawn 提前发车与 night3 并行抢卡 → 01:3x 处置（杀 dawn 保 night3 独占，watcher2 改 SUMMARY_NIGHT3.json 文件标志检测）；处置中第 5 次踩 pkill -f 自匹配坑（ssh 会话自杀，已固化"kill 用独立调用+按 PID"纪律）。
- **4090**：用户已开机但为**无卡模式**（cgroup 2G）且 SSH 仍密码锁——盘查与迁移待密码；迁移评估见合同 §T7（经 fswestb1 共享存储，7 模型链数据 <2G 优先）。
