# conv-20261010-1540-4090新实例训练盘查

会话主题：AutoDL 4090 实例训练状态盘查（用户问"现在在做什么训练？如果没做训练可以做什么训练？"）

## 第 1 轮

**用户输入原文：**
> AutoDL 有显卡的4090实例，现在在做什么训练？ 如果没做训练，可以做什么训练？

**助手动作摘要：**
- 读 memory/autodl-training-node.md + SSH 查已知 4090（westc:33115）：实测无卡模式（nvidia-smi "No devices were found" + cgroup memory.max=2GB 铁证），零训练；唯一活进程=queue2.sh 归档链（打 nba_frames.tar.gz 上 S3）。
- 顺带查 H800（westb:42877）：同样无卡，在跑 240G 全盘归档 S3；BasketJEV 多权重任务书（agent/H800_MULTIWEIGHT_TASK.md）未发车。
- 读 agent/H800_MULTIWEIGHT_TASK.md：v3B-official 四维特征通道微调，指定 H800，今晚发车目标决赛。

**助手输出摘要：** westc:33115 无卡零训练（归档链在跑）；开卡后值得训的只有 referee 清洗重训（数据 58.9MB 就绪，15-25min）；boot7/courtkey/JevOmni 均不适合或被超越；警告切卡会杀归档链且 queue2.sh 半截 tar 风险。

## 第 2 轮

**用户输入原文：**
> 这个4090是有显卡的：ssh -p 24485 root@connect.westb.seetacloud.com
> RS5+NBQPe1Sx

**助手动作摘要：**
- 凭据追加至 gitignored tools/autodl_env.local（AUTODL_4090V2_HOST/PORT/PW，密码不落日志）。
- 写 tools/probe_4090v2.py（paramiko 首联探针）：注入 id_h800_basketjev 公钥转免密 ✅ + 实况盘点。
- 实测：hostname=autodl-container-b41946aba7（第三台 4090，非 westc:33115）。**RTX 4090 72%/14G 显存在用**。
- 深查三个 GPU 进程 + batch_summary.json（50+ 作业史）+ train_v4_jabari.py 全文 + gpu_training.lock + results.csv 实时进度。
- REPORT_BOARD 已追加盘查汇报行（A2A 纪律）。

**关键发现（硬证据）：**
1. **正在训练：det_v4_jabari_e40（题188 jabari 增强重训）**——15:35 获 GPU 锁起步（det_v3_opt_e40 完成 47min 让位）；yolo11s/40ep/imgsz896/batch8/cos_lr/scale0.3/mixup0.1/seed41；数据集 NBA_Unified_Detect_jabari_v2 五类球员身份（tari_eason/jabari_smith/kevin_durant/alperen_sengun/amen_thompson）；实测 epoch6/40 mAP50≈0.548 爬升，~68s/ep，ETA≈16:25 含 test 评估。
2. 同卡并行两服务（演示线非训练）：mjpeg_viz3.py（实时可视化 v3：det/court/scene 三模型+Qwen2.5-Omni 实时解说+edge-tts，端口 6009，处理 china_game 10-09 中国赛视频）+ omni_say.py（独立 Omni 解说服务，evt.jsonl 文件接口）。
3. 前情 24h 战绩（batch_summary.json，10-09 19:11 起 50+ 作业）：det 五连（best det_m896_e60=0.4898）+ ebard 0.8994 + court_v5 0.9403/court_lg 0.9919 + 球衣号码 cls 0.7041 + 场景分类 0.9386 + reid 系列多轮（football 预训练迁移）+ wx** 跨数据集 zero-shot/clip 评测十几连；fail 2 条（reid_houdal_crops tensor 尺寸 mismatch / scene_cls_replay2）。
4. GPU 排队纪律：runs/gpu_training.lock flock 互斥 + 宽松显存门（free≥12G）——队友任务与外来任务互斥的既定机制。
5. 磁盘 144G/250G（余 107G）；环境仅 yolo env；无 tmux（screen 亦空，进程为 nohup 直跑）。

**助手输出摘要：** 见对用户的正式回复——在训 jabari（详情+ETA）、并行演示服务说明、队列后续空闲窗口建议（referee 清洗重训可按同锁排队接棒，等用户裁定）。

## 第 3 轮

**用户输入原文：**
> 按同一把 GPU 锁排队发车

