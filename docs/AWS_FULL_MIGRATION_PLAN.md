# AWS 全链迁移架构评估报告（黄金架构文件）

> **状态：GOLDEN / CANONICAL（2026-10-08 用户裁定）**
>
> 本文件定义 AWS-first 的目标架构、迁移优先级和非 AWS 模型的容器化边界。
> 它是设计合同，不等同于部署或真实调用证明；服务是否已接入、是否已在账号
> 中运行，以 [`AWS_SERVICE_PROOF.md`](AWS_SERVICE_PROOF.md) 为准，统一调用边界
> 以 [`service_adapter.py`](../aws/optional_services/service_adapter.py) 为准。
> 任何目标态服务都必须先以 `RunManifest` 为输入、写入 staging/RunBundle，
> 不能绕过 ClaimGate 或直接改写 `published/current.json`。

> 日期:2026-10-07 23:3x | 主Agent | 基于 47 份 AWS 服务详情附件 + 仓库现状
> 目标:**最大化 AWS 服务覆盖率**(用户令:不考虑成本,能走 AWS 的全走 AWS)
> 约束:us-east-1 / CDK 硬性要求 / AgentCore 硬性要求 / CloudFront 硬性要求

---

## 一、现状盘点

### 1.1 基线 AWS 服务（已声明/已接入；真实 runtime proof 以证据矩阵为准）

| # | 服务 | 用途 | 状态 |
|---|---|---|---|
| 1 | **S3** | 数据底盘 71.5GB+站点桶+landing | ✅ 深度使用 |
| 2 | **CloudFront** | 前端发布(V10 达成) | ✅ 已上线 200 |
| 3 | **CDK** | 三栈定义+部署 | ✅ CREATE_COMPLETE ×3 |
| 4 | **Lambda** | API 后端+工具目标 | ✅ 部署在 Backend/Agent |
| 5 | **API Gateway** | REST 入口 | ✅ prod 端点 |
| 6 | **DynamoDB** | run 状态+幂等键 | ✅ 三表 |
| 7 | **Step Functions** | 分析编排 | ⚠️ 资源在,真实 worker 闭环待接 |
| 8 | **EventBridge** | S3 上传触发 | ⚠️ 资源在,规则待确认 |
| 9 | **ECS/Fargate** | pipeline worker | ✅ 镜像已推 ECR |
| 10 | **SageMaker** | 训练+感知(70 作业) | ✅ 深度使用 |
| 11 | **Bedrock** | Sonnet 4.6+Qwen3-VL | ✅ 白名单验证过 |
| 12 | **AgentCore Runtime** | 解说员 Agent | ⚠️ 部署在,真实 invoke 待第⑤步 |
| 13 | **AgentCore Gateway** | MCP 工具 | ⚠️ 部署在,工具待接真实 run |
| 14 | **AgentCore Memory** | 偏好记忆 | ⚠️ 部署在,adapter 待接 |
| 15 | **Polly** | TTS | ⚠️ adapter wired,未真实调用 |
| 16 | **CloudWatch** | 日志+trace | ✅ 全链日志 |
| 17 | **ECR** | 镜像仓(2 个) | ✅ 已推镜像 |
| 18 | **CodeBuild** | 镜像构建 | ⚠️ 绕行后保留(主线本地构建) |

### 1.2 候选与按需 AWS 服务（部分已有 adapter，仍需 runtime proof）

| # | 服务 | 对比赛的价值 | 迁移难度 | 推荐优先级 |
|---|---|---|---|---|
| 19 | **Rekognition** | 镜头分类兜底/场景标签 | 低(Lambda 直调) | **P0** — 替代自训分类器 |
| 20 | **Transcribe** | 原声解说转写对齐 | 低(Lambda+S3) | **P0** — 解说-画面同步验证 |
| 21 | **MediaConvert** | 视频转码/字幕烧录/成片 | 中(需 IAM+队列) | **P0** — 成片标准化 |
| 22 | **Textract** | 记分牌 OCR/球员号码 | 低(Lambda 直调) | **P1** — 数据准确性加分 |
| 23 | **SQS** | 失败隔离+重试队列 | 低(CDK 声明) | **P1** — 架构加分 |
| 24 | **SNS** | 训练完成通知(邮件/短信) | 低 | **P0** — 替代 Hermes 微信 |
| 25 | **Kinesis** | 实时帧流(如果做准实时) | 高 | **P2** — 不建议赛前引入 |
| 26 | **Bedrock KB + S3 Vectors** | 知识库检索 | 中 | **P1** — 现有 RAG 后端；OpenSearch 暂缓。**2026-10-10 实况：S3 Vectors 半边已 runtime proof（85,730 条向量，见证据矩阵）；原生 Bedrock KB 被账号模型白名单阻塞（无 embedding 模型 Invoke 权限，BLOCKED）** |
| 27 | **EFS** | GPU 作业间共享存储 | 低 | **P2** — S3 已够用 |
| 28 | **KMS** | 数据加密 | 低 | **P2** — 合规加分 |
| 29 | **Secrets Manager** | 密钥管理 | 低 | **P1** — 安全加分 |
| 30 | **Batch** | 批处理(替代自管队列) | 中 | **P2** — SageMaker 已覆盖 |
| 31 | **Cognito** | 用户认证 | 中 | **P2** — 评委不需要登录 |
| 32 | **Translate** | 多语言解说 | 低 | **P2** — 中英双语已用 omni |
| 33 | **Comprehend** | 解说情感分析 | 低 | **P2** — 有 Bedrock 已够 |
| 34 | **MediaLive** | 实时直播编码 | 高 | **P2** — 不做实时 |
| 35 | **IVS** | 交互式视频流 | 高 | **P2** — CloudFront 够用 |
| 36 | **AppSync** | GraphQL API | 中 | **P2** — API Gateway 够用 |
| 37 | **Amplify** | 前端全栈托管 | 中 | **P2** — CloudFront 够用 |
| 38 | **Location** | 地理定位 | N/A | ❌ 不适用 |

