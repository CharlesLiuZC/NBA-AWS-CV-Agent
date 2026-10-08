# conv-20261007-0218 aws-omni-v7-train (AWS 自主训练 Agent, 主Agent 派发)

## 任务令原文(派发)
> 你是 NBA×AWS 的 AWS 自主训练 Agent(主Agent 派发,用户令:omni 训练全家桶推 AWS,自主训练出模型)。
> 【目标】SageMaker g5.xlarge 复刻 4090 的 boot7 commentary 训练(v5 热启动→v7, 12,089 条, 1ep 5e-5 cosine)。
> 【任务序】T1 4090 收集训练真相(train_omni_lora.py/数据路径)→T2 数据推 S3→T3 容器入口 aws_train_entry.py→T4 发车(nbaws-omni-v7-<hhmmss>, SUBMIT_DIRECTORY 血律, 发车前 head 抽验 model/)→T5 盯到终态+下载 adapter artifacts/aws_omni_v7/。
> 【纪律】每节点 REPORT_BOARD 一行;失败产物保留;Clash SSL 重试/凭证 1h 链式;完成终报。

## 轮次记录

### [02:18] 开工
- AOCI: aoci_rules OK; aoci_overview 3 次调用全部 30s 超时(check_only 亦超时)=MCP 通道在本环境不可用,按合同失败句处理,不声称完整系统认知,任务全程 source-bound(SSH/S3/API 直证)。
- AWS 凭证验活: sts get-caller-identity → 766815611718 / ParticipantRole (botocore-session) OK。
- 本地 Python(py312 与 anaconda)均含 paramiko 5.0.0 + boto3 1.43.108。
- 已读: docs/AWS_TEAM_RESOURCE_GUIDE.md(发车模板/血律) docs/AWS_GPU_JOBS_REPORT.md(25 作业史) tools/deploy/autodl/boot7_commentary.sh(训练入口=train_omni_lora.py --no-quant --data commentary_v1_train.jsonl --epochs 1 --lr 5e-5 --cosine --init-adapter runs/omni_lora_v5/final --out runs/omni_lora_v7_commentary) requirements-omni.txt(transformers>=4.52,<5 等 12 项) tools/push_omni_to_s3.py(链式凭证注入模式)。
- REPORT_BOARD 开工行已追加。

### [02:2x] T1+T2+T3 完成
- T1 真相: 训练入口 train_omni_lora.py(手写循环全抄); 4090 无卡(No devices); v7 数据段已组装 12,089 行; boot7 训练未跑 → AWS 首发不是复跑。
- T2: 数据 15 对象已推 s3://…/awsbatch/train_omni/data/。
- T3: 4 件容器/发车件写入 tools/aws_train_omni/,核心训练循环 awk 段与原版逐字节一致(仅 ckpt 间隔 50→500 + flush)。
- v5 基线(对照): eval_v3 delta=-44.1 / eval_v2onv1 delta=-40.1; mem 17.1GB; 3045 步(bs2)。

### [02:33] 首发失败 nbaws-omni-v7-022838 (229s)
- 根因: 镜像 torch 2.1.0+cu121 缺 torch.utils._pytree.register_pytree_node 公开名,transformers 4.57.6 导入期即炸(GPU/A10G 与 bf16 本身 OK)。
- 修复: entry 先装 torch==2.3.0+cu121 三件套(4090 venv 同款)再装其余锁版本;两个容器脚本加 pytree 垫片;core loop diff 复验仍逐字节一致。
- [02:40] 重发 nbaws-omni-v7-024028(重发 1/2),监控后台跑。

### [03:45] 终报 nbaws-omni-v7-024028 Completed
- 耗时 3031s(≈$1.2);训练 6045 步全清,mem 17.2GB=4090 同值,热启动 v5 确认。
- eval_v7 -43.5%(v5: -44.1) / eval_v7onv1 -39.4%(v5: -40.1)——守水位+吃进 en8000。
- adapter 40,400,200B md5 0e93233455d16ddaeda339d5e8c9051a;本地 artifacts/aws_omni_v7/…+S3 model/omni_lora_v7_commentary/final/。
- 新坑: torch2.1+transformers4.5x pytree 不兼容;NameContains+MaxResults=1 空;AOCI MCP 超时欠账。
- [03:5x] 收尾: aoci_maintain 亦 30s 超时(AOCI MCP 全程 4 连超时: overview×3+maintain×1),认知欠账登记待下次批次;本任务新增文件均在 tools/aws_train_omni/ 与 artifacts/aws_omni_v7/,REPORT_BOARD 已终报。
