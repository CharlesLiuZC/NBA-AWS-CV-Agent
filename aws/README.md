# aws/ · Broadcast Code 12 AWS 交付工程（35 分机器评分主战场）

> 目标：**一个 CDK app 一键部署全栈**，严格对齐培训三个硬性要求 + 托管服务多样性。
> 本地已验证：`cdk synth` 三栈全绿（无需 AWS 凭证/Docker）。

## 一、三个硬性要求 ↔ 本工程对应物

| 硬性要求（培训原话） | 本工程 | 位置 |
|---|---|---|
| ① 最终发布为 **CloudFront URL** | S3 站点 + CloudFront(OAC)，`NbawsFrontend` 栈输出 `CloudFrontUrl`；/api/* 反代 API GW 同源免 CORS | `nbaws/frontend_stack.py` |
| ② 使用 **AWS CDK** 发布应用 | 单 app 三栈一次 `cdk deploy`；容器构建也在云上（CodeBuild），比赛机零 Docker 依赖 | `aws/cdk/` |
| ③ AI Agent 部署到 **AWS 的 Agent 服务** | Amazon Bedrock **AgentCore Runtime**（bedrock-agentcore SDK :8080 契约，agent/ 平移）+ **Gateway**（托管 MCP 端点）+ **Memory** | `nbaws/agent_stack.py` + `agent-runtime/` |

## 二、托管服务清单（机器评分"多样性"）

AgentCore Runtime / AgentCore Gateway / AgentCore Memory / Amazon Bedrock（LLM）/ CloudFront / S3 / API Gateway / Lambda×6+4 / DynamoDB / Step Functions / ECS Fargate / EventBridge / CodeBuild / ECR / Secrets Manager / SSM / Cognito（Gateway 默认鉴权自动建）/ CloudWatch+X-Ray（角色内置）—— **17 类**。

## 三、架构（数据流）

```
页面(CloudFront/S3)
  ├─ 上传 POST /api/upload → 预签名直传 S3 /raw/
  ├─ 分析 POST /api/jobs → DynamoDB + StepFunctions
  │     SFN: EcsRunTask(Fargate worker, WAIT_FOR_TASK_TOKEN) → finalize Lambda
  │            worker: 下载→渲染(cloud-demo=ffmpeg/full=FTv4链)→/staging→send_task_success
  │     finalize: /staging→/media 转正 + DDB DONE
  ├─ 查询 GET /api/jobs/{id} → 状态+成片URL(/media/xxx.mp4 经 CloudFront)
  └─ 解说 POST /api/chat → bedrock-agentcore invoke_agent_runtime(解说员 Agent)
       Agent 四工具 ↔ AgentCore Gateway(MCP) → 4 Lambda ← S3 bus/default/*.json
  S3 /raw/* ObjectCreated → EventBridge → SFN（放视频即开跑）
```

## 四、部署步骤（账号到手日 / 全真模拟日）

```powershell
# 0) 前置：Node 18+、Python 3.10+、AWS CLI v2；Portal 给的账号配好凭证
aws configure   # 或 setx AWS_PROFILE nbaws；区域务必 us-east-1（培训口径）

# 1) 同步最新 agent 代码进容器构建目录
powershell -File aws/sync-code.ps1

# 2) CDK 环境（一次性）
cd aws/cdk
python -m venv .venv ; .venv\Scripts\pip install -r requirements.txt

# 3) bootstrap（一次性；agentcore deploy 也认这个）
npx aws-cdk@2 bootstrap aws://<ACCOUNT_ID>/us-east-1

# 4) 部署（三栈一次成型，~10-15 分钟，含两次云端容器构建）
npx aws-cdk@2 deploy --all --concurrency 3

# 5) 记录输出
#    NbawsFrontend.CloudFrontUrl ← 提交到 Portal 的作品 URL
#    NbawsAgent.AgentRuntimeArn / GatewayEndpoint / MemoryId
#    NbawsBackend.ApiBaseUrl / StateMachineArn

# 6) 注入 GLM 兜底密钥（可选；Bedrock 为主通道时不必）
aws secretsmanager put-secret-value --secret-id nbaws/glm \
  --secret-string '{"ZHIPU_API_KEY":"<真实key>"}'   # 严禁写进仓库

# 7) 冒烟（见 §五 验收清单）
```

## 五、验收清单（比赛日前必须全绿）

- [ ] `cdk deploy --all` 成功，三栈 CREATE_COMPLETE
- [ ] CloudFrontUrl 打开 = 作品页正常渲染（上传/分析/刷新/聊天四按钮可点）
- [ ] 上传 48s mp4 → Step Functions 执行成功 → /media/{job}.mp4 可播放
- [ ] `agentcore invoke '{"prompt":"解说测试"}'` 或 POST /api/chat 返回真实解说
- [ ] Runtime 日志（CloudWatch `/aws/bedrock-agentcore/runtimes/*`）见 HealthyBusy + 快照
- [ ] Gateway MCP 端点可 list tools（4 个工具）
- [ ] 密钥零入库：`check_secrets.py` + 无任何明文 key
- [ ] 全流程区域 = us-east-1
- [ ] （提交前）CloudFrontUrl 已填入 Portal；GitHub repo 私有 + 绑定

## 六、比赛日 18:00–20:00 时刻表（建议）

| 时刻 | 动作 |
|---|---|
| 18:00 | 拿到考试视频（抽签段）→ 本地 4070 全链跑 FTv4+overlay+narrate（质量优先） |
| 18:20 | 成片+events.json 上传站点桶 /staging/{job}/ 与 bus/default/ |
| 18:30 | 云端管线重跑一遍（worker 搬运+回调）验证"换视频即可跑"叙事 |
| 18:45 | 页面成片替换 + 聊天冒烟；DDB 任务状态 DONE |
| 19:00 | commit+push（保持高频）；CloudFront 复查（缓存失效已自动） |
| 19:30 | 全验收清单过一遍；录一段备用演示视频（防现场断网） |
| 19:50 | 最后 push + Portal URL 最终确认（20:00 后系统不再读） |

## 七、P2 集成清单（把"云渲染=演示"升级为"云渲染=全链"）

1. `sync-code.ps1` ②段放开：`cv/render` + `tools/make_demo.py` + FTv4 权重（放 ECR/S3）进 worker 镜像；`requirements-full.txt` 启用；`PIPELINE_MODE=full`
2. worker 里调用本地同一入口（`make_demo --video s3://... --narrate`），产物直接 /staging
3. bus/default/*.json 由本地产线自动上传（events/moments/official/similar 四件）
4. AgentCore `agentcore configure memory`（如需 CLI 管理 Memory 策略）
5. Gateway Cognito 默认鉴权如需评委免登，评估 API-key/IAM 模式

## 八、风险与注意

- **区域**：只 us-east-1（培训明确；其他区域红叉）
- **CloudFront URL**：只认 `<hash>.cloudfront.net` 域名（不接受裸 IP/ALB）
- **CodeBuild 冷构建**：agent 镜像 ~3min、worker 镜像 ~2min（cloud-demo 轻依赖）；full 模式首次 ~15min（torch）——**赛前全真模拟时预烘焙**
- **费用**：Fargate 按任务秒计费（4vCPU/16G ≈ $0.0065/min）；AgentCore 按消耗 vCPU·s/GB·s；无常驻服务（SFN/EventBridge 触发式）——比赛预算内无压力
- **API 鉴权**：当前公开（比赛演示态）；生产化加 Cognito/IAM authorizer（P3）
- **官方 sample 对齐**：Portal 下发的 sample 代码到手后，核对 Bedrock 模型 ID 写法（千问 235B 等）并回填 `commentator/models.py` 的 bedrock adapter 模型名
