# 2026-10-07 附件方案与仓库融合评审

## 用户输入

先派GPT5.6 Luna MAX扫描Github仓库最新进展：[https://github.com/CharlesLiuZC/NBA-AWS-CV-Agent](https://github.com/CharlesLiuZC/NBA-AWS-CV-Agent)
然后，基于我们目前仓库的情况，以及附件3~5图片给出的一个架构建议，还有附件中的两个markdown文件给出的建议，以及HTML的一个网站的一个建议，请你分析一下这几个建议是否合理。如果合理的话，就采纳。或者如果你有更好的想法，你也可以提出来，然后去执行

## 关键动作摘要

- 派发 GPT-5.6 Luna MAX 只读扫描 GitHub 最新提交、分支、CI 与架构状态。
- 读取仓库 AGENTS.md、WorldState/冠军方案、附件两份 Markdown 与聊天 HTML；用 view_image 检查三张架构图。
- 新增 `docs/architecture/2026-10-07-附件方案与当前仓库融合评审.md`。
- 新增高斯空间控制纯派生初稿 `world_model/gaussian_control.py` 与测试；并加强 published tactical-board tool 的 StateRef、时间和身份门。
- 运行 targeted pytest：13 passed, 1 skipped；运行 Python 编译检查与 git diff --check。

## 当前结论

采纳检测—空间—语义三层、高斯场作为自研 derived score、WindowRace、证据门、CloudFront/S3 交付和关键回合 3D 增强；JEV/APUS 外部依赖、未经校准概率、全场连续 3D 和 AWS 服务数量承诺暂缓。GitHub 最新远端与本地 HEAD 为 `faddcfdf82d4b01dc1d4185c054a4263d24deb56`；CI API 403，不能宣称 CI 通过。

## 2026-10-08 AWS 架构升级黄金文件

### 用户输入摘要
用户要求将 docs/AWS_FULL_MIGRATION_PLAN.md、docs/AWS_SERVICE_PROOF.md、aws/optional_services/service_adapter.py 提升为黄金文件，优先执行架构升级并推送 GitHub；要求所有 Agent、对话和 collaboration 任务必读，并要求审查 GLM5.3 关于新增 AWS 服务的建议。

### 关键动作摘要
- 在 AGENTS.md 与 CONTEXT.md 写入 AWS 黄金文件强制阅读、状态层级和三文件同步规则。
- 为迁移方案与服务证据矩阵加入 GOLDEN/CANONICAL 元数据，明确设计、adapter wired 与 runtime proof 的边界。
- 采纳 Rekognition、Polly、MediaConvert、Transcribe，并追加 Textract、SNS、SageMaker Runtime Endpoint、EKS 的统一 RunManifest 适配入口；保留 SQS/DLQ、Secrets Manager、CloudWatch/X-Ray 主链。
- 暂不新增 OpenSearch Serverless，知识检索沿用 Bedrock Knowledge Bases + S3 Vectors，避免重复控制面。
- 新增 aws/tests/test_optional_services.py，离线验证 Textract、SNS、SageMaker Endpoint、EKS 合同。
- 本地验证：AWS unittest 13/13；pytest 116 passed, 32 skipped；尚未推送本轮修改。
