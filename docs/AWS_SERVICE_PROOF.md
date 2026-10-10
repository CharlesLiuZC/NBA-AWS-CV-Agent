# AWS 服务迁移与评分证据矩阵（黄金证据文件）

> **状态：GOLDEN / CANONICAL（2026-10-08 用户裁定）**
>
> 本矩阵是 AWS 服务“声明、接入、真实运行证据”的唯一对照表。`core wired`、
> `adapter wired`、`现场启动 adapter` 和 `runtime proof` 不可互相冒充；本地
> synth、静态代码或文档存在只能证明设计/接线，不能证明账号内真实调用。每次
> 现场运行都必须回写 `run_id`、资源/job ARN、输出 SHA 和日志链接，并遵守
> `RunManifest → staging → ClaimGate → immutable RunBundle → S3 current pointer`
> 的发布顺序。统一入口见 [`service_adapter.py`](../aws/optional_services/service_adapter.py)，
> 目标和优先级见 [`AWS_FULL_MIGRATION_PLAN.md`](AWS_FULL_MIGRATION_PLAN.md)。

本文把“代码声明了资源”“业务链路会调用资源”和“账号里已经跑过”分开记录。只有最后一项才是 Cloud Scoring Arena 的 runtime proof；本地 `cdk synth` 不能替代云端调用证据。

## 当前主链

```text
CloudFront/S3
  -> API Gateway -> Lambda(submit)
  -> DynamoDB(job mirror) + Step Functions(Standard)
  -> ECS Fargate(cpu render) -> Lambda(finalize)
  -> S3 immutable RunBundle/media -> CloudFront
S3 ObjectCreated -> EventBridge -> Lambda(raw_event)
CloudFront/API -> Lambda(chat) -> Bedrock AgentCore Runtime/Gateway/Memory -> Bedrock
RunManifest sidecars -> Transcribe/Polly/Rekognition/Textract/MediaConvert/SNS
Competition-day workers -> SageMaker Endpoint/EC2/EKS/Aurora/MediaLive (on demand)
```

每次运行都携带 `run_id`、`config_sha256`、`code_sha`、`input_sha256` 和 `expires_at`。S3 的 `published/current.json` 是发布权威指针；DynamoDB 只镜像任务状态、TTL 和查询索引。YOLO、RF-DETR、OpenCV、FFmpeg 等模型或程序保留在容器中，由 ECR/S3 运输并由 Step Functions 编排。

## 服务矩阵

