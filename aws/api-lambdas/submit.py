"""POST /api/jobs | /api/upload
落单 DynamoDB + 启动 Step Functions；upload 额外返回预签名 PUT 直传 URL。
"""
import json
import os
import time
import uuid

import boto3
from botocore.exceptions import ClientError

from contracts import context_from_payload, validate_input_key, validate_sha256
from observability import log_event

ddb = boto3.resource("dynamodb")
sfn = boto3.client("stepfunctions")
s3 = boto3.client("s3")
ssm = boto3.client("ssm")

TABLE = os.environ["JOBS_TABLE"]
SFN_ARN = os.environ["STATE_MACHINE_ARN"]
JOB_TTL_SECONDS = int(os.environ.get("JOB_TTL_SECONDS", str(7 * 24 * 3600)))
CODE_SHA = os.environ.get("CODE_SHA")
CONFIG_SHA256 = os.environ.get("CONFIG_SHA256")
_BUCKET_PARAM = os.environ.get("SITE_BUCKET_PARAM", "/nbaws/site/bucket")
_bucket_cache = None


def _site_bucket() -> str:
    global _bucket_cache
    if not _bucket_cache:
        _bucket_cache = ssm.get_parameter(Name=_BUCKET_PARAM)["Parameter"]["Value"]
    return _bucket_cache


def _resp(code, body):
    return {"statusCode": code, "body": json.dumps(body, ensure_ascii=False)}


def handler(event, ctx):
    route = (event.get("resource") or "").split("/")[-1]
    body = {}
    if event.get("body"):
        try:
            body = json.loads(event["body"])
        except json.JSONDecodeError:
            return _resp(400, {"error": "invalid JSON"})

    job_id = body.get("job_id") or f"job-{int(time.time())}-{uuid.uuid4().hex[:6]}"
    try:
        input_key = validate_input_key(job_id, body.get("input_key"))
        # 输入摘要可信化（2026-10-07 P0-3）：客户端 input_hash 只作“预期值”留痕比对，
        # input_sha256 一律以服务端（S3 事件 checksum / head_object）写入为权威。
        expected_input_sha256 = validate_sha256(body.get("input_hash"), "input_hash")
        payload = dict(body)
        payload.pop("input_hash", None)
        payload.pop("input_sha256", None)
        payload.setdefault("code_sha", CODE_SHA)
        payload.setdefault("config_sha256", CONFIG_SHA256)
        run = context_from_payload(
            payload, job_id=job_id, expires_at=int(time.time()) + JOB_TTL_SECONDS
        )
    except ValueError as exc:
        return _resp(400, {"error": str(exc)})

    if route == "upload":
        # 预签名直传（浏览器 PUT 到 S3，不经过 Lambda 载荷）
        url = s3.generate_presigned_url(
            "put_object",
            Params={"Bucket": _site_bucket(), "Key": input_key, "ContentType": "video/mp4"},
            ExpiresIn=900,
        )
        log_event("submit", ctx=ctx, event="upload_url", job_id=job_id,
                  run_id=run["run_id"], input_key=input_key)
        return _resp(200, {"job_id": job_id, "input_key": input_key,
                           "run_id": run["run_id"], "revision": run["revision"],
                           "config_sha256": run["config_sha256"],
                           "code_sha": run["code_sha"], "input_sha256": run["input_sha256"],
                           "expected_input_sha256": expected_input_sha256,
                           "upload_url": url})

    values = {
        ":input": input_key,
        ":status": "QUEUED",
        ":created": int(time.time()),
        ":expires": run["expires_at"],
        ":run": run["run_id"],
    }
    assignments = [
        "input_key = if_not_exists(input_key, :input)",
        "#s = if_not_exists(#s, :status)",
        "created_at = if_not_exists(created_at, :created)",
        "expires_at = if_not_exists(expires_at, :expires)",
        "run_id = if_not_exists(run_id, :run)",
        "revision = if_not_exists(revision, :revision)",
    ]
    values[":revision"] = run["revision"]
    for field, token in (("config_sha256", ":config"), ("code_sha", ":code"),
                         ("input_sha256", ":input_sha")):
        if run[field] is not None:
            assignments.append(f"{field} = if_not_exists({field}, {token})")
            values[token] = run[field]
    if expected_input_sha256 is not None:
        # 预期值单独落列：供服务端摘要回填后比对，绝不充当权威 input_sha256。
        assignments.append("expected_input_sha256 = if_not_exists(expected_input_sha256, :expected)")
        values[":expected"] = expected_input_sha256
    try:
        ddb.Table(TABLE).update_item(
            Key={"job_id": job_id},
            UpdateExpression="SET " + ", ".join(assignments),
            ConditionExpression="attribute_not_exists(input_key) OR input_key = :input",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues=values,
        )
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") != "ConditionalCheckFailedException":
            raise
        existing = ddb.Table(TABLE).get_item(Key={"job_id": job_id}).get("Item") or {}
        if existing.get("input_key") != input_key:
            log_event("submit", ctx=ctx, event="idempotency_conflict", level="WARN",
                      job_id=job_id, run_id=run["run_id"])
            return _resp(409, {"error": "job_id already bound to another input_key",
                               "job_id": job_id})
    duplicate = False
    try:
        execution = sfn.start_execution(
            stateMachineArn=SFN_ARN,
            name=job_id,
            input=json.dumps({**run, "input_key": input_key}),
        )
        execution_arn = execution["executionArn"]
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") != "ExecutionAlreadyExists":
            raise
        duplicate = True
        execution_arn = None
    log_event("submit", ctx=ctx, event="queued", job_id=job_id,
              run_id=run["run_id"], duplicate=duplicate)
    return _resp(200, {
        "job_id": job_id,
        "run_id": run["run_id"],
        "revision": run["revision"],
        "config_sha256": run["config_sha256"],
        "code_sha": run["code_sha"],
        "input_sha256": run["input_sha256"],
        "expected_input_sha256": expected_input_sha256,
        "expires_at": run["expires_at"],
        "status": "ALREADY_STARTED" if duplicate else "QUEUED",
        "execution_arn": execution_arn,
    })
