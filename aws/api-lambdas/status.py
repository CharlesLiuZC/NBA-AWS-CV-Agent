"""GET /api/jobs/{job_id}：任务状态 + 成片/事件 URL（经 CloudFront /media/ 分发）。"""
import json
import os

import boto3

from observability import log_event

ddb = boto3.resource("dynamodb")
TABLE = os.environ["JOBS_TABLE"]


def handler(event, ctx):
    job_id = (event.get("pathParameters") or {}).get("job_id")
    if not job_id:
        return {"statusCode": 400, "body": json.dumps({"error": "job_id required"})}
    item = ddb.Table(TABLE).get_item(Key={"job_id": job_id}).get("Item")
    if not item:
        return {"statusCode": 404, "body": json.dumps({"error": "not found"})}
    out = {
        "job_id": job_id,
        "run_id": item.get("run_id") or job_id,
        "revision": item.get("revision") or "r0001",
        "status": item.get("status", "UNKNOWN"),
        "created_at": item.get("created_at"),
        "expires_at": item.get("expires_at"),
        "config_sha256": item.get("config_sha256"),
        "code_sha": item.get("code_sha"),
        "input_sha256": item.get("input_sha256"),
        "video_url": item.get("video_url"),
        "events_url": item.get("events_url"),
        "manifest_url": item.get("manifest_url"),
        "manifest_sha256": item.get("manifest_sha256"),
        "events": item.get("events", []),
        "error": item.get("error") or item.get("err"),
    }
    log_event("status", ctx=event.get("requestContext"), event="read",
              job_id=job_id, run_id=out["run_id"], status=out["status"])
    return {"statusCode": 200, "body": json.dumps(out, ensure_ascii=False)}
