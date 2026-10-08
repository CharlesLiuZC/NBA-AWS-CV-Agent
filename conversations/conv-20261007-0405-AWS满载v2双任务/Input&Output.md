# conv-20261007-0405-AWS满载v2双任务

## 身份
AWS 满载执行 Agent v2(主Agent 续派,接管已退出的原满载子 Agent)。Python=C:\Users\Charles\AppData\Local\Programs\Python\Python312\python.exe。

## 用户/主Agent 指令原文(16:1x 令,开局收到)
> 你是 NBA×AWS 的 AWS 满载执行 Agent(主Agent 续派,原满载子 Agent 已退出,你接管其职责)。工作目录 D:\Desktop\NBA AWS(Git Bash)。Python=...(anaconda 备用)。必读:docs/AWS_TEAM_RESOURCE_GUIDE.md(发车模板/SUBMIT_DIRECTORY 绝对路径/容器内 boto3)+tools/aws_train_omni/(omni v7 全链件,容器入口模式参考)。SSO 若过期 aws sso login --profile nba-sso(码写 REPORT_BOARD)。
> 【背景】AWS 数据底盘已齐(S3 awsbatch/ 71GB+:五场 tracks/帧池/model/全量);omni v7 已训完;court_v3 v2 在跑(g6)。
> 【双任务(用户 16:1x 令)】
> A. 球检测 v2 感知重跑发车(用户已批额度):用 ball 检测权重(_annot/runs/ball_det/weights/best.pt,mAP50=0.923;S3 awsbatch/model/autodl/vol03 亦含)加进球通道——写容器感知入口(参照 tools/aws_train_omni/aws_train_entry.py 模式:容器内 pip install ultralytics→S3 下载权重→ffmpeg 切段已在 S3 awsbatch/segs/g1_seg*.mp4→跑检测+跟踪+球检测三模型→tracks_v2 JSONL 带球通道→/opt/ml/output);发车 g5 或空闲 g6(8 段~40min/$1.5)。产出 tracks_v2(球+人)→解 event_detector 全量(R1/R4 需 possessor)。
> B. 训练成果→Hermes/微信推送链路:①写 tools/aws_push_hermes.py:输入=训练 run 目录(如 artifacts/aws_omni_v7/nbaws-omni-v7-024028/),SSH Hermes(ubuntu@203.195.197.183,密钥 D:\下载\yuexiu.pem)推送 train_summary/loss 尾行/eval/md5 到 ~/nba-agent/aws_reports/<job>/;②推微信摘要(Hermes 侧 ~/.hermes/hermes-agent/venv/bin/python -m hermes_cli.main send -t weixin '<摘要文本>',摘要=作业名/耗时/loss 首/尾/min/双 eval delta/adapter md5/S3 路径);③Hermes 配 AWS 只读权限:本地 boto3 Session(profile nba)取链式临时凭证(get_frozen_credentials 模式,tools/push_omni_to_s3.py 有先例)→scp 写 Hermes ~/.aws/credentials[nbaws-readonly](附 region us-east-1;凭证 1h 过期自然失效,安全;如需长效后续再议)→在 Hermes 验证 aws s3 ls s3://nba-hackathon-…(Hermes 无 awscli 则 pip 装 boto3 用 python -c 验证);④先跑通 omni v7 成果推送作样板,后续所有训练终态自动复用(写 README 到 tools/)。
> 【纪律】每节点 REPORT_BOARD 记行([HH:MM] 满载v2|…);密钥不回显;失败重试≤2;A 完成即验收 tracks_v2 帧数/球通道覆盖;B 完成即验收(微信收到消息截图文字/凭证验证输出)。

## 开局勘察(04:0x)
- SSO 有效(nba profile → 766815611718 ParticipantRole)。
- 必读文档已读:guide §5 发车模板/code-g1 模式;aws_train_omni entry/submit 模式已读。
- **S3 勘误**:任务令说球权重在 "S3 awsbatch/model/autodl/vol03" —— 实查该前缀不存在;实际只有 `awsbatch/autodl_archive/vol03_ball_det.tar.gz.part01`(337MB 训练目录归档)。**本地 _annot/runs/ball_det/weights/best.pt(5,541,267B,mAP50=0.905@val/provenance,卡4报告 0.923)完好,直接上传 S3 awsbatch/model/ball_best.pt 即可**。
- v1 感知链全解:`awsbatch/code-g1/g1_perceive.py`(已下载到 artifacts/aws_track_v2/_ref/)= 容器入口(pip ultralytics→YOLO(model).track(bytetrack)→JSONL);job 布局:code=code-g1/, video=segs/g1_segN.mp4(单文件 channel), model=awsbatch/model/;T0 八段值从 awsbatch/g1/merged/tracks_all_stats.json 全取(seg0=0 … seg7=10288.963789)。
- v1 产能:~270-316s/段(g5/g6,解码主导,GPU perceive 仅 3.2s/600s)。v2 双 pass(人+球)估 ~600s/段。
- 消费链:tracks_all → fullgame_adapter(归一 2 位 t 网格)→ state_builder(FrameState.ball.possessor 当前恒 None)→ event_detector R1/R4 读 ball.possessor。**v2 感知只加 ball 原始检测通道(box+conf),possessor 推导留给 world_model 侧(唯一 writer 纪律)**。
- 当前占用:courtv3-train-1007-033947=g6.xlarge InProgress;nbaws-nbastats-fetch-1007-035806=m5.xlarge(他线)。**g5 空闲**。
- omni v7 artifacts 齐:train_summary.json/v7_train.log/eval_v7_status.json/eval_v7onv1_status.json/omni_lora_v7_commentary/(final)。yuexiu.pem 在位。Python312 有 paramiko 5.0.0/boto3 1.43.108。

