# conv-20261006-1522 · AWS 交付:绕开 CodeBuild,本地构建推 ECR + CDK 静态引用,三栈复活

## 任务输入(主Agent 派发,卡6/A线,原文要点)

- 定诊:CDK 三栈部署发车但 Backend 栈 ROLLBACK_COMPLETE。WorkerImageBuildRole(CodeBuild)被主办方 permissionsBoundary(NBAHackathonParticipantBoundary)挡死——boundary 允许集不含 s3:GetBucketLocation/ecr:GetAuthorizationToken 等镜像构建全局 API("no identity-based policy allows")。主办方口径"cdk deploy 直接部署"不含我们的 CodeBuild 镜像构建路径。结论:绕开 CodeBuild,本地 docker 构建+推 ECR,CDK 静态引用镜像。
- 任务:①读三栈+Dockerfile 定位 CodeBuild trigger ②镜像引用改静态 ECR+NBAWS_IMAGE_SOURCE=codebuild|ecr 开关(默认 ecr)③本地构建推送(nbaws-pipeline-worker 已存在空仓;agent 仓需创建)④删 NbawsBackend ROLLBACK_COMPLETE 空壳栈⑤cdk deploy --all 盯三栈终态⑥REPORT_BOARD 记行+终态汇报。
- 纪律:不删数据文件(云端删除仅限 NbawsBackend 空壳);密钥不回显;AWS_PROFILE=nba;Python 用 D:\anaconda3\python.exe;失败重试≤2。
- 中途协调者补令:用户已授权(NBAWS_IMAGE_SOURCE=ecr 静态引用+本地构建推 ECR,CodeBuild trigger 全路径移除或彻底短路,不留半挂 Custom Resource);预案①Lambda 角色若被 boundary 挡(kms:Decrypt)→去 KMS 化②ECS 任务角色缺动作逐一降级③优先级 Frontend>Agent>Backend,不恋战。

## 执行记录(工具动作摘要)

1. 定诊:读 backend/agent/frontend 栈、infra.py(ecr_codebuild_image=ECR+CodeBuild+Trigger Lambda+CustomResource)、roles.py、Dockerfile×2、aws-ci.yml(本地 docker build 有 CI 先例)、sync-code.ps1、validate_templates.py、aws-deploy.yml、app.py、cdk.json。
2. 改造(全部落地):
   - `aws/cdk/nbaws/infra.py`:新增 IMAGE_SOURCE_ECR/CODEBUILD、resolve_image_source()(NBAWS_IMAGE_SOURCE 默认 ecr)、image_tag()(NBAWS_IMAGE_TAG 默认 manual-v1);ecr_codebuild_image 增加 image_source 参数——ecr 模式走 ecr.Repository.from_lookup 返回 (repo, None),模板零 CodeBuild/CustomResource/源码资产;codebuild 路径原样保留。
   - `backend_stack.py`/`agent_stack.py`:栈签名加 image_source;add_dependency 加 None 守卫;镜像引用 from_ecr_repository(repo, image_tag())。
   - `app.py`:image_source=resolve_image_source();仅 codebuild 模式要求 NBAWS_ENABLE_IMAGE_BUILDS=true(ecr 模式该 flag 为无操作)。
   - `aws/scripts/validate_templates.py`:感知 NBAWS_IMAGE_SOURCE——codebuild 模式保持原断言(2×Custom::EcrImageBuild+SourceHash+DependsOn);ecr 模式断言零 CodeBuild/零 build run/无 SourceHash/runtime 引用预建仓。
   - `.github/workflows/aws-ci.yml`+`aws-deploy.yml`:钉 NBAWS_IMAGE_SOURCE=codebuild(无凭据 synth 可跑+保持模板覆盖,留给主办方解开后的正式 CI)。
   - `aws/README.md` §四重写:ecr 模式本地构建推送完整命令序列+口径说明;§一/§八同步。
3. 关键坑:from_lookup 的 context lookup 只在 cdk CLI(--profile nba)下解析;直跑 app.py 或 env 凭据 eval 均得 DUMMY_ARN。cdk synth --profile nba 后 ContainerUri=766815611718.../nbaws-commentator:manual-v1 正确,且 lookup 已缓存进 cdk.context.json(untracked)。
4. 验证:aws/tests 7 用例 OK;compileall OK;ecr 模式+codebuild 模式 synth+validate_templates 均 errors:[];两模板 grep kms: 动作=零(协调者预案①的 KMS 排查实证:栈代码层无 KMS 依赖)。
5. AWS 侧:NbawsBackend(ROLLBACK_COMPLETE 空壳)已删除并 wait stack-delete-complete(注:CLI 2.37.9 的 wait 子命令是 stack-delete-complete 非 delete-complete);nbaws-pipeline-worker 仓确认空(list-images=[]);创建 nbaws-commentator 仓(MUTABLE+scanOnPush)。注:任务原文写"nbaws-agent-runtime",实际栈引用仓库名为 nbaws-commentator,以栈代码为准。
6. 镜像:sync-code.ps1 过;docker daemon 29.4.2 linux/x86_64;ECR login 成功;worker(amd64)+agent(arm64)并行构建中,tag=9f80ca33(commit 短sha)+manual-v1。

## 结果(终态,15:46)

- **三栈全绿**:NbawsBackend / NbawsFrontend / NbawsAgent 全部 CREATE_COMPLETE(cdk deploy --all,Agent 栈 200s/总 649s,零重试)。
- **镜像**:nbaws-commentator linux/arm64 87MB(digest sha256:eace45e3...)、nbaws-pipeline-worker linux/amd64 334MB(digest sha256:cecea2c4...),tag=9f80ca33+manual-v1 双推,ECR 两仓各 1 image 2 tags。
- **关键输出**:CloudFrontUrl=https://d93lj63gvn208.cloudfront.net/(curl 200 首页实测渲染正常);ApiBaseUrl=https://t1jbpkcft1.execute-api.us-east-1.amazonaws.com/prod/;AgentRuntimeArn=arn:aws:bedrock-agentcore:us-east-1:766815611718:runtime/nbaws_commentator-zCDKrI2HFh;GatewayEndpoint=https://nbaws-tool-gateway-e0j4j0oskh.gateway.bedrock-agentcore.us-east-1.amazonaws.com/mcp;MemoryId=nbaws_commentator_mem-uuGvJbBFyb;输出全文=aws/cdk/cdk-outputs-20261006.json。
- **改动文件**:aws/cdk/nbaws/{infra,backend_stack,agent_stack}.py、aws/cdk/app.py、aws/scripts/validate_templates.py、.github/workflows/{aws-ci,aws-deploy}.yml、aws/README.md。
- **kms 排查(协调者预案①)**:两栈模板 grep 实证零 kms: 动作——boundary kms 缺口对当前模板无影响,无需去 KMS 化。
- **未做(非阻塞,已在板上登记)**:E2E 视频冒烟(上传→SFN→/media)、nbaws/glm secret 注入(可选)、Fargate task 实际拉镜像验证(首任务时才拉)。
- REPORT_BOARD 已记行(15:46);Handoff §58 已上浮。

