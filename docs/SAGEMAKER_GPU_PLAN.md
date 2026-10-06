# SageMaker 端点评估与 GPU 资源利用方案(2026-10-05 23:1x)

> 用户令:GPU 实例现在就可以调用;评估 CDK 栈是否加 SageMaker 端点;提前用 GPU 推理沉淀大量数据。

## 一、结论:CDK 栈**不推荐加** SageMaker 模块(现阶段)

### 判定逻辑

| 因素 | 分析 |
|---|---|
| 赛题评审核心 | AWS AgentCore(Gateway/Memory/Runtime)——已在 agent_stack.py |
| CV 推理需求 | 离线管线(视频→WorldState)→ **Lambda+容器已够**(8.3fps 不需要 GPU 加速) |
| LLM 服务 | MODEL_PROVIDER=bedrock → AgentCore Runtime 内直接调 Bedrock(**不需要自己管 GPU**) |
| SageMaker 端点 | 竞争优势=**比赛日实时 GPU 推理**——但如果评审 demo 是 3-5 分钟预渲染成片,**离线管线无 GPU 需求** |
| 部署复杂度 | SageMaker 端点=模型上传+端点配置+变体+自动扩缩——增加 CDK 栈复杂度 ~200 行 + 冷启动 5-10 分钟 |
| permissionsBoundary | 主办方边界可能限制 SageMaker CreateEndpoint 权限(未验证) |

### 推荐方案

**不加 CDK 模块,但保留"比赛日手动拉起"路径**(手册 §18 降级模式 MODE A 的一部分):
- 若决赛需要实时推理 → 控制台/SageMaker SDK 10 分钟内拉起一个 `ml.g5.xlarge` 端点
- 沉淀型批量 GPU 任务(下节)→ **SageMaker Processing Job**(一次性,不留常驻端点,零费用闲置)

## 二、GPU 沉淀任务清单(现在到 10/9 每晚跑)

### 立即可做(今晚,等你授权后)

| 任务 | 方法 | 预计产出 |
|---|---|---|
| **A. 全场 WorldState** | SageMaker Processing Job 跑 state_builder+cone+graph+ball(11,750s/8.3Hz ≈ 97,000 帧) | 全场 WorldState JSONL——Teacher 标注+事件检测的金料底座 |
| **B. 全场 GLM 画面标注** | Lambda 批量调 GLM-4.6v(已通) | 全场 391→~1,500 帧(每 8s 一帧) |
| **C. FTv3 推理全量** | SageMaker Processing(GPU) | 15,001 帧骨骼全量——FTv4 域内训练数据 |
| **D. CosyVoice TTS 批量** | SageMaker 端点(CPU 即可) | 解说音频预渲染——决赛演示素材 |

### 优先级:A > C > B > D

A(全场 WorldState)是最高优先——Teacher 标注/事件检测/渲染/Agent 全部消费它。当前只有 150s 窗口,扩展到全场=**97k 帧的 WorldState 流**,一次产出所有下游的金料。

## 三、现有 AWS 资源可用清单(SSO 凭证到手后逐一验证)

| 服务 | 预期可用 | 用途 |
|---|---|---|
| Lambda | ✅(CDK 已编排) | API 层/工具目标 |
| API Gateway | ✅ | 前后端桥 |
| DynamoDB | ✅ | 任务表 |
| S3 | ✅ | 站点桶/原始视频/产物 |
| Step Functions | ✅ | 分析流水线编排 |
| Bedrock AgentCore | ✅ | 解说员 Agent(Gateway+Memory+Runtime) |
| **Bedrock LLM** | 待验(Nova/Claude 可用性) | MODEL_PROVIDER=bedrock 的推理后端 |
| **SageMaker** | ✅(主办方明确 GPU 走此) | 批量 GPU/比赛日实时推理 |
| ECR/CodeBuild | ✅(CDK 已编排) | 容器构建 |
| CloudFront | ✅ | 前端 CDN |

## 四、执行序(你授权后)

```
1. SSO 授权(你点 Allow) → 我创建 OIDC 角色
2. cdk deploy(三栈上线, us-east-1)
3. 验证 Bedrock 模型可用性(InvokeModel 测试)
4. 发起 SageMaker Processing Job: 全场 WorldState(A 任务)
5. 并行: 本地 FTv3 全量推理准备(C 任务数据上传 S3)
6. 明日: Teacher 标注全场扩展(基于 WorldState) + 事件检测全量
```
