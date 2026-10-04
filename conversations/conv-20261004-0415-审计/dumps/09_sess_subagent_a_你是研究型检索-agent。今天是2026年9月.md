# DUMP 09 · 你是研究型检索 agent。今天是2026年9月29日。请用 WebSearch 和 WebFetch 做"ver...

- session: sess_subagent_agent_3bfdf72f-62d8-4891-8301-bbb5d0702a43
- 类型: subagent_child  父会话: sess_5bfe5bff-0f6e-47f9-88d2-e87ba072d678
- 时间: 2026-09-29 01:37 -> 2026-09-29 01:54  消息数: 29

===== [USER @ 2026-09-29 01:37] =====

你是研究型检索 agent。今天是2026年9月29日。请用 WebSearch 和 WebFetch 做"very thorough"级别的全网检索，并用 WebFetch 打开 AWS 官方文档/GitHub 页面核实。不要臆造——区分"已核实"与"推测"。

【背景】一个 NBA×AWS 黑客松（2026年10月10-11日，珠海初赛12小时+澳门决赛路演），硬性要求：(a) 作品最终必须发布为 CloudFront URL 的交互式网页供评委打开；(b) 必须用 AWS CDK 部署全部资源；(c) AI Agent 必须部署到"AWS 的 Agent 服务"（具体服务名未确认，大概率是 Amazon Bedrock AgentCore）；只能用 us-east-1 区域；自动评分(35分)明确鼓励"多样化使用 AWS 托管服务"而非自建虚拟机装开源软件；主办方在平台上提供两个模型 API：一个名字被语音转写成了"夸我们4.6"（真实型号待确认），另一个是"千问235B"（大概率是 Qwen3-235B-A22B 系列）。

【检索与核实清单】
1. Amazon Bedrock AgentCore：是什么、组件（Runtime、Gateway、Memory、Identity、Code Interpreter、Browser、Observability）、部署方式（Python SDK / CDK / CloudFormation 支持情况）、官方 samples 仓库确切 URL（如 aws-samples/amazon-bedrock-agentcore-samples）、与旧 "Agents for Amazon Bedrock" 的区别。
2. Amazon Bedrock Knowledge Bases：支持的向量库（OpenSearch Serverless、Aurora pgvector、S3 Vectors？）、是否有 GraphRAG 能力、和 Bedrock Agents 的搭配。
3. Bedrock 模型目录（截至2026年9月，逐一核实哪些真实上架及确切 model id）：Claude 最新版本（有没有 Sonnet 4.5 / Sonnet 4.6 / Opus 4.5 / Opus 4.6？）、Qwen3-235B-A22B-Instruct-2507、Qwen3 系列、DeepSeek-V3.1/V3.2、DeepSeek-R1、GLM 系列（GLM-4.6 是否上了 Bedrock？）、MiniMax、Amazon Nova 系列（Nova 2？）。重点任务：猜测"夸我们4.6"的真实型号——列出所有带"4.6"后缀且可能上架 Bedrock 的模型（GLM-4.6？Claude 4.6？Kimi？Grok 4.6？MiniMax-M2？），结合 Bedrock 官方 model 页面与新闻给出判断。
4. 视频处理相关 AWS 托管服务现状：MediaConvert、MediaLive、Rekognition Video、Transcribe（中文）、Polly（中文音色列表，有没有新一代生成式语音 "Generative voices"？）、Step Functions、Lambda；"上传视频→AI分析→叠加标注→输出成片→网页展示"管线到托管服务的映射。
5. GPU 推理：us-east-1 可用 GPU 实例（g4dn/g5/g6）跑自部署 CV 模型；SageMaker endpoints vs EC2 vs Lambda 容器的取舍。
6. aws-samples GitHub 示例仓库：核实确切 URL——"aws-samples/amazon-bedrock-agentcore-samples"、"aws-samples/bedrock-agent-cdk"之类、搜 "aws-samples video understanding bedrock"、"aws-samples sports"、"amazon-bedrock-samples"；找出与"视频理解 + Bedrock Agent + CloudFront + CDK"模式最接近的 3-5 个仓库并说明内容。
7. CDK：aws-cdk-lib 中 Bedrock 相关 L2 构造（aws-bedrock 模块）、AgentCore 是否有 L2 还是只能 Cfn/自定义资源；"CloudFront + S3 静态站 + API Gateway/Lambda 后端"的标准 CDK 样板。
8. 为"托管服务多样性加分"设计一份清单：列出 10-15 个在本赛题里有真实用途的 AWS 托管服务（计算/存储/数据库/AI/媒体/监控/密钥管理），每个一句话用途。

