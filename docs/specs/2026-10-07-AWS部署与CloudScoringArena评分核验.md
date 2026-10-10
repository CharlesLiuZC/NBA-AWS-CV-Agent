# AWS 部署与 Cloud Scoring Arena 评分核验

> 核验时间：2026-10-07 至 2026-10-08（Asia/Shanghai）  
> 仓库：`CharlesLiuZC/NBA-AWS-CV-Agent`（private）  
> 固定源码：[`1b46901e23e82199006818465867e3bbad2bbb69`](https://github.com/CharlesLiuZC/NBA-AWS-CV-Agent/commit/1b46901e23e82199006818465867e3bbad2bbb69)  
> 云端账号/区域：`766815611718` / `us-east-1`  
> 审计方式：固定提交静态取证 + 两路 DeepSeek V4.1 Flash 批量扫描 + Sol 逐条复核 + AWS 只读探针。未部署、未触发工作流、未调用业务模型、未改生产资源。

最终一次远端检查（2026-10-08 00:11 +08）发现 `main` 已前进 2 个提交至 `deff54e048fbf7e7bd360102c55eb252f3d7671c`。该增量只涉及 `Handoff+对话记录.md` 与 `artifacts/audits/` 下三份审计提案/补丁，没有改动本报告核验的 AWS 源码路径；为避免无限追头，逐行证据仍固定在 `1b46901e…`，不把 `deff54e…` 伪装成已完整审计基线。

## 一、执行结论

**定性判断：源码的 AWS 可识别性强，三套核心栈和一条旧版真实渲染链确实存在；但最新 main 尚未形成可追溯的后端部署，同一 `run_id` 的“输入→分析→ClaimGate→发布→Viewer→AgentCore”证据仍未闭合。官方分数在 Portal 不可见，因此本报告不提供虚构数字估分。**

当前可以确认：

1. Portal 已锁定本仓库；Cloud Scoring Arena 的提示说明会拉取 latest code，因此最新源码中的 CDK、工作流和服务适配器具备静态可识别性。
2. 比赛账号内 `NbawsBackend`、`NbawsFrontend`、`NbawsAgent` 三栈均为 `CREATE_COMPLETE`；CloudFront 页面可访问，AgentCore Runtime 为 `READY`。
3. 本轮查询发现一次 2026-10-06 成功的 `Step Functions → ECS Fargate → Lambda finalize` 执行，并有真实 `raw/`、`media/` 对象。
4. 当前 CloudFront `index.html` 与锁定提交中的 [`aws/web/index.html`](https://github.com/CharlesLiuZC/NBA-AWS-CV-Agent/blob/1b46901e23e82199006818465867e3bbad2bbb69/aws/web/index.html) 字节级 SHA-256 相同；Viewer 的 `published/current.json` 面板已经上线，旧结论“Viewer 完全没有接发布指针”应当关闭。
5. 后端 Lambda、ECR 镜像和 CloudFormation 更新时间均早于锁定提交；部署记录未携带最新源码要求的 `code_sha/config_sha256/run_id/manifest_sha256`，所以不能把“Viewer 是最新”扩展成“latest main 已完整部署”。

### 当前 Top 5 风险

| 优先级 | 风险与可复现触发 | 影响 | 最小修法 | 负责人建议 |
|---|---|---|---|---|
| P0 | 当前 Viewer 在聊天请求中固定发送 8 字符 `web-demo`，Lambda 原样传给 `runtimeSessionId`。[Viewer L272-L286](https://github.com/CharlesLiuZC/NBA-AWS-CV-Agent/blob/1b46901e23e82199006818465867e3bbad2bbb69/aws/web/index.html#L272-L286)、[chat L42-L60](https://github.com/CharlesLiuZC/NBA-AWS-CV-Agent/blob/1b46901e23e82199006818465867e3bbad2bbb69/aws/api-lambdas/chat.py#L42-L60)；AWS 官方约束为 33–256 字符。 | 当前已上线的前端路径不满足 `InvokeAgentRuntime` 参数约束；本轮未调用，故不声称线上错误已复现。 | 前端生成 36 字符 UUID；服务端校验 33–256，缺失时生成；同时把 `run_id/revision` 写入请求、日志和输出证据。[官方 API](https://docs.aws.amazon.com/bedrock-agentcore/latest/APIReference/API_InvokeAgentRuntime.html) | C |
| P0 | latest main 提交时间为 10-07 21:51 +08，但后端 Lambda/ECR/栈均为 10-06 版本；现存 DDB 成功记录只有 `job_id/status`。 | Arena 可拉到新代码，但在线 API、worker 与文档所述合同不一致，无法用线上结果证明 latest main。 | 用锁定 SHA 构建不可变镜像标签，设置 `NBAWS_CODE_SHA` 与配置摘要，部署三栈后运行一个可审计 canary，保存 execution ARN、对象 SHA、日志查询链接。 | A 准备合同/代码；C 执行部署 |
| P0 | 手动部署工作流自述当前 boundary 阻断 CodeBuild，却仍固定 `NBAWS_IMAGE_SOURCE=codebuild` 并要求两次付费构建。[workflow L14-L24](https://github.com/CharlesLiuZC/NBA-AWS-CV-Agent/blob/1b46901e23e82199006818465867e3bbad2bbb69/.github/workflows/aws-deploy.yml#L14-L24)、[deploy L80-L86](https://github.com/CharlesLiuZC/NBA-AWS-CV-Agent/blob/1b46901e23e82199006818465867e3bbad2bbb69/.github/workflows/aws-deploy.yml#L80-L86)、[infra L3-L12](https://github.com/CharlesLiuZC/NBA-AWS-CV-Agent/blob/1b46901e23e82199006818465867e3bbad2bbb69/aws/cdk/nbaws/infra.py#L3-L12) | 当前 GitHub 部署路径与比赛账号已验证的 boundary-safe ECR 路径相冲突；没有本轮成功 workflow 证据。 | 将比赛路径改为预构建并推送锁定 SHA 镜像，再以 `NBAWS_IMAGE_SOURCE=ecr` 静态引用；CodeBuild 路径只在主办方解除限制后启用。 | A 准备工作流；C 执行云操作 |
| P0 | 上传任务进入的 Fargate worker 只读取全局 `bus/default/events.json`、加 banner/timecode 并 ffmpeg 转码。[worker L43-L90](https://github.com/CharlesLiuZC/NBA-AWS-CV-Agent/blob/1b46901e23e82199006818465867e3bbad2bbb69/aws/pipeline-worker/worker.py#L43-L90) | 已跑通的是渲染链，并非赛题要求的关键回合/CV 分析链；全局事件还不能证明属于本次输入。 | 保持 Fargate 只承担 CPU 渲染；在它之前接已验证的分析后端，产出 `runs/{run_id}/{revision}` 下的 WorldState/事件及 SHA，再由 Fargate 消费。 | B |
| P0 | `finalize` 只写 `published/runs/{run_id}/manifest.json` 与 `media/`；`current.json`/release/claims/window_race 由另一套人工发布脚本产生。[finalize L24-L72](https://github.com/CharlesLiuZC/NBA-AWS-CV-Agent/blob/1b46901e23e82199006818465867e3bbad2bbb69/aws/api-lambdas/finalize.py#L24-L72)、[assemble L186-L232](https://github.com/CharlesLiuZC/NBA-AWS-CV-Agent/blob/1b46901e23e82199006818465867e3bbad2bbb69/publish/assemble.py#L186-L232)、[pointer L139-L157](https://github.com/CharlesLiuZC/NBA-AWS-CV-Agent/blob/1b46901e23e82199006818465867e3bbad2bbb69/publish/pointer.py#L139-L157) | 线上渲染成功不能自动成为 Viewer 的当前 RunBundle；Agent、视频任务和当前指针可能来自不同 run。 | 在 Step Functions 中显式接 `assemble → ClaimGate → conditional pointer`，失败不切指针；Viewer 视频/事件/chat 都只使用当前指针的 run/revision。 | A 发布合同；B worker；C 消费者 |

## 二、评分解释：四层证据，不能互相替代

| 层级 | 本轮结论 | 说明 |
|---|---|---|
| 1. 源码可识别 | **强** | 三栈 CDK、CI、部署工作流、AgentCore、核心 worker 和可选服务 adapter 均在锁定提交中；Arena 明示会 pull latest code。 |
| 2. 实际资源部署 | **核心资源已确认，版本落后** | 三栈、CloudFront、API/Lambda/DDB/SFN/ECS、AgentCore Runtime/Gateway/Memory 等存在；栈和后端代码更新时间早于锁定提交。 |
| 3. 同 run 业务调用 | **部分** | 旧版渲染任务成功；AgentCore 有启动日志；RunBundle 指针存在。但三者不是同一 run/revision 的闭环证据，分析环节也未进入该 worker。 |
| 4. 官方得分 | **不可见** | Portal 不展示分数或排行榜；用户确认 AWS 后台自行评分。仓库锁定成功只说明接入，不能推出评分已完成或分数高低。 |

旧培训纪要只给出总桶 `35 机器 / 55 人工 / 4 问答 / 6 投篮`，并提及 CloudFront、CDK、AWS Agent service 与服务多样性；没有每项服务的官方权重。`docs/AWS_FULL_MIGRATION_PLAN.md` 中“25–28/30–32/33–35/35 满分”及其按服务数量推断评分增益的做法属于项目内部估算，[L133-L138](https://github.com/CharlesLiuZC/NBA-AWS-CV-Agent/blob/1b46901e23e82199006818465867e3bbad2bbb69/docs/AWS_FULL_MIGRATION_PLAN.md#L133-L138)、[L158-L186](https://github.com/CharlesLiuZC/NBA-AWS-CV-Agent/blob/1b46901e23e82199006818465867e3bbad2bbb69/docs/AWS_FULL_MIGRATION_PLAN.md#L158-L186) 与同文“不能从服务数量推导满分”自相矛盾。本报告撤销该估分表的可信度，建议用本报告的四层证据账本替代。

## 三、latest main 相比旧审计关闭了什么

锁定提交相对旧基线 `f0e2ae906d1709950b84973f60549b6a43a9c2a3` 前进 16 个提交。本轮重新读取增量后作如下修订：

| 旧结论 | latest main 的变化 | 当前裁定 |
|---|---|---|
| Viewer 完全未接 `current.json` | Viewer 已读取 pointer、release、claims、window_race，并对 manifest hash 字符串作一致性检查。[L159-L216](https://github.com/CharlesLiuZC/NBA-AWS-CV-Agent/blob/1b46901e23e82199006818465867e3bbad2bbb69/aws/web/index.html#L159-L216) | **关闭“完全未接”**；但未对 `ClaimGate != PASS` fail-close，且 job 视频/事件仍走另一条 `/api/jobs/{job_id}` 状态链。 |
| API 无 run/provenance 合同 | `contracts.py` 新增 `run_id/config_sha256/code_sha/input_sha256` 校验，[L80-L127](https://github.com/CharlesLiuZC/NBA-AWS-CV-Agent/blob/1b46901e23e82199006818465867e3bbad2bbb69/aws/api-lambdas/contracts.py#L80-L127)；状态接口也回传这些字段。 | **源码缺口关闭**；实际部署的 Lambda 环境与 DDB 记录尚无这些字段，runtime 缺口未关闭。 |
| 无结构化可关联日志 | `observability.py` 引入 `nbaws.v1` 和 `run_id`，[L1-L28](https://github.com/CharlesLiuZC/NBA-AWS-CV-Agent/blob/1b46901e23e82199006818465867e3bbad2bbb69/aws/api-lambdas/observability.py#L1-L28)。 | **源码缺口部分关闭**；已部署 Lambda 的 `LOG_SCHEMA` 为空，未见 latest 同 run 查询证据。 |
| 没有可选服务统一入口 | `service_adapter.py` 新增 Transcribe、Polly、MediaConvert、Rekognition、Textract、SNS、SageMaker、Athena 等入口。 | **adapter 入口已存在**；没有 caller/poll/result/hash/ClaimGate 的完整闭环，不能升级为 runtime proof。 |
| AgentCore 只是设计 | 账号内 Runtime/Gateway/Memory 已部署，Runtime 为 `READY`。 | **资源存在已确认**；有效前端 invoke、工具 trace 和同 RunBundle 输出仍待证，且 `web-demo` 违反 session 长度约束。 |

## 四、AWS 服务证据矩阵

“部署”仅指在三个比赛栈或只读探针中确认到资源；“同 run”要求调用结果能与同一输入、run/revision、输出 SHA 关联。

| AWS 服务/能力 | 固定提交源码证据 | 实际资源 | 同 run 调用证据 | 裁定 |
|---|---|---|---|---|
| CDK / CloudFormation | 三栈入口与显式 `us-east-1`：[app L18-L35、L54-L99](https://github.com/CharlesLiuZC/NBA-AWS-CV-Agent/blob/1b46901e23e82199006818465867e3bbad2bbb69/aws/cdk/app.py#L18-L35) | 三栈 `CREATE_COMPLETE`；已部署模板中 17/17 IAM Role 均带 `NBAHackathonParticipantBoundary` | 不适用 | 资源可信；latest 部署待证 |
| S3 / CloudFront | 版本化、加密、OAC、`/api/*`：[frontend L39-L102](https://github.com/CharlesLiuZC/NBA-AWS-CV-Agent/blob/1b46901e23e82199006818465867e3bbad2bbb69/aws/cdk/nbaws/frontend_stack.py#L39-L102) | 桶与分发已确认；URL 200 | `current.json` 和 6 件 RunBundle 对象存在；旧渲染媒体来自另一 job | 部署强，闭环部分 |
| API Gateway / Lambda | upload/jobs/status/chat：[backend L315-L410](https://github.com/CharlesLiuZC/NBA-AWS-CV-Agent/blob/1b46901e23e82199006818465867e3bbad2bbb69/aws/cdk/nbaws/backend_stack.py#L315-L410) | API 与 6 个业务 Lambda 已确认 | 旧 Lambda 执行日志存在；latest contract 未部署 | 部署强，版本风险高 |
| DynamoDB | PAY_PER_REQUEST、PITR、TTL：[backend L63-L73](https://github.com/CharlesLiuZC/NBA-AWS-CV-Agent/blob/1b46901e23e82199006818465867e3bbad2bbb69/aws/cdk/nbaws/backend_stack.py#L63-L73) | Jobs 表已确认 | 本轮查询返回的记录为 `DONE`，但无 latest provenance 字段 | 旧链可信，latest 不可归因 |
| EventBridge | S3 `raw/` ObjectCreated 路由：[frontend L114-L128](https://github.com/CharlesLiuZC/NBA-AWS-CV-Agent/blob/1b46901e23e82199006818465867e3bbad2bbb69/aws/cdk/nbaws/frontend_stack.py#L114-L128) | 规则已确认 | 旧 raw 对象触发链与 SFN 时间相符 | 旧链部分可信 |
| Step Functions | ECS task token → finalize：[backend L181-L255](https://github.com/CharlesLiuZC/NBA-AWS-CV-Agent/blob/1b46901e23e82199006818465867e3bbad2bbb69/aws/cdk/nbaws/backend_stack.py#L181-L255) | 状态机已确认 | 1 次 `SUCCEEDED`，历史显示 ECS task 与 Lambda finalize 均成功 | 有真实旧执行 |
| ECS Fargate / ECR | 4 vCPU/16 GiB、CPU worker：[backend L75-L119](https://github.com/CharlesLiuZC/NBA-AWS-CV-Agent/blob/1b46901e23e82199006818465867e3bbad2bbb69/aws/cdk/nbaws/backend_stack.py#L75-L119) | 集群、task definition、ECR 两镜像已确认 | 旧媒体成功产出；内容是 ffmpeg 渲染而非 CV 分析 | 渲染证据强，分析证据无 |
| AgentCore Runtime | ECR 容器、Bedrock provider、Memory 环境：[agent stack L154-L213](https://github.com/CharlesLiuZC/NBA-AWS-CV-Agent/blob/1b46901e23e82199006818465867e3bbad2bbb69/aws/cdk/nbaws/agent_stack.py#L154-L213) | Runtime `READY`，镜像 `nbaws-commentator:9f80ca33` | 10-07 多次 runtime 启动日志，只有 `provider=bedrock`；未见同 run 输出 | 资源可信，业务调用待证 |
| AgentCore Gateway / Memory | 4 Lambda targets 与 Memory：[agent stack L174-L243](https://github.com/CharlesLiuZC/NBA-AWS-CV-Agent/blob/1b46901e23e82199006818465867e3bbad2bbb69/aws/cdk/nbaws/agent_stack.py#L174-L243) | Gateway、4 targets、Memory 已确认 | 工具读固定 `bus/default`，没有 run/revision tool trace | 资源可信，闭环待证 |
| Bedrock | Runtime 默认 Bedrock model：[agent stack L196-L209](https://github.com/CharlesLiuZC/NBA-AWS-CV-Agent/blob/1b46901e23e82199006818465867e3bbad2bbb69/aws/cdk/nbaws/agent_stack.py#L196-L209) | Runtime 环境声明 Bedrock provider | 启动日志不能证明一次成功模型调用 | 未形成调用证明 |
| CloudWatch / X-Ray | SFN 全日志、Lambda tracing、worker X-Ray policy：[backend L137-L143、L238-L254](https://github.com/CharlesLiuZC/NBA-AWS-CV-Agent/blob/1b46901e23e82199006818465867e3bbad2bbb69/aws/cdk/nbaws/backend_stack.py#L137-L143) | 核心 log groups 存在 | 可见旧 job 时间；无跨 Viewer/Agent/ClaimGate 的同 run trace | 部分 |
| SSM / Secrets Manager | bucket/runtime ARN 与 GLM secret：[agent stack L140-L151、L245-L251](https://github.com/CharlesLiuZC/NBA-AWS-CV-Agent/blob/1b46901e23e82199006818465867e3bbad2bbb69/aws/cdk/nbaws/agent_stack.py#L140-L151) | 对应资源已确认 | 非评分业务输出 | 部署可信 |
| SQS / DLQ | 显式 opt-in：[backend L283-L310](https://github.com/CharlesLiuZC/NBA-AWS-CV-Agent/blob/1b46901e23e82199006818465867e3bbad2bbb69/aws/cdk/nbaws/backend_stack.py#L283-L310) | 当前三栈未创建 | 无 | 条件能力，不算当前接入 |
| CodeBuild | 可选构建器：[infra L56-L181](https://github.com/CharlesLiuZC/NBA-AWS-CV-Agent/blob/1b46901e23e82199006818465867e3bbad2bbb69/aws/cdk/nbaws/infra.py#L56-L181) | 有历史 log group；当前栈采用预建 ECR | 未见 latest 成功 build/deploy | 历史痕迹，当前 workflow 风险 |
| Transcribe / Polly / MediaConvert / Rekognition | adapter：[L35-L78](https://github.com/CharlesLiuZC/NBA-AWS-CV-Agent/blob/1b46901e23e82199006818465867e3bbad2bbb69/aws/optional_services/service_adapter.py#L35-L78) | 未在三核心栈中声明；本轮未做账号全量枚举 | 无 caller、poll、结果 SHA 或 GateReport | 仅源码入口 |
| Textract / SNS | adapter：[L81-L113](https://github.com/CharlesLiuZC/NBA-AWS-CV-Agent/blob/1b46901e23e82199006818465867e3bbad2bbb69/aws/optional_services/service_adapter.py#L81-L113) | 未核验 | Textract 同步返回 blocks、SNS 返回 ID；无持久化闭环 | 仅源码入口 |
| SageMaker Endpoint / Athena / Batch Transform | adapter：[L116-L164](https://github.com/CharlesLiuZC/NBA-AWS-CV-Agent/blob/1b46901e23e82199006818465867e3bbad2bbb69/aws/optional_services/service_adapter.py#L116-L164) | 未核验 | 没有生产 caller 与同 run 结果；冠军七步令仍将 SageMaker Batch 定为 `UNVERIFIED` | 仅源码入口/待验 |
| EC2 / Aurora / MediaLive / EKS | 生命周期 helper：[L167-L209](https://github.com/CharlesLiuZC/NBA-AWS-CV-Agent/blob/1b46901e23e82199006818465867e3bbad2bbb69/aws/optional_services/service_adapter.py#L167-L209) | 未核验 | helper 本身不接受 RunManifest，也不收集输出 SHA/ClaimGate | 运维入口，不算业务整合 |

`docs/AWS_SERVICE_PROOF.md` 正确区分了 `core wired`、`adapter wired` 与 runtime proof，[L5-L13](https://github.com/CharlesLiuZC/NBA-AWS-CV-Agent/blob/1b46901e23e82199006818465867e3bbad2bbb69/docs/AWS_SERVICE_PROOF.md#L5-L13)，但其中 SageMaker Training/Batch 被同时写成 external adapter 和“已有主链能力”，[L50](https://github.com/CharlesLiuZC/NBA-AWS-CV-Agent/blob/1b46901e23e82199006818465867e3bbad2bbb69/docs/AWS_SERVICE_PROOF.md#L50)、[L69-L70](https://github.com/CharlesLiuZC/NBA-AWS-CV-Agent/blob/1b46901e23e82199006818465867e3bbad2bbb69/docs/AWS_SERVICE_PROOF.md#L69-L70)，且 EKS 行重复。应以七步令 `UNVERIFIED` 和实际 runtime ledger 为准。

## 五、AWS 只读探针结果

探针在 2026-10-08 00:00–00:10 +08 执行；先验身份匹配后才继续。以下命令均为读取，不包含凭证或业务输入。

| 探针 | 结果 | 可证明 / 不可证明 |
|---|---|---|
| `aws sts get-caller-identity --profile nba --region us-east-1` | Account `766815611718`，assumed role `NBAHackathonParticipantRole/chain-refresh` | 查询目标账号正确；不说明资源属于 latest commit |
| `cloudformation describe-stacks/list-stack-resources/get-template` | Backend/Frontend/Agent 均 `CREATE_COMPLETE`；最近更新时间为 10-06 07:35/07:37/07:42 UTC；模板中 IAM role boundary 覆盖 9/9、2/2、6/6 | 栈与 boundary 真实；不证明 10-07 latest 已部署 |
| CloudFront GET `https://d93lj63gvn208.cloudfront.net/` | HTTP 200；内容 SHA-256 `949085c22146de88f738ec6b71e1e4509168d63c1ba2c625ae9733b51e31267e`，等于锁定提交的 Viewer | 当前静态 Viewer 与 latest 文件一致；不代表后端一致 |
| `stepfunctions list-executions/get-execution-history` | 本轮查询返回 1 次：`job-1791274273-5c6797`，10-06 16:11 +08，`SUCCEEDED`；ECS `runTask.waitForTaskToken` 与 Lambda finalize 成功 | 旧版 AWS 渲染链真实跑过 |
| S3 metadata + `current.json` | `raw/job-179…mp4` 18.4 MB；`media/job-179…mp4` 15.1 MB 与 json；`published/current.json` 指向 `ep_houdal_0201/r0001`，该 prefix 有 manifest/claims/window_race/visual/commentary/release 6 件对象 | 媒体与 RunBundle 都存在；run ID 不同，不能当作一条闭环 |
| DynamoDB 限字段扫描 | 表内 1 条 `job-179…`，状态 `DONE`；投影未返回 run/code/config/input/manifest 字段 | 已部署版本早于 latest provenance 合同 |
| Lambda configuration | 业务 Lambda 均在 10-06 15:35–15:36 +08 更新；`CODE_SHA`、`CONFIG_SHA256`、`LOG_SCHEMA` 均空/未配置 | latest 后端部署不可归因 |
| ECR `describe-images` | worker/commentator 仅见 `manual-v1` 与 `9f80ca33`，10-06 推送；AgentCore 运行时引用 `nbaws-commentator:9f80ca33` | 容器镜像真实；不是 latest commit 标签 |
| AgentCore control + CloudWatch | Runtime `READY`，last updated 10-06；10-07 多个日志流只记录 `commentator runtime ... provider=bedrock` | Runtime 启动过；不能证明有效聊天、Gateway tool、Memory 或 Bedrock 模型成功输出 |

没有遇到 AWS 权限阻断，因此“未核验”的可选服务表示本轮按范围没有做账号全量枚举或业务调用，不表示资源数量为 0。

## 六、源码业务闭环核验

### 6.1 输入与 provenance

latest source 能验证 `run_id`、配置哈希、代码 SHA 和输入哈希的格式，并把这些字段传入 Fargate，[contracts L80-L127](https://github.com/CharlesLiuZC/NBA-AWS-CV-Agent/blob/1b46901e23e82199006818465867e3bbad2bbb69/aws/api-lambdas/contracts.py#L80-L127)、[backend L193-L219](https://github.com/CharlesLiuZC/NBA-AWS-CV-Agent/blob/1b46901e23e82199006818465867e3bbad2bbb69/aws/cdk/nbaws/backend_stack.py#L193-L219)。但 `submit.py` 仍接受客户端提供的 `input_hash`，[L47-L73](https://github.com/CharlesLiuZC/NBA-AWS-CV-Agent/blob/1b46901e23e82199006818465867e3bbad2bbb69/aws/api-lambdas/submit.py#L47-L73)，而 raw-event 路径只在对象事件提供 checksum 时取得摘要，[raw_event L25-L34](https://github.com/CharlesLiuZC/NBA-AWS-CV-Agent/blob/1b46901e23e82199006818465867e3bbad2bbb69/aws/api-lambdas/raw_event.py#L25-L34)。当前浏览器上传没有提交文件 SHA。最小修法是上传后由可信执行面读取 S3 checksum 或计算 SHA-256，并把服务端值写入 RunManifest；客户端值只作预期值比对。

### 6.2 分析与渲染

Fargate 的 CPU-only 设计符合冠军路线约束，但当前 `PIPELINE_MODE=cloud-demo`，[backend L106-L118](https://github.com/CharlesLiuZC/NBA-AWS-CV-Agent/blob/1b46901e23e82199006818465867e3bbad2bbb69/aws/cdk/nbaws/backend_stack.py#L106-L118)，业务代码没有执行关键回合检测、WorldState 构建或 ClaimGate。它消费的是固定 `bus/default/events.json`，因此一次成功执行只能证明 AWS I/O 和渲染，不证明该输入视频被分析。

### 6.3 发布与 Viewer

Viewer 的 RunBundle 面板会在资源请求失败时显示 `NOT_AVAILABLE`，这是正确改进。但它只比较 pointer 与 release 中的 `manifest_sha256` 字符串；`g.state` 仅控制 badge 颜色，页面仍渲染全部 window-race envelopes，并显示“本页面全部数据来自该 RunBundle”，[Viewer L182-L212](https://github.com/CharlesLiuZC/NBA-AWS-CV-Agent/blob/1b46901e23e82199006818465867e3bbad2bbb69/aws/web/index.html#L182-L212)。同时视频、事件和聊天仍由 job 状态与独立 Agent API 驱动，[Viewer L220-L286](https://github.com/CharlesLiuZC/NBA-AWS-CV-Agent/blob/1b46901e23e82199006818465867e3bbad2bbb69/aws/web/index.html#L220-L286)。这是一项可复核风险，不等于线上已经展示了错误结论。

最小验收条件：只有 `release.claim_gate.state == PASS` 且 pointer/release/对象摘要均匹配时，页面才进入 published 状态；视频、事件、claims、window_race、Agent prompt 都必须来自同一 `run_id/revision`。

### 6.4 Agent 与工具

AgentCore Runtime/Gateway/Memory 资源是真实的，但工具 Lambda 与 Runtime 默认读取 `bus/default`，[agent stack L196-L205、L231-L234](https://github.com/CharlesLiuZC/NBA-AWS-CV-Agent/blob/1b46901e23e82199006818465867e3bbad2bbb69/aws/cdk/nbaws/agent_stack.py#L196-L205)，聊天 payload 只发送 `prompt`，[chat L50-L55](https://github.com/CharlesLiuZC/NBA-AWS-CV-Agent/blob/1b46901e23e82199006818465867e3bbad2bbb69/aws/api-lambdas/chat.py#L50-L55)。即使修复 session 长度，也需要在服务端解析并验证 `run_id/revision/manifest_sha256`，只让 Agent 读取通过 ClaimGate 的不可变前缀；AgentCore 失败继续不阻塞基线发布。

### 6.5 可选服务 adapter

`service_adapter.py` 的导入无副作用，边界设计合理；问题在于大部分函数仅提交任务并返回 ID。当前没有统一的：

1. 幂等键与重试语义；
2. poll/wait 到终态；
3. 结果对象与输出 SHA 收集；
4. GateReport/ClaimGate 回写；
5. Step Functions 生产 caller。

EC2/Aurora/MediaLive/EKS helper 甚至不接 RunManifest。因此函数存在应计为“静态 adapter 可识别”，不能计为“业务已经整合”。

## 七、官方 Portal 状态

- Team：`Team41`；仓库已 locked 为 `CharlesLiuZC/NBA-AWS-CV-Agent`，不可更换。
- Portal 未显示分数或排行榜；用户确认评分由 AWS 后台进行。本报告不等待榜单，也不推测数字。
- 当前可见的 Submit entry URL 输入框为空；这只说明当前页面状态，不能推出后端没有历史提交。
- 截止时间：2026-10-10 20:00（北京）。
- GitHub 安装已链接与比赛 URL 已提交是两件事；建议在截止前由负责人确认 CloudFront URL 已写入并保存 Portal 截图/回执。

## 八、最小修复与三人 2 小时执行块

优先补主链证据，不继续堆服务数量。沿用已交付手册的三人分工：A 负责事实与运行/发布合同，B 负责感知、分析和 CPU worker，C 负责 Viewer、Agent 与 AWS 云端操作。A 可以准备 IaC/工作流代码，云端部署、镜像推送与新任务启动统一由 C 执行，避免两个部署负责人并发覆盖。

| 时间块 | A：事实/运行与发布合同 | B：感知/分析/worker 与独立 QA | C：Agent/Viewer/AWS 操作 |
|---|---|---|---|
| 0–2h | 准备 boundary-safe ECR 工作流代码、锁定 SHA/配置合同；定义输入摘要与发布引用校验，完成区域/boundary 静态检查。 | 接可信输入摘要校验；将事件路径改为 run/revision；冻结分析后端→Fargate 输入输出合同。 | 修复 33–256 session 与服务端校验；chat 增加 run/revision/manifest；Viewer 在 ClaimGate 非 PASS 时 fail-close。 |
| 2–4h | 接 `finalize → assemble → ClaimGate → conditional pointer`；失败不切指针；准备完整发布候选。 | 将已验证的分析产物接给 CPU worker，检查输出摘要与失败产物；复核 A 的发布合同。 | 页面视频/事件/叙事统一读当前 bundle；候选冻结后才推镜像/部署并核对 Lambda env、ECR digest、Runtime revision。候选未就绪则继续预检，部署顺延。 |
| 4–6h | 核对 canary 的 manifest、release、代码 SHA 和 CAS 结果，整理 evidence ledger。 | 独立检查输入/分析/渲染/ClaimGate 的输出与 SHA；人工复核回合证据是否对应本次输入。 | 启动一个小片段 canary 与有效 AgentCore 调用，保存 execution/model/tool trace；验收 Viewer、资源清单与 Portal URL 提交状态。 |

这是首轮修复与 canary 的 **6 小时估算**，不承诺所有工作必在该窗口完成；未完成的依赖必须顺延，不能发布半成品。新 canary、模型调用和部署会产生云端写入，属于后续实施计划，本次审计没有执行。

完成判定不是“服务数增加”，而是一个 canary run 同时具备：可信输入摘要、分析产物、CPU 渲染、ClaimGate、CAS 指针、Viewer、有效 AgentCore 会话、工具 trace 与不可变输出 SHA。canary 通过后仍需另留 **2 个各 2 小时的团队时段**，完成正常、降级两次 105 分钟运行加 15 分钟回顾；canary 不能代替彩排。新 run 失败时旧 current 可以保留为历史发布，但页面必须明确本次失败，不能冒充新 run 成功。

## 九、DeepSeek 扫描与 Sol 验收记录

按最新 `AGENTS.md`，两路批量扫描均通过官方 DeepSeek API 隔离执行，模型 `deepseek-flash`、`reasoning_effort=max`；批量扫描未转用 Luna，也未调用其他业务模型；分析与终审由 Sol/root 完成。凭证只从 `DEEPSEEK_API_KEY` 读取，未打印或落盘。

| Worker | 范围 | 最终 request ID | Usage | 结构化验收 |
|---|---|---|---|---|
| A | CDK/IAM/region/deploy workflow/资源覆盖 | `2ff5ab03-07a6-4477-9707-e7767cc41462` | prompt 23,554；completion 32,768；reasoning 29,899 | HTTP 成功；答案在 32,768 上限截断，JSON 未闭合，**未接受**；由 Sol 用固定 SHA 和 AWS 模板补验。首轮 `cef85f3a-5a72-4397-ae8f-bb5aa093369e` 也因 8,192 全 reasoning 而无可见答案。 |
| B | worker/Agent/Viewer/证据闭环 | `fe7a6aa2-caa2-43fc-852c-33f4a58933cc` | prompt 34,038；completion 18,047；reasoning 10,968 | JSON 可解析，**候选接受后逐条源码复核**。首轮 `3fcbafda-7dda-4cdb-94c6-cf817b6bcc63` 无可见答案。 |

原始可审计元数据位于：

- `conversations/conv-20261007-aws-scoring-audit/worker_source_manifest.json`
- `conversations/conv-20261007-aws-scoring-audit/worker_first_pass_metadata.json`
- `conversations/conv-20261007-aws-scoring-audit/worker_second_pass_metadata.json`
- `conversations/conv-20261007-aws-scoring-audit/worker_run_metadata.json`
- `conversations/conv-20261007-aws-scoring-audit/worker_a_result.json`
- `conversations/conv-20261007-aws-scoring-audit/worker_b_result.json`

`ok=true` 只表示 HTTP transport 成功；本报告另以 `accepted/validated` 区分结构化结果是否可用。

## 十、范围、限制与最终裁定

- 源码固定到 `1b46901e…`，没有用本地旧 HEAD 代替远端 latest，也没有无限追随后续提交。
- 未运行大测试、模型训练、CDK deploy、workflow dispatch、AgentCore/Bedrock invoke 或云资源/生产代码写入；仅写审计文档、日志与脱敏元数据，并按用户编排要求调用 DeepSeek 扫描 API。
- GitHub Actions 的运行历史未形成足够证据；即使 connector 的 PR 首屏为空，也不能推断仓库从无 Actions。
- 可选服务没有做账号全量枚举；“未核验”与“资源为 0”严格分开。
- Cloud Scoring Arena 的实际 rubric 和得分不可见；源码中的内部估分、服务数量和文档措辞均不能代替官方评分卡。

**最终裁定：当前作品已具备可被机器识别的广泛 AWS 架构和一条真实旧版云渲染链，且 Viewer/RunBundle 静态展示有明显进展；最主要的评分暴露面是 latest 后端未部署、默认 Agent 会话参数不合法、分析主链尚未进入 AWS run、发布与 Viewer/Agent 不是同一 run。修复顺序应严格按 Top 5 与三人执行块推进。**
