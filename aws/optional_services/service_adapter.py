"""Submit optional AWS jobs without changing the core RunBundle contract.

This module is the canonical AWS-first adapter boundary.  It is intentionally
side-effect free at import time: callers provide a RunManifest, choose an
explicit service, and persist the returned ARN/ID and output hash in the same
run's staging area or GateReport.  No helper publishes ``current.json``.

The module is intentionally a thin adapter: it does not download video, write
WorldState, or publish ``published/current.json``.  Each call accepts a
RunManifest and returns the AWS job/resource identifier that a Step Functions
task can persist in the GateReport.  Importing this module creates no AWS
resources and makes no network calls.
"""
from __future__ import annotations

import json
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


def detect_textract_text(manifest: dict[str, Any], *, document_key: str | None = None) -> list[dict[str, Any]]:
    """Read scoreboard/OCR text from an S3 image without inventing facts.

    Textract is a bounded evidence sidecar.  The caller must persist the
    returned blocks under the current ``run_id`` and let ClaimGate decide
    whether a score or jersey number is displayable.  By default the input
    object from the RunManifest is used; ``document_key`` can point to a
    staged frame in the same bucket.
    """
    m = _manifest(manifest)
    bucket, input_key = m["input_s3_uri"].removeprefix("s3://").split("/", 1)
    key = document_key or input_key
    response = _client("textract").detect_document_text(
        Document={"S3Object": {"Bucket": bucket, "Name": key}}
    )
    return list(response.get("Blocks") or [])


def publish_sns_notification(manifest: dict[str, Any], *, topic_arn: str,
                             message: str, subject: str = "NBA AWS run update") -> str:
    """Publish a run-scoped completion/degradation notification."""
    m = _manifest(manifest)
    payload = {
        "run_id": m["run_id"],
        "message": message,
        "output_prefix": m["output_prefix"],
    }
    response = _client("sns").publish(
        TopicArn=topic_arn,
        Subject=subject[:100],
        Message=json.dumps(payload, ensure_ascii=False, sort_keys=True),
    )
    return response["MessageId"]


def invoke_sagemaker_endpoint(manifest: dict[str, Any], *, endpoint_name: str,
                              payload: bytes | str, content_type: str = "application/json") -> bytes:
    """Invoke a pre-provisioned competition-day endpoint for a run.

    The endpoint hosts a project model (YOLO/RF-DETR/etc.) inside AWS; it is
    not presented as an AWS-provided model.  The caller owns persistence and
    provenance of the response.
    """
    m = _manifest(manifest)
    body = payload.encode("utf-8") if isinstance(payload, str) else payload
    response = _client("sagemaker-runtime").invoke_endpoint(
        EndpointName=endpoint_name,
        ContentType=content_type,
        Body=body,
        CustomAttributes=f"run_id={m['run_id']}",
    )
    stream = response.get("Body")
    return stream.read() if hasattr(stream, "read") else bytes(stream or b"")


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


def scale_eks_nodegroup(*, cluster_name: str, nodegroup_name: str, desired_size: int,
                        min_size: int | None = None, max_size: int | None = None) -> str:
    """Scale a pre-provisioned EKS node group for a bounded competition run."""
    if desired_size < 0:
        raise ValueError("desired_size must be non-negative")
    scaling: dict[str, int] = {"desiredSize": desired_size}
    if min_size is not None:
        scaling["minSize"] = min_size
    if max_size is not None:
        scaling["maxSize"] = max_size
    response = _client("eks").update_nodegroup_config(
        clusterName=cluster_name,
        nodegroupName=nodegroup_name,
        scalingConfig=scaling,
    )
    return response["update"]["id"]


KB_VECTOR_BUCKET = os.environ.get("NBAWS_KB_VECTOR_BUCKET", "nba-basketball-kb-489230204058")
KB_VECTOR_INDEX = os.environ.get("NBAWS_KB_VECTOR_INDEX", "basketball-corpus-v1")

# 原生 Bedrock Knowledge Base 在本账号不可用：托管 ingestion 必须调用
# Titan/Cohere embedding 模型，而 Participant/Workload 两个角色的
# BedrockModelAllowlist 只放行 claude-sonnet-4-6 与 qwen.qwen3-vl（实测
# InvokeModel titan-embed-text-v2 被 explicit deny）。知识库/向量库走
# S3 Vectors：85,730 条 bge-m3(1024d, cosine) 向量预计算后直推，
# 查询向量同样由调用方在本地计算后传入。


def _kb_index_arn() -> str:
    region = os.environ.get("AWS_REGION", "us-east-1")
    return f"arn:aws:s3vectors:{region}:bucket/{KB_VECTOR_BUCKET}/index/{KB_VECTOR_INDEX}"


def put_kb_vectors(manifest: dict[str, Any], records: list[dict[str, Any]]) -> int:
    """Incrementally add run-scoped knowledge to the KB vector index.

    Each record: {"key": str, "vector": [float], "metadata": {...}}.
    Vectors must already be bge-m3 1024d embeddings (cosine, normalized).
    """
    _manifest(manifest)
    if not records:
        return 0
    vectors = [
        {
            "key": r["key"],
            "data": {"float32": [float(x) for x in r["vector"]]},
            "metadata": r.get("metadata", {}),
        }
        for r in records
    ]
    client = _client("s3vectors")
    for i in range(0, len(vectors), 500):
        client.put_vectors(vectorBucketName=KB_VECTOR_BUCKET, indexName=KB_VECTOR_INDEX,
                           vectors=vectors[i:i + 500])
    return len(vectors)


def query_kb_vectors(manifest: dict[str, Any], query_vector: list[float], *,
                     top_k: int = 5) -> dict[str, Any]:
    """Query the basketball KB index with a caller-computed embedding.

    Returns ranked hits (doc/title/text/line) for ClaimGate consumption;
    this is retrieval only — it never publishes or mutates RunBundle state.
    """
    _manifest(manifest)
    resp = _client("s3vectors").query_vectors(
        vectorBucketName=KB_VECTOR_BUCKET,
        indexName=KB_VECTOR_INDEX,
        queryVector={"float32": [float(x) for x in query_vector]},
        topK=top_k,
        returnMetadata=True,
    )
    return {
        "run_id": manifest["run_id"],
        "index_arn": _kb_index_arn(),
        "matches": [
            {
                "key": h.get("key"),
                "distance": h.get("distance"),
                "doc": h.get("metadata", {}).get("doc"),
                "title": h.get("metadata", {}).get("title"),
                "line": h.get("metadata", {}).get("line"),
                "text": h.get("metadata", {}).get("text"),
            }
            for h in resp.get("vectors", [])
        ],
    }
