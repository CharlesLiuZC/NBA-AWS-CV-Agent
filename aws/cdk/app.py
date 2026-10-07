"""NBA×AWS Broadcast Code 12 · CDK 入口。

一个 CDK app 三栈（cdk deploy NbawsBackend NbawsFrontend NbawsAgent 全家一次成型）：
  BackendStack   → API Gateway + Lambda×4 + DynamoDB + Step Functions + ECS Fargate 渲染 + EventBridge
  FrontendStack  → S3 站点桶 + CloudFront（/api/* 反代 API GW；提交给评委的 URL）
  AgentStack     → ECR+CodeBuild 云端构建 → Bedrock AgentCore Runtime + Memory + Gateway(MCP 工具)
"""
import os
import re

import aws_cdk as cdk

from nbaws.backend_stack import BackendStack
from nbaws.frontend_stack import FrontendStack
from nbaws.agent_stack import AgentStack
from nbaws.infra import IMAGE_SOURCE_CODEBUILD, resolve_image_source

DEFAULT_REGION = "us-east-1"


def _target_environment() -> cdk.Environment:
    """Resolve an explicit target so synth never inherits an unrelated profile."""
    account = os.environ.get("NBAWS_AWS_ACCOUNT") or os.environ.get("CDK_DEFAULT_ACCOUNT")
    region = (
        os.environ.get("NBAWS_AWS_REGION")
        or os.environ.get("CDK_DEFAULT_REGION")
        or DEFAULT_REGION
    )
    if not account or not re.fullmatch(r"\d{12}", account):
        raise ValueError(
            "Set NBAWS_AWS_ACCOUNT to the reviewed 12-digit target account before synth."
        )
    if not re.fullmatch(r"[a-z]{2}(?:-gov)?-[a-z]+-\d", region):
        raise ValueError(f"Invalid NBAWS_AWS_REGION: {region!r}")
    return cdk.Environment(account=account, region=region)


def _image_builds_enabled() -> bool:
    """Require an explicit opt-in before synthesizing paid CodeBuild triggers."""
    enabled = os.environ.get("NBAWS_ENABLE_IMAGE_BUILDS", "").strip().lower()
    if enabled != "true":
        raise ValueError(
            "Set NBAWS_ENABLE_IMAGE_BUILDS=true only when reviewing a deployable "
            "template that intentionally runs the two CodeBuild image builds."
        )
    return True


def _sqs_buffer_enabled() -> bool:
    """Opt-in retry queue; default keeps the direct EventBridge path."""
    return os.environ.get("NBAWS_ENABLE_SQS_BUFFER", "").strip().lower() == "true"


def build_app() -> cdk.App:
    app_kwargs = {}
    if os.environ.get("NBAWS_CDK_OUTDIR"):
        app_kwargs["outdir"] = os.environ["NBAWS_CDK_OUTDIR"]
    app = cdk.App(**app_kwargs)
    env = _target_environment()

    # 镜像来源（2026-10-06 裁定）：默认 ecr = 本地 docker build+push 后静态引用，
    # 模板零 CodeBuild（主办方 permissionsBoundary 挡死云端构建路径）；
    # codebuild = 原云端构建路径，留给主办方解开 boundary 后的正式 CI，
    # 仅该模式要求 NBAWS_ENABLE_IMAGE_BUILDS=true 显式 opt-in。
    image_source = resolve_image_source()
    if image_source == IMAGE_SOURCE_CODEBUILD:
        enable_image_builds = _image_builds_enabled()
    else:
        enable_image_builds = False  # ecr 模式下该 flag 为无操作

    backend = BackendStack(
        app,
        "NbawsBackend",
        enable_image_builds=enable_image_builds,
        image_source=image_source,
        enable_sqs_buffer=_sqs_buffer_enabled(),
        env=env,
    )
    frontend = FrontendStack(
        app,
        "NbawsFrontend",
        rest_api=backend.rest_api,
        raw_upload_handler=backend.raw_upload_handler,
        env=env,
    )
    AgentStack(
        app,
        "NbawsAgent",
        site_bucket=frontend.site_bucket,
        enable_image_builds=enable_image_builds,
        image_source=image_source,
        env=env,
    )

    for stack in (backend, frontend, app.node.find_child("NbawsAgent")):
        cdk.Tags.of(stack).add("Project", "NBA-AWS-CV-Agent")
        cdk.Tags.of(stack).add("Team", "Team41")
        cdk.Tags.of(stack).add("ManagedBy", "AWS-CDK")
        cdk.Tags.of(stack).add("Environment", "competition")
    return app


if __name__ == "__main__":
    build_app().synth()