| AWS 服务 | 当前接入位置 | 状态 | 现场调用方式 | 评分证据 | 成本/生命周期 |
|---|---|---|---|---|---|
| S3 | raw、staging、media、RunBundle、published pointer、模型资产 | **core wired** | 上传视频或发布 RunBundle | CloudFront 页面、对象 SHA、current pointer | 版本化；非当前版本可按生命周期过期 |
| CloudFront | S3 origin + `/api/*` API Gateway | **core wired** | 提交唯一 CloudFront URL | URL 200、页面/媒体可访问 | 缓存和定向 invalidation |
| API Gateway + Lambda | submit/status/chat/upload | **core wired** | 页面 API | API 日志与 run_id | 按请求计费 |
| DynamoDB | Jobs 表、幂等条件写、TTL | **core wired** | 查询任务状态 | ConditionalCheck、TTL 字段 | PAY_PER_REQUEST；只存镜像 |
| Step Functions | ECS task token + finalize | **core wired** | 每个 run 启动 execution | execution ARN、CloudWatch Logs/X-Ray | Standard，失败可重试 |
| ECS Fargate | CPU 编译/FFmpeg/QA worker | **core wired** | 现场运行渲染任务 | task log、RunBundle | 不承担 CV；任务结束即停 |
| EventBridge | S3 raw ObjectCreated 路由 | **core wired** | 上传后自动触发 | event、run_id、execution ARN | 无常驻进程 |
| SQS | raw upload retry + DLQ（`NBAWS_ENABLE_SQS_BUFFER=true`） | **adapter wired** | 现场打开缓冲边界 | Lambda partial batch/DLQ | 可切换；不改变 SFN 主编排 |
| ECR + CodeBuild | agent/worker 镜像 | **core/adapter wired** | 本地 push 或显式 CodeBuild 构建 | image digest、build log | 镜像 tag 应固定到 code_sha |
| AgentCore Runtime/Gateway/Memory | 解说 Agent 与 MCP 工具 | **core wired** | `/api/chat` 或 AgentCore invoke | runtime log、tool trace、output | AgentCore 不阻塞基线 |
| Bedrock | AgentCore 模型调用 | **core wired** | 解说与结构化计划 | model invocation log | 模型以账号实际开通为准 |
| Bedrock Knowledge Bases（原生托管 KB） | — | **BLOCKED（IAM，非 FAIL）** | 不可用：托管 ingestion/查询 embedding 必须调用 Titan/Cohere embedding 模型，而账号 Participant/Workload 两角色的 `BedrockModelAllowlist` inline Deny 只放行 `claude-sonnet-4-6` 与 `qwen.qwen3-vl-235b-a22b`（2026-10-10 实测 `InvokeModel amazon.titan-embed-text-v2:0` 被 explicit deny）；解绑需主办方扩白名单 embedding 模型 | BLOCKED: deny 实测记录 | 知识库检索改由 S3 Vectors 行承载（同迁移方案目标架构"Bedrock Knowledge Base / S3 Vectors"的 S3 Vectors 半边） |
| S3 Vectors（知识库/向量库） | `service_adapter.query_kb_vectors`/`put_kb_vectors` + `knowledge_base/scripts/s3vectors_kb.py` | **runtime proof ✅ 2026-10-10** | 本地 bge-m3 预计算向量直推 + 查询向量本地计算后调用 `query_vectors`（全程零 Bedrock 模型调用） | ✅ runtime proof: `arn:aws:s3vectors:us-east-1:489230204058:bucket/nba-basketball-kb-489230204058/index/basketball-corpus-v1`（2026-10-10T18:01Z 建，1024d cosine）承载篮球知识库全量 **85,730/85,730** 条 bge-m3 向量（92 源 6,837 篇中文/英文语料，元数据 doc/title/line/text，全文本底座 `s3://nba-hackathon-489230204058-team41/kb/chunks.jsonl` 82.6MB）；实测检索：中文「火箭队对阵独行侠的比赛中防守策略」命中虎扑战术「30天30队·火箭：乌度卡的控制欲」#1，「申京 策应 传球」命中申京 wiki #1，英文 "pick and roll defense coverage" 命中 Pick and roll 词条 #1；热延迟 ~450-750ms | 元数据 filterable ≤2048B 约束→text 截断（首轮 79k 条带原截断文本、补传 6,730 条 400 字符截断），全文按 `line` 指针从 S3 取；上传工具 `s3vectors_kb.py upload/repair/query` |
| Bedrock Guardrails | `NBAWS_BEDROCK_GUARDRAIL_ID/VERSION` 运行时配置钩子 | **adapter wired** | 现场注入已审核 Guardrail | guardrail id/version + response log | 未配置时不伪称启用 |
| CloudWatch + X-Ray | Lambda、SFN、Agent 工具 tracing；结构化 `nbaws.v1` 日志 | **core wired** | 按 run_id 查询全链路 | log group、trace id、metrics | 保留期一周（可调） |
| Secrets Manager + SSM | GLM 兜底密钥、bucket/runtime ARN、配置 | **core wired** | 运行时读取 | IAM policy、无明文 key | 密钥不入库 |
| Cognito | API/Agent 认证边界 | **optional adapter** | 现场开启 authorizer | JWT 及 authorizer log | 比赛免登模式可关闭 |
| SageMaker Training/Batch | YOLO/RF-DETR 训练或批推理 | **external model adapter** | 将训练/推理 job 的 S3 输入输出回写 RunBundle | job ARN、model artifact SHA | 不假设 AWS 提供 YOLO/RF-DETR 模型 |
| SageMaker Training Job (BasketJEV eval) | 自研 BasketJEV 模型 AWS 侧评测复现（新账号 489230204058） | **runtime proof ✅ 2026-10-10** | H800→S3 权重/数据→DLC PyTorch 容器评测 | ✅ runtime proof: `arn:aws:sagemaker:us-east-1:489230204058:training-job/basketjev-eval-20261010-125124` Completed；输入 `s3://nba-hackathon-489230204058-team41/basketjev/bj_aws_migrate.tgz`(1,691,191,791B, SHA256 `bdfaf383…e919`) + `ckpt_best/best.pt`(196,267,775B)；输出 `basketjev/runs/basketjev-eval-20261010-125124/output/output.tar.gz`（bj_test_report.json+SUCCESS+eval_sm.log）；指标 n=72693 **acc 0.9150 / macro_f1 0.8853 / ece 0.0071** ↔ H800 基准 evaln_v3b_s51 0.9151/0.8854（差 0.0001，数值对齐 PASS）；镜像 DLC `pytorch-training:2.6.0-gpu-py312-cu126-ubuntu22.04-sagemaker`，ml.g5.xlarge；entry=shell 入口（sagemaker_program=train.sh，绕 toolkit cwd 魔法） | 首个新账号 BasketJEV runtime proof；同日 job1-6 失败链（mmap 目录/DLC 2.5.1 下架/S3 截断 tarball）全部定位修复，教训入库 |
| EC2/Spot | GPU 或特殊依赖的按需 worker | **现场启动 adapter** | EventBridge/SFN/SSM 启动实例，完成后停止 | instance id、AMI、RunManifest | 不替代 Fargate CPU worker |
| EKS | 多模型/长期服务编排 | **现场启动 adapter** | 现场启动 node group，Job 完成后缩容 | cluster/job/pod logs | 控制面是独立入口，不阻塞主链 |
| Aurora Serverless v2 | 关系型赛后报表/复杂 join | **现场启动 adapter** | 从 S3/Glue 导入报表；主链仍读 DDB | cluster ARN、query id | 不承载热路径状态 |
| Glue + Athena | S3 RunBundle/事件的目录化 SQL 报表 | **现场启动 adapter** | `run_id` 分区后按需 crawler/query | query execution id、结果 SHA | 查询完成后保留结果 |
| Transcribe | 现场视频/解说 ASR | **runtime proof ✅ 2026-10-07** | S3 输入 -> transcript JSON -> RunBundle | ✅ runtime proof: `nbaws-proof-transcribe-001`（zh-CN，10s 中文解说实测转写成功，输出 `s3://nba-hackathon-766815611718-team41/awsbatch/proof/transcribe/transcribe.json` SHA256 `d012e1b7…3eea`） | 缺字幕时启用 |
| Polly | CommentaryPlan -> 中文音频 | **runtime proof ✅ 2026-10-07** | S3 输出 -> media/voice | ✅ runtime proof: task `ba53f244-a396-4fc7-ba4e-36d8a64ae092`（Zhiyu/cmn-CN，输出 `s3://…/awsbatch/proof/polly/voice.ba53f244….mp3` 63835B SHA256 `9a29d5d3…bae4e`） | 失败回退字幕 |
| Rekognition | 视觉回退/质量抽检 | **runtime proof ✅ 2026-10-07** | 只作为 CV 旁路证据，不覆盖 WorldState | ✅ runtime proof: 帧 `detect_labels`（Basketball 100.0/Person 97.7，labels SHA `770aa125…9b52`）+ adapter `start_label_detection` video job `7fcfef0b692e7b59…47fc53` SUCCEEDED（含 Playing Basketball 67.2） | 无法识别篮球专用标签时保持 unknown |
| Textract | 记分牌/号码 OCR 旁路 | **adapter wired** | S3 帧 -> `detect_textract_text` -> staging evidence | block 摘要、结果 SHA、run_id | ClaimGate 决定是否显示 |
| SNS | 训练/分析完成通知 | **runtime proof ✅ 2026-10-07** | `publish_sns_notification` 发送 run-scoped 消息 | ✅ runtime proof: topic `arn:aws:sns:us-east-1:766815611718:nbaws-training-notify`，MessageId `5a710f68-2779-5c11-9332-6c280095a7f4` | 通知失败不阻塞主链 |
| MediaConvert | S3 视频转码 | **BLOCKED（IAM，非 FAIL）** | 现场提交 job，输出回 staging | BLOCKED: 全账号无 mediaconvert 可_ASSUME 角色——WorkloadRole 信任策略不含 mediaconvert（`create_job` 实测 ForbiddenException）；PassRole 仅允许 WorkloadRole；MediaConvert 无 SLR 模板；iam:CreateRole 被拒。解锁=主办方在 WorkloadRole 信任加 mediaconvert.amazonaws.com 或配专用角色。输入 clip 已 staged（`s3://…/awsbatch/proof/inputs/proof_clip_5s.mp4`），解锁后 `submit_mediaconvert` 可直接重跑 | 不需要常驻频道 |
| SageMaker Runtime Endpoint | 比赛日自研模型实时推理 | **adapter wired** | ECR 模型端点 + `invoke_sagemaker_endpoint` | endpoint name、Invocation response SHA | 端点只承载自研模型 |
| EKS | 多模型/长期服务编排 | **现场启动 adapter** | 现场扩缩 node group 后运行 Job | update id、pod/job logs | 完成后缩容；不承载主链状态 |
| MediaLive + MediaPackage | 直播输入/实时打包 | **现场启动 adapter** | EventBridge/SFN start/stop channel | channel/input/endpoint | 只有直播赛场启用 |

