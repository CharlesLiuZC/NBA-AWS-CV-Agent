"""AgentCore 栈（硬性要求 #3：AI Agent 部署到 AWS 的 Agent 服务）。

组成：
  1. ECR + CodeBuild：云端构建 aws/agent-runtime 容器（解説员 Agent，bedrock-agentcore SDK 契约）
  2. bedrock-agentcore Runtime（L2）：HTTP 协议容器运行时，MODEL_PROVIDER=bedrock
  3. bedrock-agentcore Memory：会话记忆（Managed 策略）
  4. bedrock-agentcore Gateway：托管 MCP 端点 + 4 个 Lambda 工具目标
     （query_events / replay_moment / official_metric / similar_plays，
       与 agent/commentator/tools/* 同名同参——AgentCore Gateway 平移设计）
  5. Secrets Manager：ZHIPU_API_KEY（GLM 兜底通道；运行时按需读取，严禁入库）
  6. SSM：/nbaws/agent/runtime_arn（供 BackendStack 的 chat Lambda 解耦消费）
"""
import os
from aws_cdk import (
    CfnOutput,
    Duration,
    Stack,
    RemovalPolicy,
    aws_bedrockagentcore as agentcore,
    aws_lambda as lambda_,
    aws_secretsmanager as secretsmanager,
    aws_ssm as ssm,
)
from constructs import Construct

from .infra import IMAGE_SOURCE_ECR, ecr_codebuild_image, image_tag
from .roles import make_agentcore_role

AGENT_RUNTIME_DIR = os.path.normpath(
    os.path.join(os.path.dirname(__file__), "..", "..", "agent-runtime")
)
TOOL_LAMBDAS_DIR = os.path.normpath(
    os.path.join(os.path.dirname(__file__), "..", "..", "tool-lambdas")
)

RUNTIME_NAME = "nbaws_commentator"

# 与 agent/commentator/tools/* 同 schema（MCP 工具 JSON Schema）
TOOL_SCHEMAS = {
    "query_events": {
        "name": "query_events",
        "description": "查询比赛事件总线：按时间窗/类型过滤 CV 事件（投篮/传球/防守变化等）",
        "inputSchema": {
            "type": "object",
            "properties": {
                "t0": {"type": "number", "description": "起始秒"},
                "t1": {"type": "number", "description": "结束秒"},
                "kind": {"type": "string", "description": "事件类型过滤，如 shot/pass/screen"},
            },
        },
    },
    "replay_moment": {
        "name": "replay_moment",
        "description": "取某时刻的回放上下文：画面帧描述、场上球员、比分",
        "inputSchema": {
            "type": "object",
            "properties": {"t": {"type": "number", "description": "时刻（秒）"}},
            "required": ["t"],
        },
    },
    "official_metric": {
        "name": "official_metric",
        "description": "查询官方深度赛场指标：xFG%(预期命中率)/Gravity(引力)/Leverage(关键度)",
        "inputSchema": {
            "type": "object",
            "properties": {
                "metric": {"type": "string", "enum": ["xFG", "gravity", "leverage"]},
                "player": {"type": "string", "description": "球员名或球衣号"},
            },
            "required": ["metric"],
        },
    },
    "similar_plays": {
        "name": "similar_plays",
        "description": "检索历史相似回合（知识库 RAG；背景参考非本场事实）",
        "inputSchema": {
            "type": "object",
            "properties": {
                "desc": {"type": "string", "description": "回合描述"},
                "k": {"type": "number", "description": "返回条数", "default": 3},
            },
            "required": ["desc"],
        },
    },
    "repo_cognition": {
        "name": "repo_cognition",
        "description": "检索仓库认知索引(AOCI)：模块职责/强关系/接口/非显然约束——回答本系统架构类问题",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "关键词(空格分隔多词,如 state_builder 唯一 writer)"},
                "max_results": {"type": "number", "description": "最多返回条数", "default": 8},
            },
            "required": ["query"],
        },
    },
}


_TYPE_ENUM = None


def _typed(node):
    """把 schema dict 里的 "type":"object" 递归换成 SchemaDefinitionType 枚举（jsii 要求）。"""
    global _TYPE_ENUM
    if _TYPE_ENUM is None:
        _TYPE_ENUM = {
            "string": agentcore.SchemaDefinitionType.STRING,
            "number": agentcore.SchemaDefinitionType.NUMBER,
            "object": agentcore.SchemaDefinitionType.OBJECT,
            "array": agentcore.SchemaDefinitionType.ARRAY,
            "boolean": agentcore.SchemaDefinitionType.BOOLEAN,
            "integer": agentcore.SchemaDefinitionType.INTEGER,
        }
    if isinstance(node, dict):
        out = {}
        for k, v in node.items():
            if k == "type" and isinstance(v, str):
                out[k] = _TYPE_ENUM[v]
            else:
                out[k] = _typed(v)
        return out
    if isinstance(node, list):
        return [_typed(x) for x in node]
    return node


