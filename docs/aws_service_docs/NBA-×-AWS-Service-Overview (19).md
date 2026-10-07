---
created: 2026-10-07T15:41:40 (UTC +08:00)
tags: []
source: https://du5imhgxabl0d.cloudfront.net/services
author: 
---

# NBA × AWS Service Overview

> ## Excerpt
> AWS service overview — IaC and cloud-resource reference examples for hackathon participants

---
#### 服务介绍

Amazon API Gateway 是一项完全托管的服务，用于创建、发布、维护和保护任意规模的 API。支持 HTTP API、REST API 和 WebSocket API，可将请求路由到 Lambda、HTTP 后端或其他 AWS 服务，并内建限流、鉴权、监控等能力。

#### 关键点

-   HTTP API（v2）相比 REST API 价格更低、延迟更低、配置更简单；REST API 提供 API Key 用量计划、请求/响应转换等独有功能。
-   API Gateway 通过 Lambda proxy 集成把整个 HTTP 请求打包成 event 传给 Lambda，函数返回 \`{statusCode, headers, body}\` 结构即可。
-   生产环境记得开启 throttling（限流）和 CORS；跨域是前端调用最常见的报错来源。
-   HTTP API 自带 \`$default\` stage 和一个 \`execute-api\` 域名，无需配置自定义域名即可直接访问。

#### 代码片段 / 命令

创建 HTTP API 并集成 Lambda（CLI）

```
# 1. create the HTTP API
aws apigatewayv2 create-api \
  --name nba-demo-api \
  --protocol-type HTTP \
  --target arn:aws:lambda:us-east-1:ACCOUNT_ID:function:nba-demo-hello

# 2. allow API Gateway to invoke the Lambda
aws lambda add-permission \
  --function-name nba-demo-hello \
  --statement-id apigw-invoke \
  --action lambda:InvokeFunction \
  --principal apigateway.amazonaws.com
```

调用（拿到 api-id 后）

```
curl https://<api-id>.execute-api.us-east-1.amazonaws.com/
```

CDK 定义（aws-cdk-lib）

```
import * as apigwv2 from 'aws-cdk-lib/aws-apigatewayv2';
import { HttpLambdaIntegration } from 'aws-cdk-lib/aws-apigatewayv2-integrations';

new apigwv2.HttpApi(this, 'HttpApi', {
  defaultIntegration: new HttpLambdaIntegration('LambdaIntegration', fn),
  corsPreflight: {
    allowOrigins: ['*'],
    allowMethods: [apigwv2.CorsHttpMethod.ANY],
  },
});
```

#### 常见坑

忘记加 \`lambda:InvokeFunction\` 权限：API Gateway 返回 500 / Internal Server Error，本质是没权限调 Lambda。

CORS 没配：浏览器前端直接调会被拦，需要在 API 上配置 \`CorsConfiguration\`（HTTP API 可一键开启）。

把 REST API 和 HTTP API 搞混：两者的 CLI 命令族不同（\`apigateway\` vs \`apigatewayv2\`），跟着一种走别混用。

Lambda proxy 集成下返回值格式不对：必须返回 \`{statusCode, body}\`，直接返回字符串会导致 502。