## GLM 建议的采纳裁定

- **采纳并已进入适配边界：** Rekognition、Polly、MediaConvert、Transcribe；本轮
  追加 Textract、SNS、SageMaker Runtime Endpoint 和 EKS node group 的统一入口。
- **已有主链能力：** SQS/DLQ、Secrets Manager、CloudWatch/X-Ray、SageMaker
  Training/Batch，继续按当前 RunManifest 和七步顺序使用。
- **暂不新增 OpenSearch Serverless：** 知识检索路线是 S3 Vectors（85,730 条
  向量已 runtime proof，见矩阵），避免重复索引和常驻控制面；原生 Bedrock
  Knowledge Bases 因账号模型白名单无 embedding 模型被 IAM 阻塞（BLOCKED 行），
  只有主办方扩白名单后才重新评估。
- **不把服务数量当作完成度：** 只有现场拿到 ARN/MessageId/JobId、CloudWatch
  日志、输出 SHA 和同一 `run_id` 的 RunBundle，才把矩阵状态推进到 runtime proof。

## 现场迁移顺序

1. 由 S3 上传视频、packet、模型配置和 `RunManifest`，计算输入 SHA；不再让本地路径成为事实源。
2. 选择运行后端：Fargate CPU（默认）、SageMaker Batch、EKS Job 或 EC2 GPU。YOLO/RF-DETR 容器从 ECR 拉取，模型权重从 S3 读取。
3. Step Functions 以相同的 `run_id` 调用后端；后端只写 `staging/{run_id}` 和日志，不能直接改 `published/current.json`。
4. finalize Lambda 生成 immutable RunBundle；`publish/pointer.py` 用 S3 `If-None-Match`/`If-Match` 条件更新唯一 current pointer。
5. AgentCore 读取已过 ClaimGate 的 RunBundle，Bedrock/Guardrail 只生成受证据约束的叙事计划；失败则保留基线画面。
6. 需要统计时报 Glue/Athena；需要中文音频时报 Transcribe/Polly；需要直播时报 MediaLive/MediaPackage；每个服务的 ARN、输入输出 SHA 和 CloudWatch trace 回写 GateReport。

