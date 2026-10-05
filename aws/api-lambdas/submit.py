"""POST /api/jobs | /api/upload
落单 DynamoDB + 启动 Step Functions；upload 额外返回预签名 PUT 直传 URL。
"""
import json
import os
import time
import uuid

import boto3
from botocore.exceptions import ClientError

from contracts import validate_input_key

ddb = boto3.resource("dynamodb")
sfn = boto3.client("stepfunctions")
s3 = boto3.client("s3")
ssm = boto3.client("ssm")

TABLE = os.environ["JOBS_TABLE"]
SFN_ARN = os.environ["STATE_MACHINE_ARN"]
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
    except ValueError as exc:
        return _resp(400, {"error": str(exc)})

    if route == "upload":
        # 预签名直传（浏览器 PUT 到 S3，不经过 Lambda 载荷）
        url = s3.generate_presigned_url(
            "put_object",
            Params={"Bucket": _site_bucket(), "Key": input_key, "ContentType": "video/mp4"},
            ExpiresIn=900,
        )
        return _resp(200, {"job_id": job_id, "input_key": input_key, "upload_url": url})

    ddb.Table(TABLE).update_item(
        Key={"job_id": job_id},
        UpdateExpression=(
            "SET input_key = if_not_exists(input_key, :input), "
            "#s = if_not_exists(#s, :status), "
            "created_at = if_not_exists(created_at, :created)"
        ),
        ExpressionAttributeNames={"#s": "status"},
        ExpressionAttributeValues={
            ":input": input_key,
            ":status": "QUEUED",
            ":created": int(time.time()),
        },
    )
    duplicate = False
    try:
        execution = sfn.start_execution(
            stateMachineArn=SFN_ARN,
            name=job_id,
            input=json.dumps({"job_id": job_id, "input_key": input_key}),
        )
        execution_arn = execution["executionArn"]
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") != "ExecutionAlreadyExists":
            raise
        duplicate = True
        execution_arn = None
    return _resp(200, {
        "job_id": job_id,
        "status": "ALREADY_STARTED" if duplicate else "QUEUED",
        "execution_arn": execution_arn,
    })
