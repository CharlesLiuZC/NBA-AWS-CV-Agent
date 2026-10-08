"""共享基础设施助手：ECR 镜像源（本地推送静态引用 / CodeBuild 云端构建）。

镜像来源由 NBAWS_IMAGE_SOURCE 决定（app.py 统一解析后传入，默认 ecr）：
  ecr       → 本地 docker build + push 后，CDK 用 ecr.Repository.from_lookup 静态引用。
              2026-10-06 定诊：主办方 permissionsBoundary（NBAHackathonParticipantBoundary）
              允许集不含 s3:GetBucketLocation / ecr:GetAuthorizationToken 等 CodeBuild 必需的
              全局 API，云端构建路径被挡死；此模式为 deploy 主路径，模板中零 CodeBuild /
              Custom Resource / 源码资产（彻底短路）。要求 synth 时仓库已预建且镜像已推送
              （aws/README §四 步骤 2）。
  codebuild → S3 资产 → CodeBuild 构建 → 推 ECR（官方 agentcore-samples basic-runtime 模式；
              留给主办方解开 boundary 后的正式 CI，需 NBAWS_ENABLE_IMAGE_BUILDS=true 显式 opt-in，
              cdk synth 阶段零 Docker 依赖）。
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
import sys

LAMBDA_SRC = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "lambda_src"))

# Shared image-source contract.  AgentStack imports these names so the three
# CDK stacks cannot silently disagree on the image tag or build mode.
IMAGE_SOURCE_ECR = "ecr"
IMAGE_SOURCE_CODEBUILD = "codebuild"
DEFAULT_IMAGE_TAG = "manual-v1"


def resolve_image_source() -> str:
    """解析 NBAWS_IMAGE_SOURCE=ecr|codebuild（默认 ecr，保持主办方账号可 deploy）。"""
    source = os.environ.get("NBAWS_IMAGE_SOURCE", IMAGE_SOURCE_ECR).strip().lower()
    if source not in (IMAGE_SOURCE_ECR, IMAGE_SOURCE_CODEBUILD):
        raise ValueError(
            f"NBAWS_IMAGE_SOURCE must be '{IMAGE_SOURCE_ECR}' or "
            f"'{IMAGE_SOURCE_CODEBUILD}', got {source!r}"
        )
    return source


def image_tag() -> str:
    """ecr 模式引用的镜像 tag（NBAWS_IMAGE_TAG，缺省 manual-v1 并 warn；与本地推送侧保持一致）。

    2026-10-07 P0-2：部署入口（aws-deploy.yml / 本地 deploy）都要求显式传入锁定提交
    的镜像 tag，缺省回退只留给本地调试——回退时显式 warn，避免静默部署旧镜像。
    """
    tag = os.environ.get("NBAWS_IMAGE_TAG", "").strip()
    if not tag:
        print(
            f"[warn] NBAWS_IMAGE_TAG not set; falling back to '{DEFAULT_IMAGE_TAG}'. "
            "Pass the locked-commit tag (short SHA) to deploy the reviewed images.",
            file=sys.stderr,
        )
        tag = DEFAULT_IMAGE_TAG
    if any(ch not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-" for ch in tag):
        raise ValueError("NBAWS_IMAGE_TAG contains unsupported characters")
    return tag


def ecr_codebuild_image(
    scope: Construct,
    construct_id: str,
    docker_dir: str,
    repo_name: str,
    arm: bool = True,
    enable_build: bool = False,
    image_source: str = IMAGE_SOURCE_ECR,
) -> tuple[ecr.IRepository, CustomResource | None]:
    """按镜像来源返回 (repo, build_run)。

    ecr 模式：仓库由部署方预建（aws ecr create-repository，模板不管理其生命周期），
             镜像本地构建推送；返回 (repo, None)，模板不合成任何 CodeBuild 资源。
    codebuild 模式：仓库在栈内创建（RETAIN），S3 资产 → CodeBuild 构建 → 推 ECR，
             返回 (repo, build_run)；build_run 供运行时资源 add_dependency。
    """
    stack = Stack.of(scope)

    if image_source not in {IMAGE_SOURCE_ECR, IMAGE_SOURCE_CODEBUILD}:
        raise ValueError(f"unsupported image source: {image_source!r}")

    if image_source == IMAGE_SOURCE_ECR:
        # Use an ARN-free import so credential-free synth still emits the
        # reviewed repository name.  ``from_lookup`` performs a context lookup
        # and falls back to a DUMMY_ARN when no AWS account is configured,
        # which hides the image contract from template validators.
        repo = ecr.Repository.from_repository_name(
            scope, f"{construct_id}Repo", repository_name=repo_name
        )
        return repo, None

    if not enable_build:
        raise ValueError(
            "Container CodeBuild custom resources require explicit enable_build=True."
        )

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
            # 与 ecr 模式同一 tag 口径：构建推送的 tag 必须等于容器引用的 tag
            # （from_ecr_repository(repo, image_tag())），修复原先推 latest/引用
            # manual-v1 的错位（P0-2 对齐）。
            "IMAGE_TAG": codebuild.BuildEnvironmentVariable(value=image_tag()),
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
