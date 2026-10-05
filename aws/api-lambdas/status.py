"""GET /api/jobs/{job_id}：任务状态 + 成片/事件 URL（经 CloudFront /media/ 分发）。"""
import json
import os

import boto3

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
        "status": item.get("status", "UNKNOWN"),
        "created_at": item.get("created_at"),
        "video_url": item.get("video_url"),
        "events_url": item.get("events_url"),
        "events": item.get("events", []),
        "error": item.get("error") or item.get("err"),
    }
    return {"statusCode": 200, "body": json.dumps(out, ensure_ascii=False)}
