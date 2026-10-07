# 现场 AWS 服务适配层

> **黄金实现入口：** `aws/optional_services/service_adapter.py`。
> 本目录文档与 `docs/AWS_FULL_MIGRATION_PLAN.md`、`docs/AWS_SERVICE_PROOF.md`
> 同步维护；任何服务只有在返回资源/job 标识并绑定 `run_id` 后才能计为接入。

这里定义重服务和 AWS 托管能力的统一启动合同。它们都接收同一份 `RunManifest`，不会产生第二个事实源：

```json
{
  "schema": "run_manifest/v1",
  "run_id": "job-...",
  "input_s3_uri": "s3://bucket/raw/job.mp4",
  "input_sha256": "...",
  "config_sha256": "...",
  "code_sha": "...",
  "output_prefix": "s3://bucket/staging/job/"
}
```

适配器的共同约束：

- 输入和输出只走 S3；服务 ARN、状态、输出 SHA 和 `run_id` 写入 CloudWatch/RunBundle。
- Step Functions 是唯一编排入口；适配器不能直接发布 `published/current.json`。
- YOLO/RF-DETR 作为 ECR 镜像 + S3 权重：可由 SageMaker Training/Batch、EKS Job 或 EC2 GPU 运行。AWS 不提供对应模型时不替换模型，只替换运行位置。
- EC2/Spot、EKS、Aurora、MediaLive 等在比赛现场由同一 run 事件启动；任务完成后由 Step Functions/SSM/EventBridge 停止或缩容。
- Transcribe/Polly/MediaConvert/Rekognition/Glue/Athena 都是按 run 创建异步 job，失败只降级对应能力，不阻塞基线视频。

当前三栈已经提供 S3、EventBridge、Lambda、Step Functions、Fargate、DynamoDB、CloudFront、AgentCore、Bedrock、Secrets Manager、SSM、ECR/CodeBuild 和 CloudWatch/X-Ray 的主链。这个目录是现场服务的统一接口边界；部署账号拿到后，把对应 CDK/CloudFormation stack 以 `RunManifest` 作为输入接入即可。

当前适配器覆盖：Transcribe、Polly、MediaConvert、Rekognition、Textract、SNS、
Athena、SageMaker Batch/Endpoint、EC2、EKS、Aurora 和 MediaLive。OpenSearch
不作为默认 RAG 后端，知识检索沿用 Bedrock Knowledge Bases + S3 Vectors。