class AgentStack(Stack):
    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        site_bucket,
        enable_image_builds: bool = False,
        image_source: str = IMAGE_SOURCE_ECR,
        **kwargs,
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)

        # ① GLM 兜底密钥（真实值由用户在控制台/CLI put-secret-value 注入，严禁入库）
        glm_secret = secretsmanager.Secret(
            self,
            "GlmKey",
            secret_name="nbaws/glm",
            generate_secret_string=secretsmanager.SecretStringGenerator(
                secret_string_template="{}",
                generate_string_key="ZHIPU_API_KEY",
                exclude_punctuation=True,
                include_space=False,
            ),
            removal_policy=RemovalPolicy.RETAIN,
        )

        # ② 镜像源（默认 ecr：本地构建推送 + from_lookup 静态引用；codebuild=云端构建）
        repo, image_build = ecr_codebuild_image(
            self,
            "AgentImage",
            docker_dir=AGENT_RUNTIME_DIR,
            repo_name="nbaws-commentator",
            arm=True,
            enable_build=enable_image_builds,
            image_source=image_source,
        )

        # ③ AgentCore 执行角色（官方策略 + 密钥/标注总线读）
        role = make_agentcore_role(
            self,
            "AgentRole",
            secret_arns=[glm_secret.secret_arn],
            s3_bucket_arns=[site_bucket.bucket_arn],
            ecr_repository_arns=[repo.repository_arn],
        )

        # ④ AgentCore Memory（会话记忆；策略用 Managed 语义提取）
        memory = agentcore.Memory(
            self,
            "CommentatorMemory",
            memory_name="nbaws_commentator_mem",
            expiration_duration=Duration.days(90),
            execution_role=role,
            description="解说员会话记忆（比赛日跨会话语境）",
        )

        # ⑤ AgentCore Runtime（L2；容器走 ECR，协议 HTTP，公网出口）
        runtime = agentcore.Runtime(
            self,
            "CommentatorRuntime",
            runtime_name=RUNTIME_NAME,
            agent_runtime_artifact=agentcore.AgentRuntimeArtifact.from_ecr_repository(
                repo, image_tag()
            ),
            execution_role=role,
            network_configuration=agentcore.RuntimeNetworkConfiguration.using_public_network(),
            protocol_configuration=agentcore.ProtocolType.HTTP,
            description="Broadcast Code 12 解说员 Agent（Strands + Bedrock）",
            environment_variables={
                "MODEL_PROVIDER": "bedrock",
                "AWS_DEFAULT_REGION": self.region,
                "BEDROCK_REGION": self.region,
                "BEDROCK_MODEL_ID": os.environ.get(
                    "NBAWS_BEDROCK_MODEL_ID", "global.anthropic.claude-sonnet-4-6"
                ),
                "EVENT_BUS_BUCKET": site_bucket.bucket_name,
                "EVENT_BUS_PREFIX": "bus/default",
                "GLM_SECRET_ARN": glm_secret.secret_arn,
                "MEMORY_COMMENTATOR_ID": memory.memory_id,
                "BEDROCK_GUARDRAIL_ID": os.environ.get("NBAWS_BEDROCK_GUARDRAIL_ID", ""),
                "BEDROCK_GUARDRAIL_VERSION": os.environ.get("NBAWS_BEDROCK_GUARDRAIL_VERSION", ""),
                "LOG_SCHEMA": "nbaws.v1",
            },
        )
        if image_build is not None:
            runtime.node.add_dependency(image_build)

        # ⑥ Gateway：托管 MCP 端点 + 4 个 Lambda 工具
        gateway = agentcore.Gateway(
            self,
            "ToolGateway",
            gateway_name="nbaws-tool-gateway",
            description="解说员工具网关：事件查询/回放/官方指标/相似回合",
        )
        for tool_name, schema in TOOL_SCHEMAS.items():
            fn = lambda_.Function(
                self,
                f"{tool_name}Fn",
                runtime=lambda_.Runtime.PYTHON_3_12,
                handler=f"{tool_name}.handler",
                timeout=Duration.seconds(30),
                tracing=lambda_.Tracing.ACTIVE,
                code=lambda_.Code.from_asset(TOOL_LAMBDAS_DIR),
                environment={
                    "EVENT_BUS_BUCKET": site_bucket.bucket_name,
                    "EVENT_BUS_PREFIX": "bus/default",
                },
            )
            site_bucket.grant_read(fn)
            gateway.add_lambda_target(
                f"{tool_name}Target",
                lambda_function=fn,
                gateway_target_name=tool_name.replace("_", "-"),
                description=schema["description"],
                tool_schema=agentcore.ToolSchema.from_inline([_typed(schema)]),
            )

        # ⑦ SSM 解耦：BackendStack 的 chat Lambda 运行时读取
        ssm.StringParameter(
            self,
            "RuntimeArnParam",
            parameter_name="/nbaws/agent/runtime_arn",
            string_value=runtime.agent_runtime_arn,
        )

        CfnOutput(self, "AgentRuntimeArn", value=runtime.agent_runtime_arn)
        CfnOutput(self, "AgentRuntimeId", value=runtime.agent_runtime_id)
        CfnOutput(self, "GatewayEndpoint", value=gateway.gateway_url,
                  description="AgentCore Gateway MCP 端点")
        CfnOutput(self, "MemoryId", value=memory.memory_id)