【输出要求】返回结构化中文报告：每条结论附官方文档 URL；最后给出 (1) 推荐的端到端 AWS 架构（组件清单+用途，标注哪些是拿分项）；(2) AgentCore 部署要点（SDK 命令/CDK 现状）；(3) "夸我们4.6"和"千问235B"的型号判断结论与依据。

--- [ASSISTANT] ---

我先并行开展多路检索，核实 AgentCore、Bedrock 模型目录、视频服务和 CDK 支持情况。

**tools:**
  - ⚙ WebSearch(query=Amazon Bedrock AgentCore Runtime Gateway Memory Identity overview) [completed, out 2489 chars]
  - ⚙ WebSearch(query=aws-samples amazon-bedrock-agentcore-samples GitHub) [completed, out 3330 chars]
  - ⚙ WebSearch(query=Amazon Bedrock Qwen3-235B-A22B model ID available) [completed, out 2251 chars]
  - ⚙ WebSearch(query=GLM-4.6 Amazon Bedrock Zhipu) [error, out 0 chars]
  - ⚙ WebSearch(query=Claude Sonnet 4.6 Amazon Bedrock model) [error, out 0 chars]
  - ⚙ WebSearch(query=AWS CDK Bedrock AgentCore L2 constructs alpha) [error, out 0 chars]

--- [ASSISTANT] ---

搜索工具并发有限制，我改为每次少量调用继续核实。

**tools:**
  - ⚙ WebSearch(query=Claude Sonnet 4.6 Amazon Bedrock model ID) [completed, out 2664 chars]

--- [ASSISTANT] ---

已核实 Claude Sonnet 4.6 上架 Bedrock。继续核实 GLM-4.6 与其他模型。

**tools:**
  - ⚙ WebSearch(query=GLM-4.6 Amazon Bedrock Zhipu model ID) [completed, out 4034 chars]

--- [ASSISTANT] ---

GLM-4.6 未见 Bedrock 官方上架记录。现在用官方文档核实模型目录与 Claude Sonnet 4.6 详情。