## 尚未声称的事实

当前工作树只做本地合同、CDK 和静态验证，尚未部署或调用比赛账号中的这些现场启动服务。因此 `现场启动 adapter` 和 `adapter wired` 是可执行的架构边界，不是 runtime proof。提交评分前必须补充 CloudFront URL、AgentCore invoke、CloudWatch/X-Ray trace、至少一个媒体/模型/报表 job 的真实 ARN 与输出 SHA。

## 历史五服务记录（不可作为当前 runtime proof）

旧交接材料曾记录 2026-10-07 的 Polly、SNS、Transcribe、Rekognition 调用和
MediaConvert IAM 阻塞，但本 checkout 当前不存在
[`artifacts/awsbatch/runtime_proof_p0.json`](../artifacts/awsbatch/runtime_proof_p0.json)。
因此这些记录只能作为 **historical / unavailable** 背景，不能计入本次同一
`run_id/revision` 的 Cloud Scoring Arena runtime proof，也不能替代当前证据包。

本次复核（2026-10-09）确认：

| 服务 | 当前状态 | 可计分证据 |
|---|---|---|
| Polly / SNS / Transcribe / Rekognition | `HISTORICAL_UNAVAILABLE` | 没有当前 run 的 ARN/job、CloudWatch receipt、输出 SHA 组合 |
| MediaConvert | `BLOCKED_IAM` | 旧记录显示无可被 MediaConvert assume 的角色；需重新现场验证 |
| AgentCore Runtime/Gateway/Memory | `NOT_RUN` | 没有当前 run 的 invoke、`tools/list`/`tools/call`、record/retrieve receipt |

要将任一行提升为 `runtime proof`，必须在同一证据目录写入真实
`run_id/revision/manifest_sha256`、资源 ARN 或 job ID、CloudWatch request/trace、
输出对象 SHA，以及负例结果；本地 synth、历史 URL、静态 adapter 或 fixture 均不够。

适配器实现位于 [`aws/optional_services/service_adapter.py`](../aws/optional_services/service_adapter.py)。
它覆盖 Transcribe、Polly、MediaConvert、Rekognition、Athena、SageMaker Batch、
EC2、Aurora 和 MediaLive 的按 run 调用；导入时不创建资源，只有 Step
Functions/Lambda 明确调用函数时才会向 AWS 发请求。
