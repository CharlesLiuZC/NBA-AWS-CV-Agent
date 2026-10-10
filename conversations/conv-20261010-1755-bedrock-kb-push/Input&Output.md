# conv-20261010-1755-bedrock-kb-push

## 会话目标
用户问：AWS 账户里没有 Bedrock Knowledge Base 吗？篮球知识库/向量库是否可以全部推到 Bedrock KB。

## 背景与约束
- 时间 2026-10-10 17:5x，今天 20:00 北京 = Submit entry 最后提交截止
- 账户 489230204058（nba profile 链式 SSO），us-east-1 唯一区域裁定
- 黄金文件目标架构（AWS_FULL_MIGRATION_PLAN.md L85）已含「Bedrock Knowledge Base / S3 Vectors (知识库检索)」
- 知识库资产：knowledge_base/ corpus.jsonl 6837 docs / 根 vectors.npy 85,730 chunks(bge-m3, 1024d) / aws_kb/(AWS文档KB, 14660 chunks)

## 探测结论（只读）
1. `aws bedrock-agent list-knowledge-bases` (us-east-1) → **空**，账户里目前没有任何 KB
2. ParticipantRole = PowerUserAccess + inline ParticipantGuardrails（仅区域限制 us-east-1 + 全局管理类 Deny，**无 bedrock 拒绝**；bedrock:InvokeModel 明确豁免区域限制）；PermissionsBoundary=null
3. titan-embed-text-v2 等 embedding 模型在 us-east-1 available；`aws s3vectors` CLI 支持
4. S3 现有桶：cdk assets / nba-hackathon-489230204058-team41 / frontend site bucket

## 决策与计划
- 用户提议=推进令：把篮球 KB 推上 Bedrock KB（additive，不碰冻结主链）
- 路线：corpus.jsonl → 6837 个 .md 上传 team 桶 kb-corpus/ 前缀 → S3 Vectors 桶+索引(1024d cosine) → Bedrock KB(Titan v2) + S3 data source → ingestion job → retrieve 实测
- 风险点：iam:CreateRole 可能被 PowerUserAccess 拒（KB 服务角色）；实测为准
- 黄金文件纪律：建成后同步更新 AWS_SERVICE_PROOF.md + service_adapter.py（目标态/wired/runtime proof 三态严格区分）
- 20:00 截止前：若 sync 未完，proof 文档如实写「KB created, ingestion running」

## 逐轮记录
### R1
- 用户：AWS 账户中没有 Bedrock Knowledge Base吗？我们篮球的知识库、向量库可以全部推到Bedrock Knowledge里面
- 助手：核实无 KB（list-knowledge-bases 空）+ 权限/模型/CLI 三项可行性全绿，开始推进推送

### R2
- 用户（插话）：只调用sonnet4.6和Qwen3-VL就行
- 助手：确认=账号 BedrockModelAllowlist 白名单即这两模型（ParticipantRole+WorkloadRole 同款 inline Deny+NotResource）。**原生 Bedrock KB 因此走不通**——KB 托管 ingestion 必须调 Titan/Cohere embedding，被 explicit deny（实测 InvokeModel titan-embed-text-v2 被拒）
- 改走黄金文件目标架构另一半：**S3 Vectors**
  - 建桶 `nba-basketball-kb-489230204058` + 索引 `basketball-corpus-v1`(1024d cosine)
  - knowledge_base 根向量库实测 (85730,1024) float32 = bge-m3 本地预计算；chunks.jsonl 85,730 行(doc/title/text)与之一一对应
  - 172 批×500 条、6 线程上传：DONE 79,000/85,730，14 批失败（一半 ValidationException=metadata 默认 filterable ≤2048B 超限，一半 RequestTimeout 瞬时）
  - 修复：TEXT_CAP 6000→400 字符（全文走 chunks.jsonl[line] 指针），repair 模式 list_vectors 对账后只补缺失 ~7,000 条（后台跑）
  - 全文底座：chunks.jsonl(82.6MB)+corpus_stats.json 已上 `s3://nba-hackathon-489230204058-team41/kb/`
  - adapter 新增 `put_kb_vectors`/`query_kb_vectors`（aws/optional_services/service_adapter.py，含 allowlist 阻塞注释）；import+py_compile 全绿；顺带修复编辑中误伤的 scale_eks_nodegroup maxSize
- AgentCore 侧接线点已确认：`aws/agent-runtime/commentator/tools/similar_plays.py` 的 `settings.KB_API_URL` 钩子（当前退化=字符重叠本地版）


### R3 收官
- 索引满员 85,730/85,730（首轮 14 批失败=metadata filterable≤2048B 超限+RequestTimeout；repair 轮 list_vectors 对账证实零缺失）
- 检索实测（bge-m3 本地 embed + query_vectors）：
  - 中文「火箭队对阵独行侠的比赛中防守策略是什么」→ #1/#2/#4 虎扑「30天30队·火箭：乌度卡的控制欲」+ #3 直播吧火独交锋 = 命中质量高
  - 「申京 策应 传球」#1=申京 wiki；"pick and roll defense coverage" #1=Pick and roll 词条
  - 热延迟 450-750ms；query_vectors 响应无 distance 字段（只有 key+metadata，排序有效）
- 交付：knowledge_base/scripts/s3vectors_kb.py（upload/repair/query）；service_adapter.py 增 query_kb_vectors/put_kb_vectors（含 allowlist 阻塞注释）
- 文档同步：AWS_SERVICE_PROOF.md（S3 Vectors runtime proof ✅ 行 + Bedrock KB BLOCKED 行 + 裁定节改写）；AWS_FULL_MIGRATION_PLAN.md #26 实况标注；Handoff §65；REPORT_BOARD 报告行
- commit 299ae6c0a + push
- 坑：heredoc 路径含 & 必须加引号（本次被劈成两条命令，R3 首写丢失）
- 待办（决赛今晚，用户点头后）：similar_plays.py KB_API_URL 接线（bge-m3 查询侧 embedding 服务：Lambda ONNX 或 Hermes 中转）
