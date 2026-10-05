"""Normalize an S3 EventBridge notification into the render pipeline contract."""
import json
import os
import time
from urllib.parse import unquote_plus

import boto3
from botocore.exceptions import ClientError

from contracts import job_id_from_raw_key

ddb = boto3.resource("dynamodb")
sfn = boto3.client("stepfunctions")

TABLE = os.environ["JOBS_TABLE"]
SFN_ARN = os.environ["STATE_MACHINE_ARN"]


def handler(event, ctx):
    detail = event.get("detail") or {}
    key = unquote_plus(((detail.get("object") or {}).get("key")) or "")
    job_id = job_id_from_raw_key(key)
    if job_id is None:
        return {"ignored": True, "reason": "not a canonical raw/{job_id}.mp4 object"}

    ddb.Table(TABLE).update_item(
        Key={"job_id": job_id},
        UpdateExpression=(
            "SET input_key = if_not_exists(input_key, :input), "
            "#s = if_not_exists(#s, :status), "
            "created_at = if_not_exists(created_at, :created)"
        ),
        ExpressionAttributeNames={"#s": "status"},
        ExpressionAttributeValues={
            ":input": key,
            ":status": "QUEUED",
            ":created": int(time.time()),
        },
    )
    try:
        execution = sfn.start_execution(
            stateMachineArn=SFN_ARN,
            name=job_id,
            input=json.dumps({"job_id": job_id, "input_key": key}),
        )
        execution_arn = execution["executionArn"]
        duplicate = False
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") != "ExecutionAlreadyExists":
            raise
        execution_arn = None
        duplicate = True
    return {
        "job_id": job_id,
        "input_key": key,
        "duplicate": duplicate,
        "execution_arn": execution_arn,
    }
