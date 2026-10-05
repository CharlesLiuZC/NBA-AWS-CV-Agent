"""Step Functions 收口：staging → media 搬运 + DynamoDB 状态 DONE。

worker 上传 /staging/{job}/output.mp4 与 events.json；本函数转正到 /media/ 并更新任务。
"""
import json
import os

import boto3

s3 = boto3.client("s3")
ssm = boto3.client("ssm")
ddb = boto3.resource("dynamodb")

TABLE = os.environ["JOBS_TABLE"]
_BUCKET_PARAM = os.environ.get("SITE_BUCKET_PARAM", "/nbaws/site/bucket")


def _bucket() -> str:
    return ssm.get_parameter(Name=_BUCKET_PARAM)["Parameter"]["Value"]


def handler(event, ctx):
    job_id = event["job_id"]
    bucket = _bucket()
    try:
        s3.copy_object(
            Bucket=bucket, Key=f"media/{job_id}.mp4",
            CopySource={"Bucket": bucket, "Key": f"staging/{job_id}/output.mp4"},
        )
        events_raw = s3.get_object(Bucket=bucket, Key=f"staging/{job_id}/events.json")["Body"].read()
        s3.put_object(Bucket=bucket, Key=f"media/{job_id}.json", Body=events_raw,
                      ContentType="application/json")
        events = json.loads(events_raw)
        ddb.Table(TABLE).update_item(
            Key={"job_id": job_id},
            UpdateExpression="SET #s = :s, video_url = :v, events_url = :e, events = :ev",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={
                ":s": "DONE",
                ":v": f"/media/{job_id}.mp4",
                ":e": f"/media/{job_id}.json",
                ":ev": events if isinstance(events, list) else events.get("events", []),
            },
        )
        return {"job_id": job_id, "status": "DONE"}
    except Exception as e:  # noqa: BLE001
        ddb.Table(TABLE).update_item(
            Key={"job_id": job_id},
            UpdateExpression="SET #s = :s, #error = :e",
            ExpressionAttributeNames={"#s": "status", "#error": "error"},
            ExpressionAttributeValues={":s": "FAILED", ":e": repr(e)[:500]},
        )
        raise
