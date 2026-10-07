"""Fargate 渲染 worker（Step Functions WAIT_FOR_TASK_TOKEN 回调契约）。

职责（cloud-demo 模式）：
  1. SSM 解析站点桶 → 下载 /raw/{job}.mp4
  2. 读取 bus/default/events.json（若我们本地产线已上传：真实事件字幕烧录；
     若无 → 只烧"云端管线演示"横幅与时间码，绝不编造事件）
  3. ffmpeg 渲染 → 上传 /staging/{job}/output.mp4 + events.json
  4. send_task_success(TASK_TOKEN)（无 token 时本地调试直通）

full 模式（P2 集成）：本地 4070 全链（FTv4 → 事件 → overlay-DSL → narrate）产物
直接上传 /staging，worker 仅搬运+回调——保证比赛日渲染质量与速度。
"""
import json
import os
import subprocess
import sys
import tempfile
import hashlib

import boto3

s3 = boto3.client("s3")
ssm = boto3.client("ssm")
sfn = boto3.client("stepfunctions")

JOB_ID = os.environ.get("JOB_ID", "local-debug")
RUN_ID = os.environ.get("RUN_ID", JOB_ID)
INPUT_KEY = os.environ.get("INPUT_KEY", "")
TASK_TOKEN = os.environ.get("TASK_TOKEN", "")
MODE = os.environ.get("PIPELINE_MODE", "cloud-demo")
BUCKET_PARAM = os.environ.get("SITE_BUCKET_PARAM", "/nbaws/site/bucket")
CONFIG_SHA256 = os.environ.get("CONFIG_SHA256") or None
CODE_SHA = os.environ.get("CODE_SHA") or None
INPUT_SHA256 = os.environ.get("INPUT_SHA256") or None


def log(msg):
    print(json.dumps({"service": "nbaws-worker", "stage": "render", "event": "log",
                      "job_id": JOB_ID, "run_id": RUN_ID, "message": msg},
                     ensure_ascii=False), flush=True)


def main():
    bucket = ssm.get_parameter(Name=BUCKET_PARAM)["Parameter"]["Value"]
    tmp = tempfile.mkdtemp(prefix=f"nbaws-worker-{JOB_ID}-")
    log(f"workdir={tmp} (preserved for container-lifetime diagnostics)")
    inp = os.path.join(tmp, "in.mp4")
    out = os.path.join(tmp, "out.mp4")
    s3.download_file(bucket, INPUT_KEY or f"raw/{JOB_ID}.mp4", inp)
    log(f"downloaded {INPUT_KEY}")

    # 事件字幕（真实事件才烧录；缺失绝不编造）
    events = []
    try:
        events = json.loads(
            s3.get_object(Bucket=bucket, Key="bus/default/events.json")["Body"].read()
        )
    except s3.exceptions.NoSuchKey:
        log("no events.json — demo banner only")

    filters = [
        f"drawtext=text='Broadcast Code 12 · cloud pipeline ({MODE})':"
        f"x=24:y=24:fontsize=22:fontcolor=white@0.85:box=1:boxcolor=black@0.55:boxborderw=8:"
        f"fontfile=/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        f"drawtext=text='{{pts\\:hms}}':x=w-tw-24:y=24:fontsize=20:"
        f"fontcolor=white@0.9:box=1:boxcolor=black@0.55:boxborderw=6:"
        f"fontfile=/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    ]
    for ev in events[:40]:
        t = float(ev.get("t", 0))
        label = str(ev.get("label") or ev.get("kind", ""))[:38]
        if not label:
            continue
        filters.append(
            f"drawtext=text='{label}':x=24:y=h-80:fontsize=26:fontcolor=#FFD24A:"
            f"enable='between(t,{t:.2f},{t + min(2.5, float(ev.get('dur', 2))) :.2f})':"
            f"fontfile=/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
        )

    cmd = ["ffmpeg", "-y", "-i", inp, "-vf", ",".join(filters),
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
           "-c:a", "aac", "-movflags", "+faststart", out]
    subprocess.run(cmd, check=True, capture_output=True)
    log("rendered")

    s3.upload_file(out, bucket, f"staging/{JOB_ID}/output.mp4",
                   ExtraArgs={"ContentType": "video/mp4"})
    s3.put_object(Bucket=bucket, Key=f"staging/{JOB_ID}/events.json",
                  Body=json.dumps({"events": events, "mode": MODE}, ensure_ascii=False),
                  ContentType="application/json")
    manifest = {
        "schema": "run_manifest/v1",
        "run_id": RUN_ID,
        "job_id": JOB_ID,
        "input_key": INPUT_KEY or f"raw/{JOB_ID}.mp4",
        "input_sha256": INPUT_SHA256,
        "config_sha256": CONFIG_SHA256,
        "code_sha": CODE_SHA,
        "producer": "fargate-worker",
        "producer_version": CODE_SHA,
        "mode": MODE,
    }
    manifest_raw = (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    s3.put_object(Bucket=bucket, Key=f"staging/{JOB_ID}/manifest.json", Body=manifest_raw,
                  ContentType="application/json", CacheControl="no-cache",
                  Metadata={"run-id": RUN_ID, "manifest-sha256": hashlib.sha256(manifest_raw).hexdigest()})
    log("uploaded staging; local workdir preserved")

    if TASK_TOKEN:
        sfn.send_task_success(taskToken=TASK_TOKEN, output=json.dumps({"job_id": JOB_ID, "run_id": RUN_ID, "mode": MODE}))
        log("task success sent")
    else:
        log("no TASK_TOKEN (local debug)")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # noqa: BLE001
        if TASK_TOKEN:
            try:
                sfn.send_task_failure(taskToken=TASK_TOKEN, error="WorkerError", cause=repr(e)[:400])
            except Exception:  # noqa: BLE001
                pass
        print(f"[worker] FAILED: {e!r}", file=sys.stderr)
        raise
