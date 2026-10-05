# conv-20261004-2358-赛前借用分析

主题：通读赛题/培训逐字稿/项目进度 + 5 个附件资产（1 论文 PDF + 4 个 GitHub 项目 zip）→ 赛事主题重析 + "零二次开发可借用点"盘点

---

## Round 1（2026-10-04 23:58）

### 用户输入（原文）

> 你先通读一下赛事的主题、培训会议逐字稿、我们项目的整体进度，然后你读一下我附件中的这些数据，对赛事主题进行重新的分析。然后你要思考一下这里面项目中有没有我能够直接借用的点，不用二次开发[Attached application/pdf: wideopenspacesMITSloan.pdf]
> [zip: project_kick-main.zip / footballanalysis-main.zip / sportmuse-analysis-platform-main.zip / AI-ML-CV-NBA-Basketball-Analytics-System-Interface-main.zip]

### 关键工具动作

1. 读 `docs/COMPETITION_BRIEF.md`（赛题全文）、`analysis/2026-10-01-championship-research/source-documents/BroadcastCode「深度赛场」赛事 · 赛前培训直播 会议纪要.md`（含完整逐字稿）、`Handoff+对话记录.md` 全文（§0-§28 + 删除禁令）
2. 解压 4 个 zip 到 `D:/下载/_borrow_extract/`；pypdf 抽取 PDF → wideopenspaces.txt
3. 逐项勘察：sportmuse（README/LICENSE/pipeline/tts_engine/commentary/config/.env.example/example_download）、AI-ML-CV（README/main.py/tactical_view/models/stubs）、project_kick（football_visuals README/LICENSE GPL-3.0）、footballanalysis（README 五模块）
4. **关键验证**：AI-ML-CV 的 models/*.pt 均为 134 字节 Git LFS 指针（真身 172MB 未随 zip），torch.load 全失败；stubs 可载（list 型 117 帧）
5. 上下文已有：NBA中国官网数据说明.md（xFG%/Gravity/Leverage 官方口径表）

### 助手输出（结论存档，全文见本轮回复）

**赛题重析要点**：
- 考试视频=48s 训练素材二抽一（早8点抽签），18:00 发放→2h 调优→20:00 硬截止；普通直播画面
- 100 分=机器 35（CloudFront URL/CDK/AWS Agent 服务三硬性+托管服务多样性——**我们当前最大空白**）+ 人工 55（准确度/内容/观感 UX-UI）+ 问答 4 + 投篮 6
- 官方"深度赛场"数据=鹰眼 29 点+AWS 模型的**赛季聚合指标**（NBA 中国官网专题口径），非逐回合格点流 → 逐回合空档/引力须自算（CV 单应追踪已有数据）
- 对标=腾讯 NBA 总决赛"深度赛场"；王乐警告：数据堆砌=喧宾夺主

**借用结论（按价值序）**：
1. **sportmuse（MIT/中文全栈）**：TTS+timeline+混音+双版成片+SRT 整链函数级即用（对冲 CosyVoice 未落地）；三风格中文解说话术模板直接复制；FastAPI+React 作品页骨架。⚠️ .env.example 含作者泄漏的 DeepSeek 真实 key，严禁使用
2. **Wide Open Spaces 论文**（实为足球 Fernandez&Bornn 2018）：球员影响场(双变量正态/速度拉伸/离球调形)→队伍 logistic 控制度→SOG/SGG 空间增益——引力/空档的逐回合实测配方，我们输入全齐（单应+分队+速度），~50 行 numpy
3. **AI-ML-CV-NBA**：球检测+插值+控球判定+传球/抢断链+2D 小地图 逻辑可借；⚠️ .pt 全是 LFS 指针需到原 repo 拉；⚠️ 无 LICENSE 文件
4. **project_kick（GPL-3.0）**：只借"结构与图式"（单一设计 tokens 真源组织法/pitch-control 等高线图式/路演 deck 骨架），不抄代码文本（GPL 传染）
5. **footballanalysis**：基本无可借（我们 CV 栈全面更优）；仅 Keywords Spotting 概念可参考

**优先级**：① AWS 35 分工程缺口（sportmuse 页面+CDK+AgentCore）② narrate 成片链 ③ analyze 升维（论文配方+球检测）④ 全部借用件先在陌生 48s clip 彩排

Handoff 同步：§29。

---

## Round 2（2026-10-05 凌晨）

### 用户输入（原文）

> 补 AWS 35 分工程缺口，严格按照赛事培训，赛事官方的要求进行，你可以去公开网站、AWS爬取技术文档、API文档等

### 关键工具动作

1. 本地 aws_kb 文本检索（向量环境依赖冲突改 grep）：确认 AgentCore CLI 底层=CDK、us-east-1 支持、Gateway 端点 `gateway-id.gateway.bedrock-agentcore.{region}.amazonaws.com/mcp`、invoke 端点/会话头、Memory SDK、按秒计费口径
2. 官方 awslabs/agentcore-samples：抓 basic-runtime CDK 范例全文（CfnRuntime+ECR+CodeBuild+AgentCoreRole 策略+build_trigger Lambda）→ `D:/Desktop/NBA AWS/_tmp_basic_runtime_stack.py`
3. aws-cdk-lib 源码/API 内省：`aws_bedrockagentcore` 模块含 L2 Runtime/Gateway/Memory（RuntimeProps/AgentRuntimeArtifact 四态/MemoryProps/GatewayProps+add_lambda_target/ToolSchema.from_inline）
4. 建 `aws/cdk/.venv`（aws-cdk-lib 2.244 级）实测 287 导出类全可用
5. 写 `aws/` 工程 28 文件 + `cdk synth` 迭代 10 轮修 API 变更 → **三栈全绿**，模板资源普查确认

### 助手输出（结论存档）

**AWS 35 分工程已落地**（`aws/`，本地 synth 验证通过，真实部署等账号）：
- 三硬性对应物：① CloudFront URL=FrontendStack 输出（S3+OAC+/api 反代）② 单 CDK app 三栈 `cdk deploy --all` ③ Agent=Bedrock AgentCore Runtime(L2)+Gateway(4 MCP 工具 Lambda)+Memory
- 17 类托管服务（AgentCore×3/Bedrock/CloudFront/S3/APIGW/Lambda/DynamoDB/SFN/Fargate/EventBridge/CodeBuild/ECR/Secrets/SSM/Cognito/CW+XRay）
- 页面/worker/容器/验收清单/比赛日时刻表全就位；runbook=aws/README.md
- 10 个 CDK 新版 API 坑全记录（Handoff §30）
- 待办：账号到手跑 README §四部署序→§五验收；Portal sample 核对模型 ID；P2 worker full 模式

Handoff 同步：§30。
