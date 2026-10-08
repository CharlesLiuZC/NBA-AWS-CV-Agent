"""Step Functions 收口：staging → media 搬运 + DynamoDB 状态 DONE + 条件发布指针（最小版）。

worker 上传 /staging/{job}/output.mp4 与 events.json；本函数转正到 /media/ 并更新任务。

P0-5 修复（接七步令第③步条件指针）：run manifest 写完后，读该 run 的 RunBundle
release/claim_gate 产物链（publish/assemble.py 布局 {RUNS_ROOT}/{run_id}/{revision}/release.json，
读取方式对齐 publish/pointer.py 的 _resolve_fields）。仅当 claim_gate.state==PASS 才以
CAS 条件写切换 published/current.json（首建 If-None-Match:* / 更新 If-Match 期望 ETag，
冲突拒绝、绝不静默覆盖——put/get 原语最小复制自 publish/pointer.py：Lambda 打包只含
api-lambdas 目录，无法跨目录 import）。非 PASS 或产物缺失 → 不切指针，写
published/runs/{run_id}/finalize_status.json 记录原因。指针环节任何失败不抛出、
不翻转 job 成功态，但状态记录必须落 S3。
"""
import json
import math
import os
from decimal import Decimal
from datetime import datetime, timezone

import boto3

from observability import log_event

s3 = boto3.client("s3")
ssm = boto3.client("ssm")
ddb = boto3.resource("dynamodb")

TABLE = os.environ["JOBS_TABLE"]
_BUCKET_PARAM = os.environ.get("SITE_BUCKET_PARAM", "/nbaws/site/bucket")
# RunBundle 布局根（publish/assemble.py DEFAULT_PREFIX=awsbatch/runs/<run_id>/<revision>）
RUNS_ROOT = os.environ.get("RUNS_ROOT", "awsbatch/runs")
POINTER_KEY = "published/current.json"
POINTER_SCHEMA = "published_pointer/v1"
POINTER_CACHE_CONTROL = "no-cache"
FINALIZE_STATUS_SCHEMA = "finalize_status/v1"


