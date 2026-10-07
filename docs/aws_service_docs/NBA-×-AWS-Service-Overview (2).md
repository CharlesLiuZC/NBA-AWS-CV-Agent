---
created: 2026-10-07T15:40:29 (UTC +08:00)
tags: []
source: https://du5imhgxabl0d.cloudfront.net/services
author: 
---

# NBA × AWS Service Overview

> ## Excerpt
> AWS service overview — IaC and cloud-resource reference examples for hackathon participants

---
#### 服务介绍

Amazon Bedrock AgentCore 是一套用于部署和运维 AI Agent 的托管服务，提供安全隔离的 Runtime、工具接入的 Gateway、跨会话的 Memory、Code Interpreter 与 Browser 等能力，支持任意框架与基础模型，无需自行搭建和管理 Agent 基础设施。

#### 关键点

-   最小可用路径是先直接调用 Bedrock Converse API 跑通模型，再逐步升级到 AgentCore Harness（托管运行时）+ Gateway（工具/MCP 接入）。
-   AgentCore 的执行角色（\`executionRoleArn\`）和当前登录身份是两个不同的权限主体：直接调 Bedrock 用登录身份的权限，Harness 内部调模型用执行角色的权限，两边都要给 \`bedrock:InvokeModel\`。
-   Gateway 可以把已有的 Lambda 函数、MCP Server 包装成 Agent 可调用的工具（Tool），不用为每个工具重新写一套 Agent 框架代码。
-   AgentCore Memory 提供跨会话的记忆存储，区别于单次对话的上下文窗口，适合『记住这个球队的战术偏好』之类的长期状态。

#### 代码片段 / 命令

第一步：直接调用 Bedrock，先验证模型能通

```
import boto3

client = boto3.client("bedrock-runtime", region_name="us-east-1")

response = client.converse(
    modelId="global.anthropic.claude-sonnet-4-6",
    messages=[{"role": "user", "content": [{"text": "用三句话分析这次投篮。"}]}],
    inferenceConfig={"maxTokens": 512, "temperature": 0.2},
)
print(response["output"]["message"]["content"][0]["text"])
```

第二步：AgentCore 执行角色信任策略

```
{
  "Version": "2012-10-17",
  "Statement": [{
    "Effect": "Allow",
    "Principal": {"Service": "bedrock-agentcore.amazonaws.com"},
    "Action": "sts:AssumeRole"
  }]
}
```

第三步：创建 Harness 并指定模型

```
harness = control.create_harness(
    harnessName="nba_demo_harness",
    executionRoleArn=execution_role_arn,
    model={"bedrockModelConfig": {"modelId": model_id}},
)
```

CDK 定义（执行角色，aws-cdk-lib）

```
import * as iam from 'aws-cdk-lib/aws-iam';

const executionRole = new iam.Role(this, 'AgentCoreRole', {
  assumedBy: new iam.ServicePrincipal('bedrock-agentcore.amazonaws.com'),
});
executionRole.addToPolicy(new iam.PolicyStatement({
  actions: ['bedrock:InvokeModel', 'bedrock:InvokeModelWithResponseStream'],
  resources: ['*'],
}));
```

#### 常见坑

模型 ID 写错：Bedrock 模型 ID 格式严格，例如全球推理档位需要 \`global.\` 前缀，用错会报 \`The provided model identifier is invalid\`，照着官方文档抄，不要自己拼。

Harness 状态显示 \`READY\` 但调用返回 \`AccessDenied\`：先检查 \`executionRoleArn\` 是否有 \`bedrock:InvokeModel\`，而不是检查当前登录用户的权限。

有 deny-outside-region 策略却忘了排除 Bedrock 推理动作：Claude 走 Global inference profile，跨区域策略会误伤模型调用。

Gateway Tool 调用不稳定：如果工具依赖外部服务（如第三方 MCP），先单独测试模型本身是否正常，把『模型问题』和『外部工具问题』分开排查。
