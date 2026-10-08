# conv-20261007-0146-court-v3-aws-train

## 用户输入(派发令原文摘要)
court_v3(33 点澳门适配版)训练全链: T1 本地转换(NDJSON A 2292+B 717 合并按 file 去重→images.txt/labels/data.yaml→S3) → T2 m5.xlarge 拉图 boto3 直传 S3 images/ → T3 g5.xlarge 训练(热启动 court_best.pt,失败降 yolo11n-pose.pt;40ep@1280;MaxRuntime 7200)→ T4 验收(澳门 16 帧推理+34.5% 基线对比)+REPORT_BOARD。预算 ≤$4,失败重试≤2,不删文件,澳门帧只读。C ndjson(seg)本期只登记。

## 助手动作日志
- [01:46] 资产核验: A/B/C ndjson 在 D:/下载(2293/718/481 行);A=B=33kpt 同 flip_idx;A split train2052/val124/test116,pose 全 104 值,3 张多实例;B 717 张 base 名全与 A 重叠(首样本 URL+标注逐值一致)→B 零增量;S3 awsbatch/datasets 无 court_v3;awsbatch/model 有 court_best.pt(经 meta 证实为 yolo11n-seg 底座 seg 模型,不可热启动 pose→按预案降 yolo11n-pose.pt,S3 已有);澳门 16 金标帧 to_annotate/frames 在位;基线=court_v2.pt 1005 帧 det 27.16%/ge8 26.97%/solvable 26.27%,P(det|court)34.5%(118 tile);AWS 凭证 OK(ParticipantRole);AWS 指南 §5.2 模板+code channel 模式(g1-seg 系列已实证)。
- [02:34] T2 完成(images 2292/2292 零失败)+T3 发车 g6.xlarge(g5 被 omni-v7 占 4h,按队列令避让;偏差已披露)|作业 courtv3-train-1007-023257
