"""AgentCore 执行角色构建器（对齐官方 agentcore-samples/infra_utils/agentcore_role.py，补我们的业务权限）。"""
from aws_cdk import (
    Stack,
    aws_iam as iam,
)
from constructs import Construct


def make_agentcore_role(
    scope: Construct,
    construct_id: str,
    secret_arns=None,
    s3_bucket_arns=None,
    ecr_repository_arns=None,
) -> iam.Role:
    region = Stack.of(scope).region
    account = Stack.of(scope).account
    statements = [
        iam.PolicyStatement(
            sid="ECRImageAccess",
            actions=[
                "ecr:BatchGetImage",
                "ecr:GetDownloadUrlForLayer",
                "ecr:BatchCheckLayerAvailability",
            ],
            resources=list(ecr_repository_arns or [f"arn:aws:ecr:{region}:{account}:repository/*"]),
        ),
        iam.PolicyStatement(
            sid="ECRTokenAccess",
            actions=["ecr:GetAuthorizationToken"],
            resources=["*"],
        ),
        iam.PolicyStatement(
            actions=[
                "logs:DescribeLogStreams",
                "logs:CreateLogGroup",
                "logs:DescribeLogGroups",
                "logs:CreateLogStream",
                "logs:PutLogEvents",
            ],
            resources=[f"arn:aws:logs:{region}:{account}:log-group:/aws/bedrock-agentcore/runtimes/*"],
        ),
        iam.PolicyStatement(
            actions=[
                "xray:PutTraceSegments",
                "xray:PutTelemetryRecords",
                "xray:GetSamplingRules",
                "xray:GetSamplingTargets",
            ],
            resources=["*"],
        ),
        iam.PolicyStatement(
            actions=["cloudwatch:PutMetricData"],
            resources=["*"],
            conditions={"StringEquals": {"cloudwatch:namespace": "bedrock-agentcore"}},
        ),
        iam.PolicyStatement(
            sid="GetAgentAccessToken",
            actions=[
                "bedrock-agentcore:GetWorkloadAccessToken",
                "bedrock-agentcore:GetWorkloadAccessTokenForJWT",
                "bedrock-agentcore:GetWorkloadAccessTokenForUserId",
            ],
            resources=[
                f"arn:aws:bedrock-agentcore:{region}:{account}:workload-identity-directory/default",
                f"arn:aws:bedrock-agentcore:{region}:{account}:workload-identity-directory/default/workload-identity/*",
            ],
        ),
        iam.PolicyStatement(
            sid="BedrockModelInvocation",
            actions=[
                "bedrock:InvokeModel",
                "bedrock:InvokeModelWithResponseStream",
                # Nova Sonic 双向流语音（voice/bridge.py 比赛日协议）需要独立 action
                "bedrock:InvokeModelWithBidirectionalStream",
            ],
            resources=["*"],  # 比赛提供的两个模型（千问235B 等）+ Claude；按账号实际开通收敛
        ),
        iam.PolicyStatement(
            sid="PollyVoiceFallback",
            # 解说语音三级降级链②：Nova Sonic 不可用时的 Polly 兜底（Zhiyu）。
            # SynthesizeSpeech 不支持资源级授权（必须 *）。
            actions=["polly:SynthesizeSpeech"],
            resources=["*"],
        ),
    ]
    if secret_arns:
        statements.append(
            iam.PolicyStatement(
                sid="SecretsRead",
                actions=["secretsmanager:GetSecretValue", "secretsmanager:DescribeSecret"],
                resources=list(secret_arns),
            )
        )
    if s3_bucket_arns:
        statements.extend(
            [
                iam.PolicyStatement(
                    sid="AnnotationBusList",
                    actions=["s3:ListBucket"],
                    resources=list(s3_bucket_arns),
                    conditions={"StringLike": {"s3:prefix": ["bus/default/*"]}},
                ),
                iam.PolicyStatement(
                    sid="AnnotationBusRead",
                    actions=["s3:GetObject"],
                    resources=[f"{a}/bus/default/*" for a in s3_bucket_arns],
                ),
            ]
        )
    return iam.Role(
        scope,
        construct_id,
        assumed_by=iam.ServicePrincipal("bedrock-agentcore.amazonaws.com"),
        inline_policies={"AgentCorePolicy": iam.PolicyDocument(statements=statements)},
    )
