---
created: 2026-10-07T15:41:37 (UTC +08:00)
tags: []
source: https://du5imhgxabl0d.cloudfront.net/services
author: 
---

# NBA × AWS Service Overview

> ## Excerpt
> AWS service overview — IaC and cloud-resource reference examples for hackathon participants

---
#### 服务介绍

AWS Lambda 是一种无服务器计算服务，无需预置或管理服务器即可运行代码，按实际消耗的计算时间计费。可由 API Gateway、S3、DynamoDB Streams、EventBridge、SQS 等事件源触发，自动扩缩容。

#### 关键点

-   每个 Lambda 都需要一个 IAM 执行角色（Execution Role），至少要能写 CloudWatch Logs（\`AWSLambdaBasicExecutionRole\`），访问其他 AWS 服务（如 DynamoDB）需要额外挂策略。
-   代码以 zip 包或容器镜像形式上传；Python/Node 场景用 zip 最简单，依赖多的场景考虑 Lambda Layer 或容器镜像。
-   冷启动：函数长时间未被调用后的首次调用会因初始化而更慢，是无服务器函数的正常现象。
-   本地测试可以用 \`sam local invoke\` 或直接用 \`aws lambda invoke\` 打真实环境，二者互补：前者快、后者真实。

#### 代码片段 / 命令

最小函数代码 handler.py

```
def handler(event, context):
    name = event.get("name", "NBA")
    return {"statusCode": 200, "body": f"Hello, {name}!"}
```

打包 + 创建执行角色 + 部署（CLI）

```
zip function.zip handler.py

aws iam create-role \
  --role-name nba-demo-lambda-role \
  --assume-role-policy-document '{
    "Version": "2012-10-17",
    "Statement": [{
      "Effect": "Allow",
      "Principal": {"Service": "lambda.amazonaws.com"},
      "Action": "sts:AssumeRole"
    }]
  }'

aws iam attach-role-policy \
  --role-name nba-demo-lambda-role \
  --policy-arn arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole

aws lambda create-function \
  --function-name nba-demo-hello \
  --runtime python3.12 \
  --handler handler.handler \
  --zip-file fileb://function.zip \
  --role arn:aws:iam::ACCOUNT_ID:role/nba-demo-lambda-role
```

调用 + 看日志

```
aws lambda invoke \
  --function-name nba-demo-hello \
  --payload '{"name": "Lakers"}' \
  --cli-binary-format raw-in-base64-out \
  response.json && cat response.json

aws logs tail /aws/lambda/nba-demo-hello --follow
```

CDK 定义（aws-cdk-lib）

```
import * as lambda from 'aws-cdk-lib/aws-lambda';

new lambda.Function(this, 'HelloFn', {
  runtime: lambda.Runtime.PYTHON_3_12,
  handler: 'handler.handler',
  code: lambda.Code.fromAsset('lambda'),
  tracing: lambda.Tracing.ACTIVE,
});
```

#### 常见坑

IAM Role 刚创建就用来建函数：角色的信任关系全球生效需要几秒传播延迟，遇到 \`InvalidParameterValueException\` 稍等重试即可。

\`--cli-binary-format raw-in-base64-out\` 漏写：AWS CLI v2 默认要求 payload 是 base64，本地测试经常因为这个报错。

handler 路径写错：格式是 \`文件名.函数名\`（如 \`handler.handler\`），文件名和 zip 内路径要对应，不含 \`.py\` 后缀。

函数报错但看不到日志：确认执行角色挂了 \`AWSLambdaBasicExecutionRole\`，否则函数没有权限写 CloudWatch Logs。
