"""Step Functions 收口：staging → media 搬运 + DynamoDB 状态 DONE。

worker 上传 /staging/{job}/output.mp4 与 events.json；本函数转正到 /media/ 并更新任务。
"""
import json
import os

import boto3

from observability import log_event

s3 = boto3.client("s3")
ssm = boto3.client("ssm")
ddb = boto3.resource("dynamodb")

TABLE = os.environ["JOBS_TABLE"]
_BUCKET_PARAM = os.environ.get("SITE_BUCKET_PARAM", "/nbaws/site/bucket")


def _bucket() -> str:
    return ssm.get_parameter(Name=_BUCKET_PARAM)["Parameter"]["Value"]


def handler(event, ctx):
    job_id = event["job_id"]
    run_id = event.get("run_id") or job_id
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
                ":ev": events if isinstance(events, list) else events.get("events", []),
            },
        )
        log_event("finalize", ctx=ctx, event="done", job_id=job_id, run_id=run_id,
                  manifest_sha256=__import__("hashlib").sha256(manifest_raw).hexdigest())
        return {"job_id": job_id, "run_id": run_id, "status": "DONE"}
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