def _ddb_safe(value):
    """Convert JSON values to DynamoDB-safe values without losing provenance.

    boto3 rejects binary floating-point values.  Keeping the event payload in
    DynamoDB is useful for status inspection, so convert finite floats through
    their decimal string representation and reject NaN/Infinity explicitly.
    """
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("events contain a non-finite number")
        return Decimal(str(value))
    if isinstance(value, list):
        return [_ddb_safe(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _ddb_safe(item) for key, item in value.items()}
    return value


def _bucket() -> str:
    return ssm.get_parameter(Name=_BUCKET_PARAM)["Parameter"]["Value"]


class PointerConflict(RuntimeError):
    """条件写被拒：期望状态与线上不符，S3 未写入任何覆盖（对齐 publish/pointer.py）。"""

    def __init__(self, message, live_etag=None):
        super().__init__(message)
        self.live_etag = live_etag


def _pointer_body(run_id, revision, artifact_prefix, manifest_sha256):
    body = {
        "schema": POINTER_SCHEMA,
        "run_id": run_id,
        "revision": revision,
        "artifact_prefix": artifact_prefix,
        "published_time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "manifest_sha256": manifest_sha256,
    }
    return (json.dumps(body, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def _put_pointer_conditional(bucket, body, if_none_match=None, if_match=None):
    """条件写指针，返回新 ETag；条件不满足抛 PointerConflict（最小复制自 pointer.put_pointer）。"""
    params = {
        "Bucket": bucket,
        "Key": POINTER_KEY,
        "Body": body,
        "ContentType": "application/json",
        "CacheControl": POINTER_CACHE_CONTROL,
    }
    if if_none_match is not None:
        params["IfNoneMatch"] = if_none_match
    if if_match is not None:
        # 规范为带引号 entity-tag（与 pointer.py 一致，接受带/不带引号输入）
        params["IfMatch"] = '"%s"' % if_match.strip('"')
    try:
        resp = s3.put_object(**params)
    except s3.exceptions.ClientError as exc:  # noqa: UP038
        code = (exc.response.get("Error") or {}).get("Code", "")
        if code in ("PreconditionFailed", "ConditionalRequestConflict", "NoSuchKey"):
            live_etag = None
            try:
                got = s3.get_object(Bucket=bucket, Key=POINTER_KEY)
                live_etag = (got.get("ETag") or "").strip('"')
            except s3.exceptions.ClientError:
                pass
            raise PointerConflict(
                f"CONFLICT: {POINTER_KEY} 条件写被拒(code={code})，未写入。当前指针 ETag={live_etag}",
                live_etag=live_etag,
            ) from exc
        raise
    return (resp.get("ETag") or "").strip('"')


def _current_pointer_etag(bucket):
    """线上指针 ETag；指针不存在返回 None（对齐 pointer.get_pointer 的 404 归一）。"""
    try:
        got = s3.get_object(Bucket=bucket, Key=POINTER_KEY)
    except s3.exceptions.ClientError as exc:  # noqa: UP038
        code = (exc.response.get("Error") or {}).get("Code", "")
        if code in ("404", "NoSuchKey", "NotFound"):
            return None
        raise
    return (got.get("ETag") or "").strip('"')


def _resolve_release(bucket, run_id, revision, release_prefix=None):
    """读该 run 的 release.json（publish/assemble.py 产物链）。

    返回 (prefix, release_dict)；找不到/不可解析返回 (None, 原因字符串)。
    revision 未指定时列出该 run 已发布 revision 取字典序最大者；
    release_prefix 显式指定时直接使用（对齐 pointer.py 的 --release-prefix 读法）。
    """
    expected_root = f"{RUNS_ROOT.rstrip('/')}/{run_id}"
    if release_prefix:
        candidate = str(release_prefix).strip("/")
        expected = f"{expected_root}/{revision}" if revision else None
        # A caller may select a revision only within the requested run.  This
        # prevents a stale/cross-run release prefix from becoming current.
        if expected and candidate != expected:
            return None, (f"release_prefix must equal {expected!r}; got {candidate!r}")
        if not candidate.startswith(expected_root + "/"):
            return None, (f"release_prefix escapes requested run {run_id!r}: {candidate!r}")
        prefixes = [candidate]
    elif revision:
        prefixes = [f"{RUNS_ROOT.rstrip('/')}/{run_id}/{revision}"]
    else:
        resp = s3.list_objects_v2(Bucket=bucket, Prefix=f"{RUNS_ROOT.rstrip('/')}/{run_id}/",
                                  Delimiter="/")
        found = sorted(p["Prefix"].rstrip("/") for p in resp.get("CommonPrefixes", []))
        if not found:
            return None, (f"RunBundle 产物链缺失: s3://{bucket}/{RUNS_ROOT}/{run_id}/ 下无已发布 "
                          f"revision 前缀（assemble.py 布局 {RUNS_ROOT}/<run_id>/<revision>/release.json）")
        prefixes = [found[-1]]
    prefix = prefixes[0]
    key = f"{prefix}/release.json"
    try:
        raw = s3.get_object(Bucket=bucket, Key=key)["Body"].read()
    except s3.exceptions.ClientError as exc:  # noqa: UP038
        code = (exc.response.get("Error") or {}).get("Code", "")
        if code in ("404", "NoSuchKey", "NotFound"):
            return None, f"release.json 缺失: s3://{bucket}/{key}"
        raise
    try:
        return prefix, json.loads(raw)
    except ValueError as exc:
        return None, f"release.json 不可解析: s3://{bucket}/{key}: {exc}"


def _maybe_switch_pointer(bucket, run_id, revision, release_prefix=None):
    """ClaimGate PASS 才 CAS 切指针；否则返回带原因的未切换状态。"""
    prefix, release = _resolve_release(bucket, run_id, revision, release_prefix)
    if prefix is None:
        return {"pointer_switched": False, "claim_gate_state": None,
                "release_key": None, "reason": release}
    gate_state = (release.get("claim_gate") or {}).get("state")
    release_key = f"{prefix}/release.json"
    if gate_state != "PASS":
        return {"pointer_switched": False, "claim_gate_state": gate_state,
                "release_key": release_key,
                "reason": f"claim_gate.state={gate_state!r} != PASS：按发布纪律不切指针"}
    release_run_id = release.get("run_id")
    release_revision = release.get("revision")
    release_prefix_value = release.get("artifact_prefix")
    if release_run_id is not None and str(release_run_id) != str(run_id):
        return {"pointer_switched": False, "claim_gate_state": gate_state,
                "release_key": release_key,
                "reason": "release.json run_id does not match requested run_id"}
    if revision is not None and release_revision is not None \
            and str(release_revision) != str(revision):
        return {"pointer_switched": False, "claim_gate_state": gate_state,
                "release_key": release_key,
                "reason": "release.json revision does not match requested revision"}
    if release_prefix_value is not None and str(release_prefix_value).rstrip("/") != prefix:
        return {"pointer_switched": False, "claim_gate_state": gate_state,
                "release_key": release_key,
                "reason": "release.json artifact_prefix does not match release key"}
    fields = {
        "run_id": run_id,
        "revision": revision or release_revision,
        "artifact_prefix": prefix,
        "manifest_sha256": release.get("manifest_sha256"),
    }
    if not all(fields.values()):
        return {"pointer_switched": False, "claim_gate_state": gate_state,
                "release_key": release_key,
                "reason": f"release.json 缺指针必填字段: {fields}"}
    body = _pointer_body(**fields)
    etag = _current_pointer_etag(bucket)
    if etag is None:
        new_etag = _put_pointer_conditional(bucket, body, if_none_match="*")
    else:
        new_etag = _put_pointer_conditional(bucket, body, if_match=etag)
    return {"pointer_switched": True, "claim_gate_state": gate_state,
            "release_key": release_key, "pointer": fields,
            "previous_etag": etag, "etag": new_etag}


def _switch_pointer_guarded(bucket, ctx, job_id, run_id, revision, release_prefix=None):
    """指针切换收容层：任何失败不翻转 job 成功态，但 finalize_status.json 必须落 S3。"""
    try:
        status = _maybe_switch_pointer(bucket, run_id, revision, release_prefix)
    except Exception as exc:  # noqa: BLE001
        status = {"pointer_switched": False, "claim_gate_state": None, "release_key": None,
                  "reason": f"pointer_switch_error: {exc!r}"}
        log_event("finalize", ctx=ctx, event="pointer_error", level="ERROR",
                  job_id=job_id, run_id=run_id, error=repr(exc)[:500])
    status_doc = dict(status)
    status_doc.update({"schema": FINALIZE_STATUS_SCHEMA, "job_id": job_id, "run_id": run_id})
    try:
        s3.put_object(
            Bucket=bucket, Key=f"published/runs/{run_id}/finalize_status.json",
            Body=(json.dumps(status_doc, ensure_ascii=False, indent=2) + "\n").encode("utf-8"),
            ContentType="application/json", CacheControl="no-cache",
        )
    except Exception as exc:  # noqa: BLE001
        log_event("finalize", ctx=ctx, event="finalize_status_write_error", level="ERROR",
                  job_id=job_id, run_id=run_id, error=repr(exc)[:500])
    log_event("finalize", ctx=ctx,
              event="pointer_switched" if status.get("pointer_switched") else "pointer_not_switched",
              job_id=job_id, run_id=run_id,
              claim_gate_state=status.get("claim_gate_state"), reason=status.get("reason"))
    return status


def handler(event, ctx):
    job_id = event["job_id"]
    run_id = event.get("run_id") or job_id
    revision = event.get("revision") or "r0001"
    bucket = _bucket()
    try:
        s3.copy_object(
            Bucket=bucket, Key=f"media/{job_id}.mp4",
            CopySource={"Bucket": bucket, "Key": f"staging/{job_id}/output.mp4"},
        )
        events_raw = s3.get_object(Bucket=bucket, Key=f"staging/{job_id}/events.json")["Body"].read()
        manifest = {
            "schema": "run_manifest/v1",
            "run_id": run_id,
            "revision": revision,
            "job_id": job_id,
            "input_key": event.get("input_key"),
            "input_sha256": event.get("input_sha256"),
            "config_sha256": event.get("config_sha256"),
            "code_sha": event.get("code_sha"),
            "artifacts": {
                "video": f"media/{job_id}.mp4",
                "events": f"media/{job_id}.json",
            },
        }
        manifest_raw = (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        s3.put_object(Bucket=bucket, Key=f"media/{job_id}.json", Body=events_raw,
                      ContentType="application/json")
        s3.put_object(Bucket=bucket, Key=f"published/runs/{run_id}/manifest.json",
                      Body=manifest_raw, ContentType="application/json",
                      CacheControl="no-cache")
        events = json.loads(events_raw)
        ddb.Table(TABLE).update_item(
            Key={"job_id": job_id},
            UpdateExpression=("SET #s = :s, video_url = :v, events_url = :e, "
                              "manifest_url = :m, manifest_sha256 = :ms, "
                              "run_id = :run, events = :ev"),
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={
                ":s": "DONE",
                ":v": f"/media/{job_id}.mp4",
                ":e": f"/media/{job_id}.json",
                ":m": f"/published/runs/{run_id}/manifest.json",
                ":ms": __import__("hashlib").sha256(manifest_raw).hexdigest(),
                ":run": run_id,
                ":ev": _ddb_safe(events if isinstance(events, list) else events.get("events", [])),
            },
        )
        log_event("finalize", ctx=ctx, event="done", job_id=job_id, run_id=run_id,
                  manifest_sha256=__import__("hashlib").sha256(manifest_raw).hexdigest())
        # P0-5：ClaimGate PASS 才 CAS 切 published/current.json；失败不吞 job 成功态，
        # 但 published/runs/{run_id}/finalize_status.json 状态记录必须落 S3。
        pointer_status = _switch_pointer_guarded(
            bucket, ctx, job_id, run_id,
            revision=revision, release_prefix=event.get("release_prefix"),
        )
        return {"job_id": job_id, "run_id": run_id, "status": "DONE",
                "pointer_switched": bool(pointer_status.get("pointer_switched"))}
    except Exception as e:  # noqa: BLE001
        ddb.Table(TABLE).update_item(
            Key={"job_id": job_id},
            UpdateExpression="SET #s = :s, #error = :e, run_id = :run",
            ExpressionAttributeNames={"#s": "status", "#error": "error"},
            ExpressionAttributeValues={":s": "FAILED", ":e": repr(e)[:500], ":run": run_id},
        )
        log_event("finalize", ctx=ctx, event="failed", level="ERROR", job_id=job_id,
                  run_id=run_id, error=repr(e)[:500])
        raise
