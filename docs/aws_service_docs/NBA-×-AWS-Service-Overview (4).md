---
created: 2026-10-07T15:40:38 (UTC +08:00)
tags: []
source: https://du5imhgxabl0d.cloudfront.net/services
author: 
---

# NBA × AWS Service Overview

> ## Excerpt
> AWS service overview — IaC and cloud-resource reference examples for hackathon participants

---
#### 服务介绍

Amazon Bedrock Guardrails 提供可配置的安全防护，为生成式 AI 应用统一实施内容过滤、拒答话题、敏感信息（PII）屏蔽、单词过滤和提示词攻击检测，可作用于模型输入与输出，并跨不同基础模型复用。

#### 关键点

-   Guardrail 可以配置：有害内容过滤（暴力/仇恨等分级）、拒答话题（denied topics）、敏感信息处理（PII 屏蔽/脱敏）、单词过滤、prompt attack 检测。
-   配好后在调用 Bedrock 时带上 \`guardrailIdentifier\` + \`guardrailVersion\` 即可生效，输入和输出都会被检查。
-   被拦截时模型返回预设的兜底文案（blockedMessaging），而不是原始内容。
-   Guardrails 提供敏感信息（PII）过滤和提示词注入（prompt injection）防护等策略，可对模型输入与输出进行内容管控。

#### 代码片段 / 命令

调用时挂上 Guardrail（Converse API）

```
import boto3

client = boto3.client("bedrock-runtime", region_name="us-east-1")

resp = client.converse(
    modelId="global.anthropic.claude-sonnet-4-6",
    messages=[{"role": "user", "content": [{"text": "分析这名球员"}]}],
    guardrailConfig={
        "guardrailIdentifier": "gr-abc123",
        "guardrailVersion": "1",
    },
)
print(resp["output"]["message"]["content"][0]["text"])
```

CDK 定义（aws-cdk-lib L1）

```
import * as bedrock from 'aws-cdk-lib/aws-bedrock';

new bedrock.CfnGuardrail(this, 'Guardrail', {
  name: 'nba-guardrail',
  blockedInputMessaging: '抱歉，无法处理该请求。',
  blockedOutputsMessaging: '抱歉，无法给出该回答。',
  contentPolicyConfig: {
    filtersConfig: [
      { type: 'HATE', inputStrength: 'HIGH', outputStrength: 'HIGH' },
      { type: 'PROMPT_ATTACK', inputStrength: 'HIGH', outputStrength: 'NONE' },
    ],
  },
  sensitiveInformationPolicyConfig: {
    piiEntitiesConfig: [{ type: 'EMAIL', action: 'ANONYMIZE' }],
  },
});
```

#### 常见坑

创建了 Guardrail 但调用时没带 \`guardrailConfig\`：护栏不会自动生效，必须显式挂到每次调用上。

用了 DRAFT 版本没发布：生产调用要指定已发布的 version 号，不要一直用 DRAFT。

护栏配得过严：把正常的篮球分析内容也拦了，配置后要用真实 prompt 测一轮再上线。

Guardrail 可通过 API、CDK 或 CloudFormation 以代码方式定义和版本化管理，不必仅在控制台手动配置。
