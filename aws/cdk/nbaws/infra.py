"""共享基础设施助手：ECR + CodeBuild 云端构建 + Custom Resource 触发。

为什么用 CodeBuild 而不是本地 docker build：比赛日机器不确定有 Docker；
官方 agentcore-samples 的 basic-runtime 即此模式（S3 资产 → CodeBuild 构建 ARM64 → 推 ECR）。
cdk synth 阶段零 Docker 依赖（构建发生在 deploy 时云端）。
"""
from aws_cdk import (
    CustomResource,
    Duration,
    RemovalPolicy,
    Stack,
    aws_codebuild as codebuild,
    aws_ecr as ecr,
    aws_iam as iam,
    aws_lambda as lambda_,
    aws_s3_assets as s3_assets,
)
from constructs import Construct
import os

LAMBDA_SRC = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "lambda_src"))

# Shared image-source contract.  AgentStack imports these names so the three
# CDK stacks cannot silently disagree on the image tag or build mode.
IMAGE_SOURCE_ECR = "ecr"
IMAGE_SOURCE_CODEBUILD = "codebuild"


def image_tag() -> str:
    """Return the immutable-at-call-site image tag used by AgentCore."""

    tag = os.environ.get("NBAWS_IMAGE_TAG", "latest").strip()
    if not tag or any(ch not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-" for ch in tag):
        raise ValueError("NBAWS_IMAGE_TAG contains unsupported characters")
    return tag


def ecr_codebuild_image(
    scope: Construct,
    construct_id: str,
    docker_dir: str,
    repo_name: str,
    arm: bool = True,
    enable_build: bool = False,
    image_source: str = IMAGE_SOURCE_CODEBUILD,
) -> tuple[ecr.Repository, CustomResource]:
    """把 docker_dir 的 Dockerfile 交给 CodeBuild 构建并推入 ECR。"""
    if image_source not in {IMAGE_SOURCE_ECR, IMAGE_SOURCE_CODEBUILD}:
        raise ValueError(f"unsupported image source: {image_source!r}")
    if not enable_build:
        raise ValueError(
            "Container CodeBuild custom resources require explicit enable_build=True."
        )
    stack = Stack.of(scope)

    repo = ecr.Repository(
        scope,
        f"{construct_id}Repo",
        repository_name=repo_name,
        image_tag_mutability=ecr.TagMutability.MUTABLE,
        removal_policy=RemovalPolicy.RETAIN,
        image_scan_on_push=True,
    )

    source_asset = s3_assets.Asset(scope, f"{construct_id}Source", path=docker_dir)

    build_image = (
        codebuild.LinuxArmBuildImage.AMAZON_LINUX_2_STANDARD_3_0
        if arm
        else codebuild.LinuxBuildImage.AMAZON_LINUX_2023_5
    )

    project = codebuild.Project(
        scope,
        f"{construct_id}Build",
        project_name=f"{stack.stack_name.lower()}-{repo_name}-build",
        description=f"Build {repo_name} container image in cloud",
        environment=codebuild.BuildEnvironment(
            build_image=build_image,
            compute_type=codebuild.ComputeType.SMALL,
            privileged=True,
        ),
        source=codebuild.Source.s3(
            bucket=source_asset.bucket, path=source_asset.s3_object_key
        ),
        build_spec=codebuild.BuildSpec.from_object(
            {
                "version": "0.2",
                "phases": {
                    "pre_build": {
                        "commands": [
                            "aws ecr get-login-password --region $AWS_DEFAULT_REGION | "
                            "docker login --username AWS --password-stdin "
                            "$AWS_ACCOUNT_ID.dkr.ecr.$AWS_DEFAULT_REGION.amazonaws.com"
                        ]
                    },
                    "build": {
                        "commands": [
                            "docker build "
                            + ("--platform linux/arm64 " if arm else "--platform linux/amd64 ")
                            + "-t $IMAGE_REPO_NAME:$IMAGE_TAG .",
                            "docker tag $IMAGE_REPO_NAME:$IMAGE_TAG "
                            "$AWS_ACCOUNT_ID.dkr.ecr.$AWS_DEFAULT_REGION.amazonaws.com/"
                            "$IMAGE_REPO_NAME:$IMAGE_TAG",
                        ]
                    },
                    "post_build": {
                        "commands": [
                            "docker push $AWS_ACCOUNT_ID.dkr.ecr.$AWS_DEFAULT_REGION.amazonaws.com/"
                            "$IMAGE_REPO_NAME:$IMAGE_TAG"
                        ]
                    },
                },
            }
        ),
        environment_variables={
            "AWS_DEFAULT_REGION": codebuild.BuildEnvironmentVariable(value=stack.region),
            "AWS_ACCOUNT_ID": codebuild.BuildEnvironmentVariable(value=stack.account),
            "IMAGE_REPO_NAME": codebuild.BuildEnvironmentVariable(value=repo.repository_name),
            "IMAGE_TAG": codebuild.BuildEnvironmentVariable(value="latest"),
        },
    )

    trigger = lambda_.Function(
        scope,
        f"{construct_id}Trigger",
        runtime=lambda_.Runtime.PYTHON_3_12,
        handler="build_trigger.handler",
        timeout=Duration.minutes(14),
        code=lambda_.Code.from_asset(LAMBDA_SRC),
        initial_policy=[
            iam.PolicyStatement(
                effect=iam.Effect.ALLOW,
                actions=["codebuild:StartBuild", "codebuild:BatchGetBuilds"],
                resources=[project.project_arn],
            )
        ],
    )

    build_run = CustomResource(
        scope,
        f"{construct_id}BuildRun",
        service_token=trigger.function_arn,
        resource_type="Custom::EcrImageBuild",
        properties={
            "ProjectName": project.project_name,
            "SourceHash": source_asset.asset_hash,
        },
    )
    return repo, build_run
