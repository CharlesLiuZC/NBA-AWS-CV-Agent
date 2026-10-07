"""前端/媒体栈：S3 站点桶 + CloudFront（OAC）+ 静态站点部署。

产出：
  - site_bucket: 站点静态资源 + /media/* 成片与事件 JSON + /raw/* 上传入区
  - distribution: 默认行为 → S3；/api/* → BackendStack 的 API Gateway（同源免 CORS）
  - CfnOutput CloudFrontUrl = 提交到 Team Portal 的作品 URL（硬性要求 #1）
"""
import os
from aws_cdk import (
    Duration,
    RemovalPolicy,
    Stack,
    aws_cloudfront as cloudfront,
    aws_cloudfront_origins as origins,
    aws_events as events,
    aws_events_targets as events_targets,
    aws_s3 as s3,
    aws_s3_deployment as s3deploy,
    aws_ssm as aws_ssm,
    CfnOutput,
)
from constructs import Construct

WEB_DIR = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "..", "web"))


class FrontendStack(Stack):
    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        rest_api,
        raw_upload_handler,
        **kwargs,
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)
        # rest_api: BackendStack 的 aws_apigateway.IRestApi（先建后端，再建分发）

        self.site_bucket = s3.Bucket(
            self,
            "SiteBucket",
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            encryption=s3.BucketEncryption.S3_MANAGED,
            versioned=True,
            enforce_ssl=True,
            object_ownership=s3.ObjectOwnership.BUCKET_OWNER_ENFORCED,
            lifecycle_rules=[
                s3.LifecycleRule(
                    id="AbortIncompleteUploads",
                    abort_incomplete_multipart_upload_after=Duration.days(7),
                    enabled=True,
                ),
                s3.LifecycleRule(
                    id="RetainCurrentTrimNoncurrent",
                    noncurrent_version_expiration=Duration.days(90),
                    enabled=True,
                ),
            ],
            removal_policy=RemovalPolicy.RETAIN,
            cors=[
                s3.CorsRule(
                    allowed_methods=[
                        s3.HttpMethods.GET,
                        s3.HttpMethods.HEAD,
                        s3.HttpMethods.PUT,
                    ],
                    allowed_origins=["*"],
                    allowed_headers=["*"],
                    max_age=3600,
                )
            ],
        )

        s3_origin = origins.S3BucketOrigin.with_origin_access_control(self.site_bucket)
        api_origin = origins.RestApiOrigin(rest_api)  # https://{id}.execute-api.{region}.amazonaws.com/{stage}

        self.distribution = cloudfront.Distribution(
            self,
            "Distribution",
            default_behavior=cloudfront.BehaviorOptions(
                origin=s3_origin,
                viewer_protocol_policy=cloudfront.ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
                cache_policy=cloudfront.CachePolicy.CACHING_OPTIMIZED,
            ),
            additional_behaviors={
                "/api/*": cloudfront.BehaviorOptions(
                    origin=api_origin,
                    viewer_protocol_policy=cloudfront.ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
                    allowed_methods=cloudfront.AllowedMethods.ALLOW_ALL,
                    cache_policy=cloudfront.CachePolicy.CACHING_DISABLED,
                    origin_request_policy=cloudfront.OriginRequestPolicy.ALL_VIEWER_EXCEPT_HOST_HEADER,
                ),
            },
            default_root_object="index.html",
            error_responses=[
                cloudfront.ErrorResponse(
                    http_status=404,
                    response_http_status=200,
                    response_page_path="/index.html",
                ),
            ],
        )

        if os.path.isdir(WEB_DIR):
            s3deploy.BucketDeployment(
                self,
                "WebDeploy",
                sources=[s3deploy.Source.asset(WEB_DIR)],
                destination_bucket=self.site_bucket,
                distribution=self.distribution,
                distribution_paths=["/*"],
            )

        # S3→EventBridge 通知（BackendStack 的 /raw/* 上传规则消费）+ 桶名 SSM 解耦
        self.site_bucket.enable_event_bridge_notification()
        events.Rule(
            self,
            "RawUploadTrigger",
            event_pattern=events.EventPattern(
                source=["aws.s3"],
                detail_type=["Object Created"],
                detail={
                    "bucket": {"name": [self.site_bucket.bucket_name]},
                    "object": {"key": [{"prefix": "raw/"}]},
                },
            ),
            targets=[events_targets.LambdaFunction(raw_upload_handler)],
        )
        aws_ssm.StringParameter(
            self,
            "SiteBucketParam",
            parameter_name="/nbaws/site/bucket",
            string_value=self.site_bucket.bucket_name,
        )

        CfnOutput(
            self,
            "CloudFrontUrl",
            value=f"https://{self.distribution.distribution_domain_name}/",
            description="提交到 Team Portal 的最终作品 URL（必须为 CloudFront URL）",
        )
        CfnOutput(self, "SiteBucketName", value=self.site_bucket.bucket_name)
        CfnOutput(self, "MediaBase", value=f"/media/",
                  description="成片与事件 JSON 统一放在站点桶 /media/ 前缀下，经 CloudFront 分发")
