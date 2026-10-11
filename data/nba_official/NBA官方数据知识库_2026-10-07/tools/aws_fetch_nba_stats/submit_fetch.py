# -*- coding: utf-8 -*-
"""NBA官方数据爬取 AWS 发车器(本地跑, profile=nba)。

用法(完整路径 Python):
  D:/anaconda3/python.exe tools/aws_fetch_nba_stats/submit_fetch.py launch          # 传码+发车
  D:/anaconda3/python.exe tools/aws_fetch_nba_stats/submit_fetch.py status [job名]  # 状态
  D:/anaconda3/python.exe tools/aws_fetch_nba_stats/submit_fetch.py tail [job名]    # 日志尾

实例: ml.m5.xlarge(CPU,~$0.23/h) × MaxRuntime 5400s ≈ ≤$0.35。
产物: s3://nba-hackathon-766815611718-team41/awsbatch/nba_stats_fetch/_out/nba_stats_fetch/
"""
import sys
import time
from pathlib import Path

BUCKET = "nba-hackathon-766815611718-team41"
PREFIX = "awsbatch/nba_stats_fetch"
CODE_PREFIX = f"{PREFIX}/_code"
ROLE = "arn:aws:iam::766815611718:role/NBAHackathonWorkloadRole"
IMAGE = ("763104351884.dkr.ecr.us-east-1.amazonaws.com/"
         "pytorch-training:2.1.0-gpu-py310-cu121-ubuntu20.04-sagemaker")
JOB_FILE = Path(__file__).parent / "_last_job.txt"
LOCAL_CODE = Path(__file__).parent


def boto(service):
    import boto3
    return boto3.Session(profile_name="nba", region_name="us-east-1").client(service)


def upload_code():
    s3 = boto("s3")
    n = 0
    for f in sorted(LOCAL_CODE.rglob("*")):
        if f.is_dir() or f.suffix in (".pyc",) or "__pycache__" in f.parts or f.name.startswith("_last_job"):
            continue
        key = f"{CODE_PREFIX}/{f.name}"
        s3.upload_file(str(f), BUCKET, key)
        n += 1
        print(f"  ↑ {key} ({f.stat().st_size}B)")
    print(f"代码上传完成 {n} 文件")


def latest_job():
    if JOB_FILE.exists():
        return JOB_FILE.read_text().strip()
    sm = boto("sagemaker")
    jobs = sm.list_training_jobs(SortBy="CreationTime", SortOrder="Descending",
                                 NameContains="nbastats")["TrainingJobSummaries"]
    return jobs[0]["TrainingJobName"] if jobs else None


def launch():
    upload_code()
    job = "nbaws-nbastats-fetch-" + time.strftime("%m%d-%H%M%S")
    boto("sagemaker").create_training_job(
        TrainingJobName=job,
        RoleArn=ROLE,
        AlgorithmSpecification={
            "TrainingInputMode": "File",
            "TrainingImage": IMAGE,
        },
        InputDataConfig=[
            {"ChannelName": "code",
             "DataSource": {"S3DataSource": {
                 "S3DataType": "S3Prefix",
                 "S3Uri": f"s3://{BUCKET}/{CODE_PREFIX}/",
                 "S3DataDistributionType": "FullyReplicated"}}},
        ],
        OutputDataConfig={"S3OutputPath": f"s3://{BUCKET}/{PREFIX}/_out/"},
        ResourceConfig={"InstanceType": "ml.m5.xlarge",
                        "InstanceCount": 1, "VolumeSizeInGB": 30},
        StoppingCondition={"MaxRuntimeInSeconds": 5400},
        Environment={"SAGEMAKER_PROGRAM": "/opt/ml/input/data/code/aws_fetch_entry.py",
                     "SAGEMAKER_SUBMIT_DIRECTORY": "/opt/ml/input/data/code"},
    )
    JOB_FILE.write_text(job)
    print(f"已发车: {job}")
    print(f"状态: python {sys.argv[0]} status")
    print(f"日志: aws logs tail /aws/sagemaker/TrainingJobs --log-stream-name-prefix {job} "
          f"--profile nba --region us-east-1")


def status(job=None):
    job = job or latest_job()
    if not job:
        sys.exit("无作业记录")
    d = boto("sagemaker").describe_training_job(TrainingJobName=job)
    print(f"{job}: {d['TrainingJobStatus']}"
          f"{' / ' + d.get('FailureReason', '') if d.get('FailureReason') else ''}")
    print(f"  起止: {d.get('TrainingStartTime', '-')} → {d.get('TrainingEndTime', '-')}")
    print(f"  输出: {d['OutputDataConfig']['S3OutputPath']}")


def tail(job=None):
    job = job or latest_job()
    if not job:
        sys.exit("无作业记录")
    logs = boto("logs")
    streams = logs.describe_log_streams(
        logGroupName="/aws/sagemaker/TrainingJobs",
        logStreamNamePrefix=job,
        orderBy="LogStreamName", descending=True, limit=1)["logStreams"]
    if not streams:
        sys.exit("暂无日志流(作业可能还在 Stopping/Pending)")
    sid = streams[0]["logStreamName"]
    ev = logs.get_log_events(logGroupName="/aws/sagemaker/TrainingJobs",
                             logStreamName=sid, startFromHead=False, limit=200)
    for e in ev["events"][-60:]:
        print(e["message"].rstrip())


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "launch"
    {"launch": launch, "status": status, "tail": tail}[cmd](*sys.argv[2:])
