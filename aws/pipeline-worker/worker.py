"""Fargate 渲染 worker（Step Functions WAIT_FOR_TASK_TOKEN 回调契约）。

职责（cloud-demo 模式）：
  1. SSM 解析站点桶 → 下载 /raw/{job}.mp4
  2. 事件源（P0-4 修复）：
     - 任务输入带 run_id + revision（RUN_ID/REVISION 环境变量显式注入）→ 读 run 作用域 RunBundle 事件产物，
       布局遵循 publish/assemble.py：s3://{bucket}/{RUNS_ROOT}/{run_id}/{revision}/events.json
       （revision 缺失即显式失败退出，不猜 latest）。找不到即显式失败退出
       （非零码 + send_task_failure），绝不静默回落全局——一次成功渲染必须证明"该输入被分析"。
     - 任务输入无 run_id → 兼容旧全局路径 bus/default/events.json，日志标注 legacy-global。
     真实事件才烧录字幕；无事件只烧"云端管线演示"横幅与时间码，绝不编造事件。
  3. ffmpeg 渲染（CPU-only：drawtext/ffmpeg，无任何 CV/模型推理——五处强制修改令）→
     上传 /staging/{job}/output.mp4 + events.json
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
RUN_ID_EXPLICIT = bool(os.environ.get("RUN_ID"))  # 任务输入是否显式携带 run_id（区分 run 作用域 / legacy）
RUN_ID = os.environ.get("RUN_ID") or JOB_ID
REVISION = os.environ.get("REVISION") or None
INPUT_KEY = os.environ.get("INPUT_KEY", "")
TASK_TOKEN = os.environ.get("TASK_TOKEN", "")
MODE = os.environ.get("PIPELINE_MODE", "cloud-demo")
BUCKET_PARAM = os.environ.get("SITE_BUCKET_PARAM", "/nbaws/site/bucket")
CONFIG_SHA256 = os.environ.get("CONFIG_SHA256") or None
CODE_SHA = os.environ.get("CODE_SHA") or None
INPUT_SHA256 = os.environ.get("INPUT_SHA256") or None

# RunBundle 布局根（publish/assemble.py DEFAULT_PREFIX=awsbatch/runs/<run_id>/<revision>）
RUNS_ROOT = os.environ.get("RUNS_ROOT", "awsbatch/runs")
LEGACY_EVENTS_KEY = "bus/default/events.json"


def log(msg):
    print(json.dumps({"service": "nbaws-worker", "stage": "render", "event": "log",
                      "job_id": JOB_ID, "run_id": RUN_ID, "message": msg},
                     ensure_ascii=False), flush=True)


def events_from_doc(raw):
    """事件产物形状归一：list 或 {"events": [...]} 两种都接受。

    CV 管线事件(detect_events 产物)的 t 是时间窗 [start, end] 而非标量;
    渲染层只需要起点与持续时长,在此统一转平(float(t[0]) / dur=t[-1]-t[0]),
    并给 label 补 type 兜底(make/block/... 也可入字幕)。2026-10-10 smoke 实测。
    """
    doc = json.loads(raw)
    evs = list(doc.get("events") or []) if isinstance(doc, dict) else list(doc or [])
    out = []
    for ev in evs:
        if not isinstance(ev, dict):
            continue
        t = ev.get("t", 0)
        if isinstance(t, (list, tuple)) and t:
            start = float(t[0])
            dur = max(0.1, float(t[-1]) - start) if len(t) > 1 else 2.0
            ev = {**ev, "t": start, "dur": dur}
        elif isinstance(t, (int, float)):
            ev = {**ev, "t": float(t)}
        out.append(ev)
    return out


def _is_events_artifact(key):
    """宽松识别该前缀下的事件产物（events.json / events_v2.json / 子目录 events-*.json 等）。"""
    name = key.rsplit("/", 1)[-1]
    return name.endswith(".json") and "events" in name


def resolve_run_events_key(bucket, run_id, revision):
    """解析 run 作用域事件产物 key（publish/assemble.py RunBundle 布局）。

    候选前缀：显式 revision 用 {root}/{run_id}/{revision}。每个前缀下先试 events.json，
    再接受该前缀下文件名含 events 的其他 .json 产物（防命名差异）。全部落空抛
    FileNotFoundError——由调用方显式失败退出，绝不静默回落全局 bus。
    """
    roots = list(dict.fromkeys((RUNS_ROOT.rstrip("/"), "runs")))
    tried = []
    for root in roots:
        base = f"{root}/{run_id}"
        if not revision:
            raise ValueError("REVISION is required for a run-scoped worker task")
        prefixes = [f"{base}/{revision}"]
        for prefix in prefixes:
            candidates = [f"{prefix}/events.json"]
            listing = s3.list_objects_v2(Bucket=bucket, Prefix=f"{prefix}/")
            candidates += [o["Key"] for o in listing.get("Contents", [])
                           if _is_events_artifact(o["Key"]) and o["Key"] not in candidates]
            for key in candidates:
                tried.append(key)
                try:
                    return key, s3.get_object(Bucket=bucket, Key=key)["Body"].read()
                except s3.exceptions.NoSuchKey:
                    continue
    raise FileNotFoundError(
        f"run-scoped events.json not found for run_id={run_id} revision={revision} "
        f"(tried {len(tried)} candidate keys: {tried}). 任务输入携带 run_id，按纪律拒绝静默回落全局 "
        f"{LEGACY_EVENTS_KEY}——一次成功渲染必须证明\"该输入被分析\"。"
        f"请先用 publish/assemble.py 把该 run 产物发布到 {RUNS_ROOT}/{run_id}/<revision>/。"
    )


def main():
    if RUN_ID_EXPLICIT and not REVISION:
        raise ValueError("REVISION is required whenever RUN_ID is supplied")
    bucket = ssm.get_parameter(Name=BUCKET_PARAM)["Parameter"]["Value"]
    tmp = tempfile.mkdtemp(prefix=f"nbaws-worker-{JOB_ID}-")
    log(f"workdir={tmp} (preserved for container-lifetime diagnostics)")
    inp = os.path.join(tmp, "in.mp4")
    out = os.path.join(tmp, "out.mp4")
    s3.download_file(bucket, INPUT_KEY or f"raw/{JOB_ID}.mp4", inp)
    log(f"downloaded {INPUT_KEY}")

    # 事件字幕（真实事件才烧录；缺失绝不编造）
    events = []
    events_source = None
    if RUN_ID_EXPLICIT:
        try:
            events_key, events_raw = resolve_run_events_key(bucket, RUN_ID, REVISION)
        except FileNotFoundError as exc:
            log(f"RUN_SCOPED_EVENTS_MISSING: {exc}")
            raise
        events = events_from_doc(events_raw)
        events_source = events_key
        log(f"run-scoped events loaded: s3://{bucket}/{events_key} ({len(events)} events)")
    else:
        log(f"no RUN_ID in task input — legacy-global event source ({LEGACY_EVENTS_KEY})")
        try:
            events = events_from_doc(
                s3.get_object(Bucket=bucket, Key=LEGACY_EVENTS_KEY)["Body"].read()
            )
            events_source = LEGACY_EVENTS_KEY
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
        label = str(ev.get("label") or ev.get("kind") or ev.get("type") or "")[:38]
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
                  Body=json.dumps({"events": events, "mode": MODE, "events_source": events_source},
                                  ensure_ascii=False),
                  ContentType="application/json")
    manifest = {
        "schema": "run_manifest/v1",
        "run_id": RUN_ID,
        "job_id": JOB_ID,
        "input_key": INPUT_KEY or f"raw/{JOB_ID}.mp4",
        "events_source": events_source,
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