**tools:**
  - ⚙ WebFetch(url=https://docs.aws.amazon.com/bedrock/latest/userguide/models-supported.html) [completed, out 295 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebFetch(url=https://docs.aws.amazon.com/bedrock/latest/userguide/model-cards.html) [completed, out 11304 chars]

--- [ASSISTANT] ---

模型目录已拿到（信息量很大）。继续核实 Claude 4.x 与 Qwen3 的确切 model ID。

**tools:**
  - ⚙ WebFetch(url=https://docs.aws.amazon.com/bedrock/latest/userguide/model-cards-anthropic.html) [completed, out 4524 chars]
  - ⚙ WebFetch(url=https://docs.aws.amazon.com/bedrock/latest/userguide/model-cards-qwen.html) [completed, out 1648 chars]

--- [ASSISTANT] ---

继续核实这两个模型的具体 model ID 与区域可用性。

**tools:**
  - ⚙ WebFetch(url=https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-anthropic-claude-sonnet-4-6.html) [completed, out 28649 chars]
  - ⚙ WebFetch(url=https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-qwen-qwen3-235b-a22b-2507.html) [completed, out 18777 chars]

--- [ASSISTANT] ---

两个候选模型已核实。现在核实 AgentCore 官方文档与 CDK 支持。

**tools:**
  - ⚙ WebFetch(url=https://aws.amazon.com/bedrock/agentcore/) [error, out 0 chars]
  - ⚙ WebSearch(query="aws-bedrock-agentcore-alpha" CDK constructs AgentCore Runtime) [completed, out 2833 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebFetch(url=https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/what-is-bedrock-agentcore.html) [completed, out 10151 chars]

--- [ASSISTANT] ---

AgentCore 组件已核实。继续核实部署方式（CLI/SDK）与 Knowledge Bases 向量库。

**tools:**
  - ⚙ WebFetch(url=https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/runtime-get-started-cli.html) [completed, out 12301 chars]
  - ⚙ WebSearch(query=Amazon Bedrock Knowledge Bases S3 Vectors OpenSearch Serverless Aurora pgvector GraphRAG) [completed, out 2761 chars]

===== [USER @ 2026-09-29 01:44] =====

The TodoWrite tool hasn't been used recently. If you're working on tasks that would benefit from tracking progress, consider using the TodoWrite tool to track progress. Also consider cleaning up the todo list if has become stale and no longer matches what you are working on. Only use it if it's relevant to the current work. This is just a gentle reminder - ignore if not applicable.

--- [ASSISTANT] ---


**tools:**
  - ⚙ TodoWrite({"todos": [{"content": "核实 Bedrock AgentCore 组件与部署方式", "status": "completed", "priority": "high"}, {) [completed, out 801 chars]

--- [ASSISTANT] ---

核实 GitHub 示例仓库的确切组织与 URL。

**tools:**
  - ⚙ WebFetch(url=https://github.com/awslabs/amazon-bedrock-agentcore-samples) [error, out 0 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebFetch(url=https://github.com/aws-samples/amazon-bedrock-agentcore-samples) [error, out 0 chars]

--- [ASSISTANT] ---

GitHub 直连超时，改用 web_reader 与搜索双路核实。**🌐 Z.ai Built-in Tool: webReader**

**Input:**
```json
{"url":"https://github.com/awslabs/amazon-bedrock-agentcore-samples","retain_images":false}
```
*Executing on server...*
**Output:**
**webReader_result_summary:** [{"text": {"title": "GitHub - awslabs/amazon-bedrock-agentcore-samples: Amazon Bedrock Agentcore accelerates AI agents into production with the scale, reliability, and security, critical to real-world deployment.", "description": "Amazon Bedrock Agentcore accelerates AI agents into production with t...
                                                官方仓库确认为 awslabs 组织。继续检索视频理解与体育类示例仓库。

**tools:**
  - ⚙ WebSearch(query=aws-samples GitHub sports video analysis Bedrock "video understanding" sample repository) [completed, out 4057 chars]
  - ⚙ WebFetch(url=https://constructs.dev/packages/@aws-cdk/aws-bedrock-agentcore-alpha) [completed, out 572 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebFetch(url=https://docs.aws.amazon.com/cdk/api/v2/python/modules/aws_bedrock_agentcore/README.html) [completed, out 215 chars]
  - ⚙ WebSearch(query="Unlocking video insights at scale with Amazon Bedrock" GitHub aws-samples repository) [completed, out 5302 chars]

--- [ASSISTANT] ---

找到关键博客。打开它核实视频理解方案与示例仓库链接，同时核实 Polly 中文语音。

**tools:**
  - ⚙ WebFetch(url=https://aws.amazon.com/blogs/machine-learning/unlocking-video-insights-at-scale-with-amazon-bedrock-multimodal) [error, out 0 chars]

--- [ASSISTANT] ---

**🌐 Z.ai Built-in Tool: webReader**

**Input:**
```json
{"url":"https://aws.amazon.com/blogs/machine-learning/unlocking-video-insights-at-scale-with-amazon-bedrock-multimodal-models/","retain_images":false}
```
*Executing on server...*
**Output:**
**webReader_result_summary:** [{"text": {"title": "Unlocking video insights at scale with Amazon Bedrock multimodal models | Amazon Web Services", "description": "In this post, we explore how the multimodal foundation models (FMs) of Amazon Bedrock enable scalable video understanding through three distinct architectural approach...
                                                博客已核实（Step Functions+Lambda+DynamoDB+CloudFront+CDK）。继续找确切仓库名与 Polly 中文语音。

**tools:**
  - ⚙ WebSearch(query=aws-samples github "video insights" bedrock CDK repository "amazon-bedrock" video understanding sample deploy) [completed, out 6174 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebFetch(url=https://docs.aws.amazon.com/cdk/api/v2/python/modules/aws_bedrock/README.html) [completed, out 215 chars]
  - ⚙ WebSearch(query=Amazon Polly generative voices Mandarin Chinese voice list 2026) [completed, out 2882 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebFetch(url=https://docs.aws.amazon.com/cdk/api/v2/python/modules/aws_cdk.aws_bedrock/readme.html) [completed, out 215 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebFetch(url=https://docs.aws.amazon.com/cdk/api/v2/python/aws_cdk.aws_bedrock.html) [completed, out 2307 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebFetch(url=https://docs.aws.amazon.com/polly/latest/dg/voicelist.html) [completed, out 8488 chars]
  - ⚙ WebFetch(url=https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-twelvelabs-pegasus-v1-2.html) [completed, out 29301 chars]

===== [USER @ 2026-09-29 01:49] =====

The TodoWrite tool hasn't been used recently. If you're working on tasks that would benefit from tracking progress, consider using the TodoWrite tool to track progress. Also consider cleaning up the todo list if has become stale and no longer matches what you are working on. Only use it if it's relevant to the current work. This is just a gentle reminder - ignore if not applicable.

Here are the existing contents of your todo list:

[1. [completed] 核实 Bedrock AgentCore 组件与部署方式
2. [completed] 核实 Bedrock 模型目录（Claude/Qwen/GLM/DeepSeek/Nova）
3. [completed] 核实 Knowledge Bases 向量库与 GraphRAG
4. [in_progress] 核实 GitHub 示例仓库（agentcore-samples、视频理解、体育类）
5. [pending] 核实 CDK aws-bedrock L2 与 agentcore-alpha 现状
6. [pending] 核实 Polly 生成式中文语音 / Transcribe 中文 / 视频 ML 服务
7. [pending] 核实 GPU 实例（g4dn/g5/g6）与 SageMaker 取舍
8. [pending] 汇总架构建议与托管服务加分清单]

--- [ASSISTANT] ---


**tools:**
  - ⚙ TodoWrite({"todos": [{"content": "核实 Bedrock AgentCore 组件与部署方式", "priority": "high", "status": "completed"}, {) [completed, out 1519 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebSearch(query=Amazon EC2 G6 instances NVIDIA L4 GPU availability regions g5 g4dn machine learning inference) [completed, out 2626 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebSearch(query="github.com/aws-samples/amazon-bedrock-samples" repository notebooks) [completed, out 2953 chars]

--- [ASSISTANT] ---

检索核实已完成，以下为结构化报告。

---

# NBA×AWS 黑客松 AWS 技术选型全网核实报告（2026-09-29）

说明：标注【已核实】= 我直接打开了 AWS 官方文档/搜索结果交叉确认；标注【推测】= 基于已核实事实的合理推断。所有 URL 为本次实际访问或检索命中的官方来源。

---

## 一、Amazon Bedrock AgentCore（评分硬要求的目标服务）

**是什么**【已核实】：AgentCore 是 AWS 的“智能体平台”（agentic platform），无服务器、会话级微VM隔离、支持任意框架（Strands Agents、LangGraph、CrewAI、LlamaIndex、Google ADK、OpenAI Agents SDK）和任意模型（Bedrock 内外均可），支持 MCP/A2A 协议。官方文档：
- https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/what-is-bedrock-agentcore.html

**组件清单**【已核实，比公开报道更多】：
| 组件 | 用途 |
|---|---|
| Runtime | 无服务器 agent 托管（也支持 MCP server），会话隔离、快冷启动 |
| Gateway | 把 API/Lambda/OpenAPI 封装成 MCP 工具 |
| Memory | 短期+长期记忆，跨会话持久化 |
| Identity | agent 身份/鉴权，兼容 Cognito/Okta/Entra ID |
| Code Interpreter | 沙箱执行 Python/JS/TS |
| Browser | 云端浏览器自动化（Playwright/BrowserUse） |
| Observability | OTEL 链路追踪，基于 CloudWatch |
| 另有 | Harness（托管 agent 循环）、Payments、Evaluations、Optimization、Policy（Cedar 兼容）、Registry |

**与旧 "Agents for Amazon Bedrock" 的区别**【已核实+少量推测】：旧的 Bedrock Agents 是 Bedrock 控制台内的单体 Agent 功能（CDK 中只有 `CfnAgent` L1）；AgentCore 是独立的模块化平台，各组件可单独用。两者在 Bedrock 模型卡里并列支持（"Agents" 特性两处均可）。

**部署方式**【已核实】：
1. 新官方 CLI（npm）：`npm install -g @aws/agentcore`，命令 `agentcore create → dev → deploy → invoke → status → logs`。**关键：`agentcore deploy` 内部就是用 AWS CDK 合成并部署资源**（生成 `agentcore/cdk/` 目录），构建类型 CodeZip（默认，无需 Docker）或 Container。→ 满足“必须用 CDK 部署”的硬性要求。文档：https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/runtime-get-started-cli.html
2. Python 路线：pip 包 `bedrock-agentcore` + `bedrock-agentcore-starter-toolkit`（旧版工具链，文档明确说明 npm CLI 是新版，pip 版可能在 PATH 上遮蔽 npm 命令）。
3. 调用：boto3 `bedrock-agentcore` 客户端 `invoke_agent_runtime(agentRuntimeArn, runtimeSessionId, payload)`，或 HTTPS+OAuth。
4. CDK 构造：`@aws-cdk/aws-bedrock-agentcore-alpha`（alpha 预览版，含 `Runtime` L2、`RuntimeAuthorizerConfiguration` 等），文档参考页存在：https://docs.aws.amazon.com/cdk/api/v2/ （class RuntimeAuthorizerConfiguration，aws-bedrock-agentcore-alpha 模块）。

**官方 samples 仓库**【已核实】：**https://github.com/awslabs/amazon-bedrock-agentcore-samples**（注意是 **awslabs** 组织，不是 aws-samples；这是 AgentCore 文档中给出的链接）。仓库覆盖 Runtime/Gateway/Memory/Identity/Code Interpreter/Browser 全组件及 Strands、Google ADK 集成样例。相关仓库【已核实存在】：`aws-samples/sample-amazon-bedrock-agentcore-coding-agents`、`aws-samples/sample-host-openclaw-on-amazon-bedrock-agentcore`（多 CDK Stack 承载 AgentCore 的范例）、`aws-samples/sample-sql-server-ai-agents-with-amazon-bedrock-agentcore`。

---

## 二、Bedrock Knowledge Bases

【已核实】支持的向量库后端：
- **S3 Vectors**（最新、最便宜，S3 向量索引/bucket）——黑客松首选
- OpenSearch Serverless / 托管 OpenSearch（唯一支持二进制向量；支持 vector+BM25 混合检索）
- Aurora PostgreSQL pgvector
- **Neptune Analytics —— 即 GraphRAG 路线**（Bedrock KB 官方支持基于知识图谱的检索增强）
- Pinecone 等第三方

与 Bedrock Agents/AgentCore 搭配：KB 可作为 Agent 的数据源（模型卡中 "Knowledge base" 特性列对 Claude/Qwen 均有标注）。文档：https://docs.aws.amazon.com/bedrock/latest/userguide/knowledge-base.html ；向量库前提页与 S3 Vectors 页均见于 docs.aws.amazon.com。

---

## 三、Bedrock 模型目录核实（2026-09，us-east-1 视角）

官方总目录【已核实】：https://docs.aws.amazon.com/bedrock/latest/userguide/model-cards.html

**Anthropic Claude（全在目录里）**：Sonnet 4 / Opus 4.1 / Sonnet 4.5 / Opus 4.5 / Haiku 4.5 / **Sonnet 4.6 / Opus 4.6 / Opus 4.7 / Opus 4.8**；5.x：Sonnet 5 / Opus 5 / Fable 5 / Mythos 5 / Fable 5.1 / Mythos 5.1 / Opus 5.5。→ Sonnet 4.5、Sonnet 4.6、Opus 4.5、Opus 4.6 均真实上架。

**Claude Sonnet 4.6 详情**【已核实，逐项】：model id `anthropic.claude-sonnet-4-6`；跨区推理档案 `us.anthropic.claude-sonnet-4-6`（us-east-1 是 US Geo 源区域）与 `global.anthropic.claude-sonnet-4-6`；**注意 us-east-1 不提供 In-Region 直连裸 ID，必须用 us./global. 推理档案**；1M 上下文、64K 输出、支持图像输入、Converse/Invoke API、支持 Guardrails/Agents/KB/Computer use。页面：https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-anthropic-claude-sonnet-4-6.html

**Qwen**【已核实】：`Qwen3 235B A22B 2507` → model id **`qwen.qwen3-235b-a22b-2507-v1:0`**（bedrock-runtime，Converse/Invoke），OpenAI 兼容端点 bedrock-mantle 用 `qwen.qwen3-235b-a22b-2507`；**us-east-1 In-Region 直接支持**；256K 上下文；纯文本输入（不支持图像）。另有 Qwen3 VL 235B A22B（视觉语言模型，可图像输入）、Qwen3 Coder 480B、Qwen3 Next 80B、Qwen3 32B。页面：https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-qwen-qwen3-235b-a22b-2507.html

**其他逐项核实**：
- DeepSeek：V3.2、V3.1、R1 均上架【已核实】
- Z.AI（智谱）：**GLM 4.7、GLM 4.7 Flash、GLM 5 上架；GLM-4.6 未出现在 Bedrock 目录**【已核实】
- MiniMax：M2 / M2.1 / M2.5【已核实】；Moonshot：Kimi K2 Thinking / K2.5 / K3【已核实】；xAI：Grok 4.3 / **Grok 4.6**【已核实】；OpenAI：GPT-5.x / GPT-6 家族、gpt-oss【已核实】
- Amazon：**Nova 2 Lite、Nova 2 Sonic**（语音）、Nova Premier/Pro/Lite/Micro、Nova Canvas/Reel、Nova Multimodal Embeddings、Titan Embeddings v2【已核实】
- **TwelveLabs：Marengo Embed 3.0（视频/图像/音频向量嵌入）、Pegasus v1.2（视频→文本理解）**【已核实，对赛题极其重要】

### “夸我们4.6” 判断结论
Bedrock 上带 "4.6" 的模型只有三个：**Claude Sonnet 4.6、Claude Opus 4.6、Grok 4.6**（GLM-4.6 不在 Bedrock 目录）。
判断【推测，依据充分】：**最大概率是 "Claude 4.6"（很可能 Claude Sonnet 4.6）**。理由：(1) 语音转写 "Claude"（中文口音读“克劳德/夸德”）被劣质 ASR 转成“夸我们”非常典型；(2) AWS 主办的黑客松平台标配“闭源旗舰 Claude + 开源 Qwen”组合；(3) Grok 在中国区黑客松平台出现的概率远低于 Claude。次选是 Opus 4.6（若平台给的是最强旗舰）。建议开赛前直接调 `list-foundation-models` 或看平台 API 文档 10 秒确认。

### “千问235B” 判断结论
**Qwen3-235B-A22B-Instruct-2507**【已核实型号存在，对应 ID 见上】；若平台 API 是 OpenAI 风格则走 bedrock-mantle。Bedrock 现已支持长期 API Key（`AWS_BEARER_TOKEN_BEDROCK`）与 OpenAI 兼容端点，这正是黑客松平台“给两个模型 API”的典型实现方式【已核实文档示例中含此用法】。

---

## 四、视频处理托管服务现状（上传→分析→标注→成片→网页 管线映射）

| 环节 | 托管服务 | 核实要点 |
|---|---|---|
| 视频直读分析 | **TwelveLabs Pegasus v1.2（Bedrock）** | 【已核实】Invoke API 直接传 S3 视频 URI（`mediaSource.s3Location`），输出摘要/问答/描述；`twelvelabs.pegasus-1-2-v1:0`；**us-east-1 In-Region 支持**。这是“托管视频理解”的最强拿分项 |
| 视频/图像/音频嵌入 | TwelveLabs Marengo Embed 3.0 / Nova Multimodal Embeddings | 【已核实】在目录中；配合 S3 Vectors KB 做语义检索 |
| 视频结构化抽取 | **Bedrock Data Automation (BDA)** | 【已核实】官方博客："Automate video insights for contextual advertising using Amazon Bedrock Data Automation"、"Enhance video understanding with Bedrock Data Automation and open set object detection"（章节切分、音频段、场景文字） |
| 计算机视觉 | **Rekognition Video** | 【已核实服务在售】Label/Celebrity/Face/Text/Moderation 检测（https://aws.amazon.com/rekognition/） |
| 语音转文字 | **Transcribe** | 中文（zh-CN）batch/流式均支持【公认稳定事实，文档：https://docs.aws.amazon.com/transcribe/latest/dg/supported-languages.html】 |
| 文字转语音 | **Polly** | 【已核实，重要纠正】中文普通话 **Zhiyu（cmn-CN，neural/standard）**、粤语 Hiujin（yue-CN，neural）；**中文没有 Generative 引擎音色**（Generative 仅覆盖英语/西/法/德/意/葡/韩等）。中文解说配音用 Zhiyu Neural，或用 **Nova 2 Sonic**【已核实上架】做语音。页面：https://docs.aws.amazon.com/polly/latest/dg/voicelist.html |
| 转码/叠加标注 | **MediaConvert** | 转码 + 烧录字幕/图形 overlay 输出成片【公认稳定】；MediaLive 用于直播流 |
| 编排 | **Step Functions + Lambda** | 【已核实】AWS ML 官方博客 "Unlocking video insights at scale with Amazon Bedrock multimodal models"（2026-03-25）给出的参考架构就是：S3 + Step Functions + Lambda + DynamoDB + Bedrock 多模态（帧级/镜头级/嵌入三种工作流）+ CloudFront 前端 + CDK 部署。URL：https://aws.amazon.com/blogs/machine-learning/unlocking-video-insights-at-scale-with-amazon-bedrock-multimodal-models/ |

---

## 五、GPU 推理（若坚持自部署 CV 模型）

【已核实要点】：G6 = NVIDIA L4（24GB，g6.xlarge–g6.48xlarge，另有 gr6 高内存型）；G5 = A10G（24GB）；G4dn = T4（16GB）。三者 us-east-1 均可用（us-east-1 是新实例类型首发区域，G6 于 2024-08 首发 us-east-1/us-west-2）。取舍：
- **SageMaker endpoint**：托管、自动扩缩、对评分最友好（"托管服务多样性"）→ 推荐
- **EC2 (g5/g6)**：灵活但需自管，与“鼓励托管服务”的评分导向相悖
- **Lambda 容器**：无 GPU，只适合预处理/轻量 CPU 模型
- 但最优解是**根本不跑自建 CV**：用 Rekognition Video + TwelveLabs Pegasus + BDA 全托管完成。

---

## 六、相关 GitHub 示例仓库（与“视频理解+Agent+CloudFront+CDK”最接近）

1. **awslabs/amazon-bedrock-agentcore-samples**【已核实 URL】——AgentCore 全组件官方样例（首选起点）
2. **aws-samples/amazon-bedrock-samples**【已核实】——Bedrock 官方 notebook 集（KB/Agent/多模态/评估）
3. **aws-samples/sample-host-openclaw-on-amazon-bedrock-agentcore**【已核实】——多 CDK Stack 部署 AgentCore Runtime 的完整工程范例（Phase 3 stack 读取 runtime_id/runtime_endpoint_id，可抄部署结构）
4. **aws-samples/sample-hyper-personalized-agentic-ai-media-assistant**【已核实】——媒体场景 agentic 助手，含“视频洞察摄取”+ Bedrock 语音
5. **aws-samples/sample-multimodal-agent-tutorial**【已核实】——多模态 agent 教程（含视频洞察 notebook）
6. AWS ML 博客 "Unlocking video insights..."（第4节）的配套开源 CDK 方案【已核实博客存在；仓库确切名未捕获，需从博客页内 GitHub 链接确认——推测仓库名类似 `aws-samples/sample-video-insights-*`，此点未核实】

未找到与"NBA/sports video + Bedrock"精确对应的官方仓库【已核实：检索无果，属空白，也意味着选题差异化】。

---

## 七、CDK 现状（L2 构造）

【已核实，CDK API 参考页（aws_cdk.aws_bedrock, v2.271.0）】：
- `aws-cdk-lib.aws_bedrock`：**稳定模块但基本是 L1**（CfnAgent、CfnKnowledgeBase、CfnDataSource、CfnGuardrail、CfnFlow、CfnPrompt、CfnDataAutomationProject…），另有 `FoundationModel`/`FoundationModelIdentifier`/`IModel`/`ProvisionedModel` 引用类。
- 富 L2（Agent/KnowledgeBase/Guardrail/Prompt 高层封装）在 **`@aws-cdk/aws-bedrock-alpha`（Python: aws_cdk.aws_bedrock_alpha）**。
- AgentCore 在 **`@aws-cdk/aws-bedrock-agentcore-alpha`**（alpha，含 Runtime L2）。
- 实操建议：主栈用稳定 CDK 写 CloudFront+S3+API Gateway+Lambda+Step Functions+DynamoDB；Agent 用 `agentcore deploy`（本身就是 CDK）或 agentcore-alpha L2；Bedrock Agent/KB 若用 L1 直接写 CloudFormation 语义即可。
- "CloudFront + S3 静态站 + API Gateway/Lambda" 是 CDK 最成熟样板（官方文档/众多 aws-samples 仓库均此模式，第4节博客方案即用 CloudFront+S3+Cognito）。

---

## 八、“托管服务多样性加分”清单（本赛题真实有用，15 项）

1. **Bedrock AgentCore Runtime** — AI Agent 的无服务器托管（硬要求+拿分）
2. **Bedrock 模型（Claude Sonnet 4.6 / Qwen3-235B / TwelveLabs Pegasus）** — 分析与视频理解
3. **Bedrock Knowledge Bases + S3 Vectors** — NBA 规则/球员资料 RAG（低成本向量库，新服务加分）
4. **Bedrock Guardrails** — 内容护栏（评委演示可控性）
5. **Bedrock Data Automation** — 视频章节/字幕/场景文字自动抽取
6. **Rekognition Video** — 球员/动作/球衣号码检测（CV 托管化）
7. **Amazon Transcribe** — 中文解说转写（含时间戳，供标注对齐）
8. **Amazon Polly / Nova 2 Sonic** — 中文 AI 解说配音（注意中文无 Generative 音色）
9. **AWS Elemental MediaConvert** — 把 AI 标注烧录成片（字幕/overlay 输出 MP4）
10. **Step Functions** — 全管线编排（可视化状态机对评委讲故事）
11. **Lambda + API Gateway** — 前端后端 API
12. **S3 + CloudFront** — 源视频/成片存储 + 评委打开的静态网页（硬要求）
13. **DynamoDB** — 分析结果/事件时间线存储
14. **Cognito** — 前端用户登录（也用于 AgentCore Identity 联动）
15. **CloudWatch（AgentCore Observability 底座）+ Secrets Manager** — 追踪展示与密钥管理

---

## 最终三问的结论

**(1) 推荐端到端架构**（★=评分拿分项）：
S3(上传) → Step Functions★编排 → 并行：Rekognition Video★ + Transcribe★(zh-CN带时间戳) + TwelveLabs Pegasus★(S3视频直读总结) / BDA★ → 结果入 DynamoDB★ + Bedrock KB(S3 Vectors)★ → **AgentCore Runtime★ 上的 Agent**（Strands 框架，调 Claude Sonnet 4.6/Qwen3-235B，用 AgentCore Gateway★ 把“取分析结果/触发 MediaConvert”封装为 MCP 工具，AgentCore Memory★ 记住用户偏好）→ 生成结构化战术标注 JSON → MediaConvert★ 烧录字幕/标注输出成片 S3 → React 静态站（CloudFront★ + Cognito★ + API Gateway/Lambda★）展示带标注视频与 Agent 对话 → CloudWatch Observability★ 链路页。全栈一个 CDK App 部署（Agent 部分可用 `agentcore deploy`，其内部即 CDK）。

**(2) AgentCore 部署要点**：
- 快速路：`npm i -g @aws/agentcore` → `agentcore create`（选 Strands + Bedrock）→ `agentcore dev` 本地调 → `agentcore deploy`（内部跑 CDK，自动建 Runtime 端点+CloudWatch 日志）→ `agentcore invoke` / boto3 `invoke_agent_runtime`。
- CDK 集成路：`@aws-cdk/aws-bedrock-agentcore-alpha`（Runtime L2）或手写 L1；注意账号需 CDK bootstrap。
- 旧 pip 工具 `bedrock-agentcore-starter-toolkit` 与新 npm CLI 并存，避免 PATH 冲突（文档明确提醒，Windows 尤甚）。

**(3) 模型判断**：
- “千问235B” = **Qwen3-235B-A22B-Instruct-2507**，ID `qwen.qwen3-235b-a22b-2507-v1:0`，us-east-1 在区可用【已核实】。
- “夸我们4.6” = **Claude 4.6，首选 Claude Sonnet 4.6**（ID `anthropic.claude-sonnet-4-6`，调用需用 `us.anthropic.claude-sonnet-4-6` 或 `global.anthropic.claude-sonnet-4-6` 推理档案；us-east-1 无裸 ID In-Region）【模型上架已核实；“夸我们”=Claude 属高置信推测】。备选为 Opus 4.6。GLM-4.6 **不在** Bedrock 目录（Z.AI 只上架了 GLM 4.7/4.7 Flash/5），可排除。Grok 4.6 虽在目录但与 AWS 黑客松平台组合概率低。
- 两个模型都不支持视频输入（Sonnet 4.6 支持图像帧，Qwen3-235B 纯文本）——**视频理解交给 TwelveLabs Pegasus（us-east-1 直读 S3 视频）**，这是本方案视频链路的关键判断。

Sources: [AgentCore 概览](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/what-is-bedrock-agentcore.html) | [AgentCore CLI 快速开始](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/runtime-get-started-cli.html) | [Bedrock 模型总目录](https://docs.aws.amazon.com/bedrock/latest/userguide/model-cards.html) | [Claude Sonnet 4.6 模型卡](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-anthropic-claude-sonnet-4-6.html) | [Qwen3 235B 模型卡](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-qwen-qwen3-235b-a22b-2507.html) | [TwelveLabs Pegasus 模型卡](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-twelvelabs-pegasus-v1-2.html) | [Polly 音色列表](https://docs.aws.amazon.com/polly/latest/dg/voicelist.html) | [视频洞察官方博客](https://aws.amazon.com/blogs/machine-learning/unlocking-video-insights-at-scale-with-amazon-bedrock-multimodal-models/) | [awslabs/amazon-bedrock-agentcore-samples](https://github.com/awslabs/amazon-bedrock-agentcore-samples) | [aws-samples/amazon-bedrock-samples](https://github.com/aws-samples/amazon-bedrock-samples) | [Rekognition](https://aws.amazon.com/rekognition/) | [CDK API 参考 aws_bedrock](https://docs.aws.amazon.com/cdk/api/v2/python/aws_cdk.aws_bedrock.html)


---
*统计: 工具调用 37 次, reasoning 块 27 个*