# -*- coding: utf-8 -*-
"""打包 entry.tgz(eval_sm.py+split.json) 上传 S3, 并提交 SageMaker 评测 Training Job。
输出 job name 存 submit_result.json 供轮询。"""
import io
import json
import os
import tarfile
import time
from pathlib import Path

import boto3

HERE = Path(__file__).parent
BUCKET = "nba-hackathon-489230204058-team41"
PREFIX = "basketjev"
ROLE = "arn:aws:iam::489230204058:role/NBAHackathonWorkloadRole"
IMAGE = ("763104351884.dkr.ecr.us-east-1.amazonaws.com/pytorch-training:"
         "2.6.0-gpu-py312-cu126-ubuntu22.04-sagemaker")
INSTANCE = "ml.g5.xlarge"

sess = boto3.Session(profile_name="nba", region_name="us-east-1")
s3 = sess.client("s3")
sm = sess.client("sagemaker")

# 1) 拉 split.json
split_local = HERE / "_split.json"
s3.download_file(BUCKET, f"{PREFIX}/split.json", str(split_local))

# 2) entry.tgz (LF 行尾)
entry_py = (HERE / "eval_sm.py").read_text(encoding="utf-8").replace("\r\n", "\n")
entry_sh = (HERE / "train.sh").read_text(encoding="utf-8").replace("\r\n", "\n")
buf = io.BytesIO()
with tarfile.open(fileobj=buf, mode="w:gz") as tf:
    for name, data in (("eval_sm.py", entry_py.encode("utf-8")),
                       ("train.sh", entry_sh.encode("utf-8")),
                       ("split.json", split_local.read_bytes())):
        ti = tarfile.TarInfo(name)
        ti.size = len(data)
        ti.mtime = int(time.time())
        tf.addfile(ti, io.BytesIO(data))
s3.put_object(Bucket=BUCKET, Key=f"{PREFIX}/entry/entry.tgz", Body=buf.getvalue())
print("entry.tgz uploaded,", len(buf.getvalue()), "bytes")

# 3) 提交 job
job = f"basketjev-eval-{time.strftime('%Y%m%d-%H%M%S')}"
resp = sm.create_training_job(
    TrainingJobName=job,
    AlgorithmSpecification={"TrainingImage": IMAGE, "TrainingInputMode": "File"},
    RoleArn=ROLE,
    InputDataConfig=[
        {"ChannelName": "training",
         "DataSource": {"S3DataSource": {
             "S3DataType": "S3Prefix",
             "S3Uri": f"s3://{BUCKET}/{PREFIX}/bj_aws_migrate.tgz",
             "S3DataDistributionType": "FullyReplicated"}}},
        {"ChannelName": "code",
         "DataSource": {"S3DataSource": {
             "S3DataType": "S3Prefix",
             "S3Uri": f"s3://{BUCKET}/{PREFIX}/entry/entry.tgz",
             "S3DataDistributionType": "FullyReplicated"}}},
        {"ChannelName": "ckpt",
         "DataSource": {"S3DataSource": {
             "S3DataType": "S3Prefix",
             "S3Uri": f"s3://{BUCKET}/{PREFIX}/ckpt_best/best.pt",
             "S3DataDistributionType": "FullyReplicated"}}},
    ],
    OutputDataConfig={"S3OutputPath": f"s3://{BUCKET}/{PREFIX}/runs/"},
    ResourceConfig={"InstanceType": INSTANCE, "InstanceCount": 1,
                    "VolumeSizeInGB": 30},
    StoppingCondition={"MaxRuntimeInSeconds": 3600},
    HyperParameters={
        "sagemaker_program": "train.sh",
        "sagemaker_submit_directory": f"s3://{BUCKET}/{PREFIX}/entry/entry.tgz",
        "sagemaker_container_log_level": "20",
        "sagemaker_job_name": job,
        "sagemaker_region": "us-east-1",
    },
)
(HERE / "submit_result.json").write_text(json.dumps(
    {"job": job, "arn": resp["TrainingJobArn"], "ts": time.time()}, indent=1))
print("SUBMITTED:", job)
print(resp["TrainingJobArn"])
