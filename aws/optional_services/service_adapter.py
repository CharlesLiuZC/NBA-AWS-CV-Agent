"""Submit optional AWS jobs without changing the core RunBundle contract.

The module is intentionally a thin adapter: it does not download video, write
WorldState, or publish ``published/current.json``.  Each call accepts a
RunManifest and returns the AWS job/resource identifier that a Step Functions
task can persist in the GateReport.  Importing this module creates no AWS
resources and makes no network calls.
"""
from __future__ import annotations

import os
from typing import Any


def _client(name: str):
    import boto3

    return boto3.client(name, region_name=os.environ.get("AWS_REGION", "us-east-1"))


def _manifest(m: dict[str, Any]) -> dict[str, Any]:
    required = ("run_id", "input_s3_uri", "output_prefix")
    missing = [key for key in required if not m.get(key)]
    if missing:
        raise ValueError(f"RunManifest missing: {', '.join(missing)}")
    return m


def submit_transcribe(manifest: dict[str, Any], *, language: str = "zh-CN") -> str:
    m = _manifest(manifest)
    s3_uri = m["input_s3_uri"]
    bucket, key = s3_uri.removeprefix("s3://").split("/", 1)
    out_bucket, out_prefix = m["output_prefix"].removeprefix("s3://").split("/", 1)
    job = _client("transcribe").start_transcription_job(
        TranscriptionJobName=f"nbaws-{m['run_id'][:60]}",
        LanguageCode=language,
        Media={"MediaFileUri": f"s3://{bucket}/{key}"},
        OutputBucketName=out_bucket,
        OutputKey=f"{out_prefix.rstrip('/')}/transcribe.json",
    )
    return job["TranscriptionJob"]["TranscriptionJobName"]


def synthesize_polly(manifest: dict[str, Any], text: str, *, voice: str = "Zhiyu") -> str:
    m = _manifest(manifest)
    out_bucket, out_prefix = m["output_prefix"].removeprefix("s3://").split("/", 1)
    resp = _client("polly").start_speech_synthesis_task(
        OutputFormat="mp3",
        VoiceId=voice,
        LanguageCode="cmn-CN",
        Text=text[:3000],
        OutputS3BucketName=out_bucket,
        OutputS3KeyPrefix=f"{out_prefix.rstrip('/')}/voice",
    )
    return resp["SynthesisTask"]["TaskId"]


def submit_mediaconvert(manifest: dict[str, Any], job_settings: dict[str, Any], *, role: str) -> str:
    m = _manifest(manifest)
    resp = _client("mediaconvert").create_job(Role=role, Settings=job_settings,
                                                UserMetadata={"run_id": m["run_id"]})
    return resp["Job"]["Id"]


def submit_rekognition_video(manifest: dict[str, Any], *, topic_arn: str | None = None,
                             role_arn: str | None = None) -> str:
    m = _manifest(manifest)
    bucket, key = m["input_s3_uri"].removeprefix("s3://").split("/", 1)
    kwargs: dict[str, Any] = {"Video": {"S3Object": {"Bucket": bucket, "Name": key}}}
    if topic_arn and role_arn:
        kwargs.update(NotificationChannel={"SNSTopicArn": topic_arn, "RoleArn": role_arn})
    return _client("rekognition").start_label_detection(**kwargs)["JobId"]


def start_athena_query(manifest: dict[str, Any], query: str, *, database: str,
                       workgroup: str = "primary") -> str:
    m = _manifest(manifest)
    out = f"{m['output_prefix'].rstrip('/')}/athena/"
    return _client("athena").start_query_execution(
        QueryString=query,
        QueryExecutionContext={"Database": database},
        WorkGroup=workgroup,
        ResultConfiguration={"OutputLocation": out},
    )["QueryExecutionId"]


def start_sagemaker_batch(manifest: dict[str, Any], *, transform_job_name: str,
                          model_name: str, instance_type: str = "ml.g4dn.xlarge") -> str:
    m = _manifest(manifest)
    bucket, key = m["input_s3_uri"].removeprefix("s3://").split("/", 1)
    out_bucket, out_prefix = m["output_prefix"].removeprefix("s3://").split("/", 1)
    resp = _client("sagemaker").create_transform_job(
        TransformJobName=transform_job_name,
        ModelName=model_name,
        TransformInput={"DataSource": {"S3DataSource": {"S3DataType": "S3Prefix",
                                                          "S3Uri": f"s3://{bucket}/{key}"}},
                        "ContentType": "application/jsonlines"},
        TransformOutput={"S3OutputPath": f"s3://{out_bucket}/{out_prefix.rstrip('/')}/sagemaker"},
        TransformResources={"InstanceType": instance_type, "InstanceCount": 1},
        Tags=[{"Key": "Project", "Value": "NBA-AWS-CV-Agent"},
              {"Key": "RunId", "Value": m["run_id"]}],
    )
    return resp["TransformJobArn"]


def start_ec2_worker(instance_ids: list[str]) -> list[str]:
    """Start pre-provisioned GPU instances for a run; caller stops them later."""
    if not instance_ids:
        raise ValueError("instance_ids required")
    return [x["InstanceId"] for x in _client("ec2").start_instances(InstanceIds=instance_ids)["StartingInstances"]]


def stop_ec2_worker(instance_ids: list[str]) -> list[str]:
    return [x["InstanceId"] for x in _client("ec2").stop_instances(InstanceIds=instance_ids)["StoppingInstances"]]


def start_aurora_cluster(cluster_id: str) -> str:
    return _client("rds").start_db_cluster(DBClusterIdentifier=cluster_id)["DBCluster"]["DBClusterIdentifier"]


def stop_aurora_cluster(cluster_id: str) -> str:
    return _client("rds").stop_db_cluster(DBClusterIdentifier=cluster_id)["DBCluster"]["DBClusterIdentifier"]


def start_media_live(channel_id: str) -> str:
    return _client("medialive").start_channel(ChannelId=channel_id)["Channel"]["Id"]


def stop_media_live(channel_id: str) -> str:
    return _client("medialive").stop_channel(ChannelId=channel_id)["Channel"]["Id"]