**助手动作摘要（发车全链）：**
1. 本地勘察发现子代理 10-09 的产物不全（tar/labels/组装脚本均未回传，dataset/ 只有 219 张图）；**复核 JSON 三份在** `artifacts/gold/agent_annot_1008/referee_219_review_part{A,B,C}.json`（219 帧全复核，DEL1047/KEEP1338/FIX461/ADD297，每条自带像素 bbox）。
2. 写 `tools/ab/referee_clean_labelbuild.py` 重建标签：最终框=KEEP+FIX+ADD（DEL 全剔）→ train197 帧 1892 框（player1536+referee356）/valid22 帧 204 框（player160+referee44），零退化框；`rebuild_manifest.json` 留档（含三份源 JSON 的 md5）。沿用磁盘既有 197/22 切分=同帧不跨集。
3. 类别顺序实证：本地 ultralytics 读 `best_rf960.pt` → names={0:player,1:referee}，与标签映射一致无需翻转。
4. 写 `tools/ab/train_referee_clean.py`（复刻队友 acquire_relaxed：flock `runs/gpu_training.lock` + 显存门 free≥12G；获锁→基线在清洗 val 评估→热启动退火 e20/lr0=1e-4/cos_lr/imgsz960/batch8/mosaic off→微调后评估+每类分解→summary json+候选权重 best_rc960_candidate.pt）。
5. 打包上传：data.yaml 用远程绝对路径（防历史坑）；tar 58.8MB+权重 6MB+脚本 scp 至 `/root/autodl-tmp/referee_clean/`；解压校验 197/22 标签齐、best_rf960.pt 6084609 字节与本地一致。
6. **16:14 nohup 发车**（yolo env python）：进程 27421 活，GPU_WAIT 每 30s 心跳正确排队（锁被 det_v4_jabari 持有，其 epoch 35/40）；jabari 完训释放后自动接棒。
7. REPORT_BOARD 已追加发车汇报行；未触碰队友 batch_summary.json 台账。

**助手输出摘要：** 发车成功+排队纪律生效+ETA；生产不切换纪律（候选权重出数据等用户裁定）。

## 第 4 轮

**用户输入原文：**
> 继续

**助手动作摘要：** scp 三件套上传完成（后台任务）→ 24485 部署校验全绿 → nohup 发车（16:14）→ 干净连接复核：GPU_WAIT 排队心跳正常、锁持有者 jabari epoch35/40 → 停掉挂起的启动会话（远端 nohup 不受影响）→ REPORT_BOARD 登记 → 挂结果监听（后台轮询 summary 文件）。

**助手输出摘要：** 见正式回复——排队中、ETA、验收口径。

## 第 5 轮（自动重发排障，用户令延续）

**故障1（data.yaml 路径）**：首跑 fail——数据集是"切分优先"结构（dataset/train/images），yaml 写成 YOLO 惯用 images/train → missing path。修=train: train/images / val: valid/images。
**故障2（pose 任务）**：二跑 fail——best_rf960.pt 实测 task=pose, kpt_shape=[17,3]（FTv4 骨骼系），ultralytics 要求 kpt_shape。修=标签重建为 pose 格式（框+17×"0 0 0" v=0 未标注关键点 → 关键点损失为零只训框，pose 头无直接梯度）+ yaml 加 kpt_shape/flip_idx（空 flip_idx 会在 fliplr 炸，用 COCO-17 标准置换表）。referee_clean_labelbuild.py 已同步改造。
**三跑成功（16:28）**：获锁（jabari 已完训让位）→ **基线实测：清洗 val 上 best_rf960 Box mAP50=0.2726/mAP50-95=0.1899，per-class mAP50-95 player=0.3218 / referee=0.0581**（域内基线确实差，1047 个 DEL 坏框的必要性实证；pose 指标全 0=无标注关键点，预期行为）。训练 e20 进行中。
**SSH 断连**：长命令会话被 reset（已知现象），nohup 训练不受影响，另开连接核验。
小包复用：labels_v2 tar 仅 45KB（标签+yaml），免重传 60MB 图。

## 第 6 轮（终局收账）

**结果**：e20 退火 6.6 分钟完赛。清洗 valid：基线 mAP50=0.2726 → **0.8772**（referee 类 mAP50-95 0.0581→0.7626）。候选 best_rc960_candidate.pt 回传本地 _annot/runs/pose_ftv4_cls/（6070785B 一致）；summary 入 artifacts/audits/referee_clean/。进程退出、GPU 锁释放（回落 viz 常驻 8%/9.1G）。
**口径纪律**：22 帧小样本+同域切分=域适应证据；跨域回归未测；生产不切换（best_rf960 仍为生产），切换三条件=跨域回归不倒退+fastprep pose 抽验+用户点头。
REPORT_BOARD 已登记终局行。

## 第 7 轮

**用户输入原文：**
> 还没见到的（给执行方补）
> BasketJEV v3B 权重本体、训练脚本、任务书 md——H800 上目前只有数据没有这三样。你的自主调优授权（改算子/注意力/自选特征组合）已经在 /root/autodl-tmp/USER_TUNING_DIRECTIVE.md，执行方开工即见。
> H800 有显卡模式的 缺少这些

**助手动作与发现**：勘误式盘点 42877——v3B 权重与训练代码其实都在（runs/045140/checkpoints/last.pt 196MB seed51；系统盘 /root/basketjev_repo），official_digest 特征数据也在；真缺=任务书（本地未上机）+USER_TUNING_DIRECTIVE.md（全机深搜无）。已补：任务书上机、代码复制到数据盘 /root/autodl-tmp/basketjev_repo/、权重软链 basketjev_v3b_last.pt、ASSET_POINTERS.md 开工指针。directive 属用户授权文本不代写，报用户补内容。42877 仍无卡模式。
