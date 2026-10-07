---
created: 2026-10-07T15:40:43 (UTC +08:00)
tags: []
source: https://du5imhgxabl0d.cloudfront.net/services
author: 
---

# NBA × AWS Service Overview

> ## Excerpt
> AWS service overview — IaC and cloud-resource reference examples for hackathon participants

---
#### 服务介绍

Amazon SageMaker AI 是一项完全托管的机器学习服务，覆盖数据准备、模型训练、调优、部署与托管推理的全流程。提供 Studio、Training Job、实时/Serverless 推理端点、Pipelines、Feature Store、Model Registry 等组件。

#### 关键点

-   SageMaker 是一整套 ML 平台：Studio（IDE）、Training Job（跑训练）、Endpoint（托管推理）、Pipelines（ML 工作流）、Feature Store、Model Registry。
-   典型流程是用 Training Job 训练模型，再将训练好的模型部署为推理端点（Endpoint）对外提供调用。
-   Serverless Inference 端点按调用付费并可自动缩容到零，无需预置和管理常驻实例，适用于间歇或不可预测的流量。
-   SageMaker 提供内置算法（如 XGBoost），可直接用于结构化数据的分类与回归，无需自行实现训练代码。

#### 代码片段 / 命令

用内置 XGBoost 算法起一个 Training Job（Python SDK）

```
import sagemaker
from sagemaker.xgboost import XGBoost

est = XGBoost(
    entry_point="train.py",
    framework_version="1.7-1",
    instance_type="ml.m5.large",
    instance_count=1,
    role=sagemaker.get_execution_role(),
    hyperparameters={"num_round": 100, "max_depth": 5},
)
est.fit({"train": "s3://nba-demo/train/"})
```

部署为 Serverless 推理端点

```
from sagemaker.serverless import ServerlessInferenceConfig

predictor = est.deploy(
    serverless_inference_config=ServerlessInferenceConfig(
        memory_size_in_mb=2048, max_concurrency=5
    )
)
print(predictor.predict(sample_features))
```

CDK 定义（推理端点，aws-cdk-lib）

```
import * as sagemaker from 'aws-cdk-lib/aws-sagemaker';

const model = new sagemaker.CfnModel(this, 'Model', {
  executionRoleArn: role.roleArn,
  primaryContainer: { image: xgboostImageUri, modelDataUrl: modelS3Uri },
});
const epc = new sagemaker.CfnEndpointConfig(this, 'Epc', {
  productionVariants: [{
    modelName: model.attrModelName,
    variantName: 'AllTraffic',
    serverlessConfig: { maxConcurrency: 5, memorySizeInMb: 2048 },
  }],
});
new sagemaker.CfnEndpoint(this, 'Endpoint', {
  endpointConfigName: epc.attrEndpointConfigName,
});
```

#### 常见坑

执行角色缺 S3 权限：Training Job 读不到训练数据 / 写不了模型产物，先确认 role 能访问对应 bucket。

实例类型与工作负载不匹配：训练实例类型（含是否使用 GPU）应根据算法与数据规模选择，GPU 实例主要面向深度学习等并行计算负载。

常驻推理端点（实时 Endpoint）按运行时长计费，只要存在就持续产生费用；不再使用时通过 \`delete\_endpoint()\` 删除。

SageMaker 面向自定义模型的训练与部署；若仅需调用现成的基础模型进行文本生成，可使用 Amazon Bedrock。
