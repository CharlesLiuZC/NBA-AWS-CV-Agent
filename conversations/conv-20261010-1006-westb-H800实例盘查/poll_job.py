# -*- coding: utf-8 -*-
"""轮询 SageMaker 评测 job:完成拉报告,失败抓日志尾部。最长 40 分钟。"""
import json
import sys
import time
from pathlib import Path

import boto3

HERE = Path(__file__).parent
job = json.loads((HERE / "submit_result.json").read_text())["job"]
BUCKET = "nba-hackathon-489230204058-team41"

sess = boto3.Session(profile_name="nba", region_name="us-east-1")
sm = sess.client("sagemaker")
s3 = sess.client("s3")
logs = sess.client("logs")

deadline = time.time() + 40 * 60
last = None
while time.time() < deadline:
    d = sm.describe_training_job(TrainingJobName=job)
    st = d["TrainingJobStatus"]
    sec = d.get("SecondaryStatus", "")
    if (st, sec) != last:
        print(f"[{time.strftime('%H:%M:%S')}] {st} / {sec}", flush=True)
        last = (st, sec)
    if st in ("Completed", "Failed", "Stopped"):
        print("FailureReason:", d.get("FailureReason", "-"))
        break
    time.sleep(20)

if st == "Completed":
    prefix = f"basketjev/runs/{job}/output"
    for key in ("bj_test_report.json", "SUCCESS"):
        try:
            s3.download_file(BUCKET, f"{prefix}/{key}", str(HERE / f"_aws_{key}"))
            print("downloaded", key)
        except Exception as e:
            print("no", key, str(e)[:100])
    rep = HERE / "_aws_bj_test_report.json"
    if rep.exists():
        r = json.loads(rep.read_text())
        print("==AWS REPORT==")
        for k in ("n_test", "acc", "macro_f1", "target_top1", "target_top2",
                  "target_mrr", "calibration", "temperature", "run_step"):
            print(f"  {k}: {r.get(k)}")
else:
    # 抓 CloudWatch 日志尾部
    lg = "/aws/sagemaker/TrainingJobs"
    try:
        streams = logs.describe_log_streams(logGroupName=lg,
                                            logStreamNamePrefix=job,
                                            limit=2)
        for s_ in streams.get("logStreams", []):
            ev = logs.get_log_events(logGroupName=lg, logStreamName=s_["logStreamName"],
                                     startFromHead=False, limit=40)
            print(f"==tail {s_['logStreamName']}==")
            for e in ev["events"][-40:]:
                print(e["message"][:220])
    except Exception as e:
        print("log fetch err:", str(e)[:150])
    sys.exit(1)