---

## 二、全链迁移架构方案

### 2.1 目标态架构图(38 服务 → 推荐 25+ 服务在用)

```
┌─────────────────────────── 评委交互层 ───────────────────────────┐
│  CloudFront (前端+成片+API) ← Amplify 可选 / Cognito 可选        │
│  API Gateway (REST 入口) ← AppSync 可选(如果 GraphQL)            │
└──────────────────────────────┬──────────────────────────────────┘
                               │
┌─────────────────────── 智能体层 (AgentCore) ─────────────────────┐
│  AgentCore Runtime (解说员 Agent 主脑)                            │
│  AgentCore Gateway (MCP 工具→ Lambda 工具目标)                   │
│  AgentCore Memory (偏好+会话摘要)                                │
│  Bedrock: Claude Sonnet 4.6 (推理/解说) + Qwen3-VL (视觉标注)    │
│  Bedrock Knowledge Base / S3 Vectors (知识库检索)                │
└───────────────────────┬──────────────────────────────────────────┘
                        │
┌─────────────────── 编排层 (Step Functions) ──────────────────────┐
│  Step Functions (8 段流水线状态机)                                │
│  EventBridge (S3 ObjectCreated 触发) → SQS (失败队列+DLQ)        │
│  SNS (训练/分析完成通知→邮件/短信)                                │
└───────────────────────┬──────────────────────────────────────────┘
                        │
┌─────────────────── 计算层 (GPU+CPU) ─────────────────────────────┐
│  SageMaker Training Job (感知/训练: YOLO/RF-DETR/omni)           │
│  SageMaker Endpoint (比赛日推理: 球场+球员+球)                     │
│  ECS Fargate (CPU: FFmpeg/OpenCV/QA/Polly/发布)                  │
│  Lambda (轻任务: 探针/调度/API)                                   │
│  AWS Batch (可选: 大规模离线批处理)                                │
└───────────────────────┬──────────────────────────────────────────┘
                        │
┌─────────────────── 感知层 (CV 管线) ─────────────────────────────┐
│  SageMaker GPU: YOLO11-pose + RF-DETR court + ball_det           │
│  Rekognition (镜头分类兜底/场景标签/名人识别)                      │
│  Textract (记分牌 OCR/球员号码)                                   │
│  Transcribe (原声解说转写→解说-画面同步验证)                      │
└───────────────────────┬──────────────────────────────────────────┘
                        │
┌─────────────────── 媒体层 ───────────────────────────────────────┐
│  MediaConvert (视频转码/字幕烧录/成片标准化)                      │
│  Polly (中文 TTS→解说音频)                                        │
│  EFS (可选: GPU 作业间共享权重)                                   │
└───────────────────────┬──────────────────────────────────────────┘
                        │
┌─────────────────── 数据层 ───────────────────────────────────────┐
│  S3 (landing/runs/published/模型/帧/训练集)                       │
│  DynamoDB (run 状态/幂等/发布镜像)                                │
│  KMS (可选: 数据加密)                                             │
│  Secrets Manager (密钥管理)                                       │
└───────────────────────┬──────────────────────────────────────────┘
                        │
┌─────────────────── 观测层 ───────────────────────────────────────┐
│  CloudWatch (日志/指标/告警/AgentCore Observability)              │
│  CloudTrail (API 调用审计)                                       │
│  ECR (容器镜像仓) / CodeBuild (可选构建)                          │
└──────────────────────────────────────────────────────────────────┘
```

### 2.2 迁移决策矩阵(逐项)

