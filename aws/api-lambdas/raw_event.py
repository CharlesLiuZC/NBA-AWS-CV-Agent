"""Normalize an S3 EventBridge notification into the render pipeline contract."""
import base64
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
s3 = boto3.client("s3")

TABLE = os.environ["JOBS_TABLE"]
SFN_ARN = os.environ["STATE_MACHINE_ARN"]
JOB_TTL_SECONDS = int(os.environ.get("JOB_TTL_SECONDS", str(7 * 24 * 3600)))
CODE_SHA = os.environ.get("CODE_SHA")
CONFIG_SHA256 = os.environ.get("CONFIG_SHA256")


def _sha256_from_value(value):
    """把事件/HEAD 返回的 checksum 统一转成 64 位小写 hex，无法解析则返回 None。

    S3/EventBridge 的 checksum-sha256 与 head_object 的 ChecksumSHA256 均为 base64；
    兼容已是 hex 的旧格式。ETag 是 MD5（multipart 还带 -N 后缀），不得冒充 SHA256。
    """
    if not isinstance(value, str) or not value:
        return None
    try:
        decoded = base64.b64decode(value, validate=True)
    except ValueError:
        decoded = b""
    if len(decoded) == 32:
        return decoded.hex()
    if len(value) == 64 and all(ch in "0123456789abcdefABCDEF" for ch in value):
        return value.lower()
    return None


def _server_input_digest(detail, key, ctx):
    """服务端权威输入摘要：事件自带 checksum → S3 HEAD 的 ChecksumSHA256。

    输入摘要可信化（2026-10-07 P0-3）：客户端申报的 hash 不再采信；此处拿不到
    可验证摘要时返回 None，由调用方写 digest_pending 标记，交由下游回填。
    HEAD 失败（权限/竞态）只降级不阻断——落单与 SFN 启动不能因摘要缺席而失败。
    """
    obj = detail.get("object") or {}
    for field in ("checksum", "checksum-sha256", "input_sha256"):
        digest = _sha256_from_value(obj.get(field))
        if digest:
            return digest
    bucket = ((detail.get("bucket") or {}).get("name")) or ""
    if not bucket:
        return None
    try:
        head = s3.head_object(Bucket=bucket, Key=key)
    except ClientError as exc:
        log_event("raw_event", ctx=ctx, event="digest_head_failed", level="WARN",
                  job_id=key, error=exc.response.get("Error", {}).get("Code"))
        return None
    return _sha256_from_value(head.get("ChecksumSHA256"))


def _handle_one(event, ctx):
    detail = event.get("detail") or {}
    key = unquote_plus(((detail.get("object") or {}).get("key")) or "")
    job_id = job_id_from_raw_key(key)
    if job_id is None:
        return {"ignored": True, "reason": "not a canonical raw/{job_id}.mp4 object"}

    payload = dict(detail)
    # 服务端值为权威：事件 checksum / S3 HEAD 解析出的摘要直接写入 run 上下文。
    payload["input_sha256"] = _server_input_digest(detail, key, ctx)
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
        ":revision": run["revision"],
    }
    assignments = [
        "input_key = if_not_exists(input_key, :input)",
        "#s = if_not_exists(#s, :status)",
        "created_at = if_not_exists(created_at, :created)",
        "expires_at = if_not_exists(expires_at, :expires)",
        "run_id = if_not_exists(run_id, :run)",
        "revision = if_not_exists(revision, :revision)",
    ]
    for field, token in (("config_sha256", ":config"), ("code_sha", ":code"),
                         ("input_sha256", ":input_sha")):
        if run[field] is not None:
            assignments.append(f"{field} = if_not_exists({field}, {token})")
            values[token] = run[field]
    # 与本次服务端判定一致：无权威摘要 → digest_pending=True（由下游回填并清标记）。
    assignments.append("digest_pending = :dpending")
    values[":dpending"] = run["input_sha256"] is None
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
    # ECS RunTask 的环境变量值必须是字符串;None 会被 States.Runtime 拒绝(The value for
    # the field 'Value' must be a STRING)。摘要缺失时以空串启动并保留 digest_pending
    # 标记,由下游 worker 回填(P0-3 设计缺口的启动侧兜底,2026-10-10 smoke1010 实测)。
    _launch = {**run, "input_key": key}
    for _f in ("config_sha256", "code_sha", "input_sha256"):
        if not _launch.get(_f):
            _launch[_f] = "pending"  # ECS RunTask 环境变量值必须为非空字符串(None/空串均被 States.Runtime 拒绝)
    _launch["expires_at"] = str(_launch["expires_at"])  # ASL 的 .$ 取值不转型,数字直穿 RunTask 序列化即报 must be a STRING
    try:
        execution = sfn.start_execution(
            stateMachineArn=SFN_ARN,
            name=job_id,
            input=json.dumps(_launch),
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
        "revision": run["revision"],
        "config_sha256": run["config_sha256"],
        "code_sha": run["code_sha"],
        "input_sha256": run["input_sha256"],
        "digest_pending": run["input_sha256"] is None,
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
