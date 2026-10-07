"""Normalize an S3 EventBridge notification into the render pipeline contract."""
import json
import os
import time
from urllib.parse import unquote_plus

import boto3
from botocore.exceptions import ClientError

from contracts import context_from_payload, job_id_from_raw_key
from observability import log_event

ddb = boto3.resource("dynamodb")
sfn = boto3.client("stepfunctions")

TABLE = os.environ["JOBS_TABLE"]
SFN_ARN = os.environ["STATE_MACHINE_ARN"]
JOB_TTL_SECONDS = int(os.environ.get("JOB_TTL_SECONDS", str(7 * 24 * 3600)))
CODE_SHA = os.environ.get("CODE_SHA")
CONFIG_SHA256 = os.environ.get("CONFIG_SHA256")


def _handle_one(event, ctx):
    detail = event.get("detail") or {}
    key = unquote_plus(((detail.get("object") or {}).get("key")) or "")
    job_id = job_id_from_raw_key(key)
    if job_id is None:
        return {"ignored": True, "reason": "not a canonical raw/{job_id}.mp4 object"}

    payload = dict(detail)
    obj = detail.get("object") or {}
    payload.setdefault("input_sha256", obj.get("checksum") or obj.get("input_sha256"))
    payload.setdefault("code_sha", CODE_SHA)
    payload.setdefault("config_sha256", CONFIG_SHA256)
    run = context_from_payload(
        payload, job_id=job_id, expires_at=int(time.time()) + JOB_TTL_SECONDS
    )
    values = {
        ":input": key,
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
    ]
    for field, token in (("config_sha256", ":config"), ("code_sha", ":code"),
                         ("input_sha256", ":input_sha")):
        if run[field] is not None:
            assignments.append(f"{field} = if_not_exists({field}, {token})")
            values[token] = run[field]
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
        if existing.get("input_key") != key:
            raise RuntimeError("job_id already bound to another input_key") from exc
    try:
        execution = sfn.start_execution(
            stateMachineArn=SFN_ARN,
            name=job_id,
            input=json.dumps({**run, "input_key": key}),
        )
        execution_arn = execution["executionArn"]
        duplicate = False
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") != "ExecutionAlreadyExists":
            raise
        execution_arn = None
        duplicate = True
    result = {
        "job_id": job_id,
        "input_key": key,
        "run_id": run["run_id"],
        "config_sha256": run["config_sha256"],
        "code_sha": run["code_sha"],
        "input_sha256": run["input_sha256"],
        "expires_at": run["expires_at"],
        "duplicate": duplicate,
        "execution_arn": execution_arn,
    }
    log_event("raw_event", ctx=ctx, event="queued", job_id=job_id,
              run_id=run["run_id"], duplicate=duplicate)
    return result


def handler(event, ctx):
    """Handle direct EventBridge envelopes and optional SQS batch envelopes."""
    records = event.get("Records") if isinstance(event, dict) else None
    if not records:
        return _handle_one(event, ctx)
    failures = []
    results = []
    for record in records:
        try:
            body = json.loads(record.get("body") or "{}")
            results.append(_handle_one(body, ctx))
        except Exception as exc:  # noqa: BLE001
            log_event("raw_event", ctx=ctx, event="batch_record_failed", level="ERROR",
                      error=repr(exc), record_id=record.get("messageId"))
            failures.append({"itemIdentifier": record.get("messageId", "unknown")})
    return {"processed": results, "batchItemFailures": failures}