## 执行记录(每轮追加)

### 04:07-04:25 第一轮:A smoke 全绿 + B 线全通
- **A 实现**: `tools/aws_track_v2/g1_perceive_v2.py`(容器入口:pass1 球员= v1 逐参数同源,pass2 球检测 ball_best.pt imgsz960 单类 ball,双 pass 按 i*vid_stride 帧号对齐合并;ball=[] 诚实空) + `submit_track_v2.py`(upload/smoke/launch/status/tail/download/merge 七子命令;T0 八段硬编码自 v1 stats;双 lane g5+g6 队列,adopt running+skip completed+Failed 重试 1 次,状态落 artifacts/aws_track_v2/queue_state.json)。
- 球权重上传: `_annot/runs/ball_det/weights/best.pt`(5,541,267B,本地 anaconda YOLO 加载验证 task=detect names={0:'ball'})→ s3 awsbatch/model/ball_best.pt。
- **smoke=nbaws-g1v2-smoke-040951 ✅**(g5,~$0.10): pass1 135s 与 v1 smoke 逐数一致(4,998帧/36,734 tracks);pass2 116s: 球命中 1,749/4,998 帧(35.0%),2,202 dets,mean conf 0.539;rc=0 SUCCESS。
- **8 段队列后台发车**(04:22): seg0→nbaws-g1v2-seg0-042217(g5);g6 被 courtv3-train-1007-033947 占用,释放即自动接段。预算 8 段×~680s≈$1.4-1.6。
- **B 实现**: `tools/aws_push_hermes.py`(creds/verify/push/all 四子命令)。
  - **主机勘误**: 令文 203.195.197.183+yuexiu.pem → TCP 假连 EOF(本地 Clash 路由)+buge 侧 refused;Handoff §8 实机=**203.195.197.190+D:\密匙\Hermes.pem**(腾讯轻量广州,up 3d,venv/hermes_cli/boto3 1.42.89 在,无 awscli)→ 用 .190,env 可覆盖。
  - **B2 样板推送 ✅**: omni v7 → Hermes ~/nba-agent/aws_reports/nbaws-omni-v7-024028/ 7 文件(summary/hermes_report/tail200/双eval/md5/status);md5=0e93233455d16ddaeda339d5e8c9051a 与已知一致;**微信回执 'Sent to weixin home channel (chat_id: o9cq80yuwgyETvXng8g1Tq9i5iRk@im.wechat)'**。
  - **B3 凭证 ✅**: nbaws-readonly 写入 Hermes ~/.aws/(600,region us-east-1);list_objects_v2 验证 OK;**写探针实测可写(ParticipantRole 全权非严格只读,探针对象已清理),安全边界=1h 过期**——已在 REPORT_BOARD 诚实标注。
  - **B4 ✅**: tools/AWS_PUSH_HERMES_README.md(组件/用法/安全边界/接入方式/坑)。
- 小修: aws_push_hermes.py docstring raw 化(\N 转义)+ls 解包错一行+env 覆盖真实生效。

### 04:27-04:50 第二轮:队列器两修 + seg0 质检
- **修1(撞配额)**: 首发 lane 检测只看本前缀(NameContains=nbaws-g1v2),看不见 courtv3 占的 g6 → seg1 发 g6 撞 ResourceLimitExceeded×5 退出;改=lane_occupancy() 全账号视角,配额类错误 retry() 内直接上抛不空转,发车失败标 lane 忙等待。seg0 全程无损。
- **修2(API 坑)**: ListTrainingJobs 的 StatusEquals 枚举**无 'Starting'**(ValidationException,实测枚举=[Deleting,Completed,Stopped,InProgress,Stopping,Failed])→ 改不过滤拉最近 20 个,终态跳过,其余 describe 按 TrainingJobStatus∈{InProgress,Starting} 判占用。
- **seg0 质检**(已下载 artifacts/aws_track_v2/nbaws-g1v2-seg0-042217/): 12,244 帧=v1 逐数一致,trk/f=2.16=v1 同值(球员通道稳);**球通道 1,457 帧命中(11.9%)/1,612 dets/mean conf 0.49**;双 pass 555s(2.65×实时)。seg0 含开场仪式段球可见率低于 smoke 实战段(35%)属预期。tar 根无 data/ 前缀 → download/merge 路径兼容两位置已修。
- 队列态: seg0✅/seg1@g5 InProgress(04:41 发);g6 仍被 courtv3 占。预计全清 ~06:00。