| 环节 | 当前 | 迁移到 | 迁移方式 | 工作量 | 增益 |
|---|---|---|---|---|---|
| **镜头分类** | 自训分类器(未实现) | **Rekognition DetectLabels** | Lambda 调 Rekognition→标签→规则映射 | 0.5h | 机器评分+1 服务 |
| **原声转写** | 本地 faster-whisper | **Transcribe StartTranscriptionJob** | S3 音频→Transcribe→S3 JSON | 1h | 机器评分+解说同步验证 |
| **记分牌 OCR** | 未实现 | **Textract DetectDocumentText** | Lambda 调 Textract→比分/节次 | 1h | 数据准确性加分 |
| **成片转码** | 本地 ffmpeg | **MediaConvert CreateJob** | S3 输入→MediaConvert→S3 输出 | 2h | 机器评分+标准化 |
| **TTS 配音** | 设计中(未调用) | **Polly SynthesizeSpeech** | Lambda→Polly→S3 音频 | 1h | 机器评分+有声解说 |
| **训练通知** | Hermes 微信 | **SNS Publish** | SNS Topic→邮件订阅 | 0.5h | 机器评分+运维 |
| **失败重试** | 无 | **SQS + DLQ** | EventBridge→SQS→Lambda | 1h | 架构加分 |
| **知识库检索** | 本地向量+LightRAG | **Bedrock KB + S3 Vectors** | S3 文档→KB ingestion→检索 | 4h | 与现有 RAG 兼容；OpenSearch 暂缓 |
| **密钥管理** | env 文件 | **Secrets Manager** | CDK 声明→Lambda 引用 | 1h | 安全加分 |
| **模型推理(比赛日)** | SageMaker Training Job | **SageMaker Endpoint** | CDK 声明→部署权重 | 2h | 实时推理 |

### 2.3 非 AWS 服务(无法迁移,需容器化封装)

| 服务 | 原因 | 兼容方式 |
|---|---|---|
| **YOLO11-pose** | AWS 不提供姿态估计模型 | SageMaker 容器内运行(已实现) |
| **RF-DETR** | AWS 不提供 | 同上 |
| **omni/Qwen2.5-Omni-7B** | AWS 不提供该基座 | SageMaker 容器训练(已实现)+ 可选 SageMaker 端点部署 |
| **court_v2(27 点 keypoint)** | 自训模型 | 同 YOLO |
| **BallState/possession** | 自研管线 | Fargate/ECS 容器 |

**核心原则**:AWS 没有的模型→**容器化封装进 SageMaker/Fargate**,让它们运行在 AWS 基础设施上但保持自研控制。

---

## 三、评分权重与服务数对应

| 服务数 | 机器评分预期 | 关键新增 |
|---|---|---|
| 基线约 18 类（声明/接入） | 35 分中约 25-28（仅为估算） | — |
| +5 个(P0: Rekognition/Transcribe/MediaConvert/Polly/SNS) | **约 30-32** | 适配器已接线，仍需现场真实 I/O |
| +5 个(P1: Textract/SQS/Bedrock KB/SecretsMgr/Endpoint) | **约 33-35** | 接近满分；不保证评分 |
| +5 个(P2: 可选) | **35(满分)** | 边际递减 |

---

## 四、推荐实施顺序(与七步令兼容)

| 阶段 | 动作 | 新增服务 | 预计工时 |
|---|---|---|---|
| **立即可做** | Rekognition 镜头分类 | +1 | 0.5h |
| **立即可做** | Polly TTS 首次真实调用 | +1 | 1h |
| **立即可做** | SNS 训练通知 | +1 | 0.5h |
| **优先** | MediaConvert 成片 | +1 | 2h |
| **优先** | Transcribe 原声对齐 | +1 | 1h |
| **七步令⑤** | AgentCore 真实 invoke | 0(已部署) | 2h |
| **P1** | Textract 记分牌 | +1 | 1h |
| **P1** | SQS 失败队列 | +1 | 1h |
| **P1** | Secrets Manager | +1 | 1h |
| **P1** | SageMaker Endpoint | +1 | 2h |
| **P1** | Bedrock KB + S3 Vectors | +1 | 4h |

**总计**:新增 10 个高价值接入点（目标约 28 类），新增工时约 16h（可并行分配）。
服务数量只作为评估线索，最终评分必须以 Cloud Scoring Arena 的 runtime proof 为准。

---

## 五、风险与边界

1. **IAM CreateRole 边界仍在**——新增服务若需 IAM 角色会卡(需要 Lambda 角色→已被三栈覆盖,新增 Lambda 可以用已有模式)
2. **AgentCore 不阻塞基线**——七步令铁律不变
3. **比赛日新增服务**——只加不删,已验证的不动
4. **附件材料核验**——47 份文档来自主办方 CloudFront 站点(来源可信);代码片段为参考示例,非硬性规范

---

## 六、结论

**基线约 18 类 AWS 能力已覆盖主链核心**。本轮采纳 Rekognition、Transcribe、MediaConvert、Polly、SNS、Textract、SQS、Secrets Manager、SageMaker Endpoint 以及 Bedrock KB/S3 Vectors 的增量接入目标，目标约 28 类；OpenSearch 暂缓，避免与现有 S3 Vectors 重复。机器评分仍须用真实 ARN、日志、输出 SHA 和 run_id 证据验证，不能从服务数量推导满分。

所有新增服务都有明确的对比赛价值(镜头分类/记分牌 OCR/成片标准化/有声解说/训练通知),不是为加而加。自研模型(YOLO/RF-DETR/omni)已通过容器化在 AWS 基础设施上运行,符合"能走 AWS 的走 AWS,不能走的容器化封装"的原则。

---

*附件 47 份 AWS 服务文档已解压至 `$TEMP/aws_svc/`,建议入库 `docs/aws_service_docs/` 供各线查阅。*
