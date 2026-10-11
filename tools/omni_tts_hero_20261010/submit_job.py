#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""提交 Qwen-Omni TTS 渲染 SageMaker 任务(复刻 basketjev-eval 已验证管线: DLC 2.6 镜像
+ sagemaker_program/sagemaker_submit_directory 入口 + WorkloadRole + g5.xlarge)。

用法: python submit_job.py            # 打包上传+发车+盯到终态
      python submit_job.py --status <job_name>
"""
import boto3
import io
import sys
import tarfile
import time
from pathlib import Path

BUCKET = "nba-hackathon-489230204058-team41"
ROLE = "arn:aws:iam::489230204058:role/NBAHackathonWorkloadRole"
IMAGE = "763104351884.dkr.ecr.us-east-1.amazonaws.com/pytorch-training:2.6.0-gpu-py312-cu126-ubuntu22.04-sagemaker"
HERE = Path(__file__).resolve().parent
ENTRY_DIR = HERE / "entry"
MODEL_PREFIX = "awsbatch/model/qwen25_omni_7b/"
OUTPUT_PATH = f"s3://{BUCKET}/omni_tts/runs/"


def session():
    return boto3.Session(profile_name="nba", region_name="us-east-1")


def upload_submit_tgz(s3) -> str:
    """入口三件套打 tgz 上传，返回 sagemaker_submit_directory URI。

    两次踩坑实录: ①通道前缀里放 entry.tgz 不会被解开(v1 任务 Failed)；
    ②三文件平铺进通道前缀也不会出现在 /opt/ml/code(v2 任务 Failed)——正解=
    复刻 basketjev 模式: sagemaker_program=train.sh + sagemaker_submit_directory
    指向 S3 tgz，toolkit 下载解开到 /opt/ml/code。
    """
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        for name in ("train.sh", "tts_render.py", "script.json"):
            p = ENTRY_DIR / name
            ti = tf.gettarinfo(str(p), arcname=name)
            ti.mode = 0o755
            with open(p, "rb") as f:
                tf.addfile(ti, f)
    key = "omni_tts/hero/submit/entry.tgz"
    s3.put_object(Bucket=BUCKET, Key=key, Body=buf.getvalue(), ContentType="application/x-tar")
    print(f"submit tgz uploaded: s3://{BUCKET}/{key}")
    return f"s3://{BUCKET}/{key}"


def submit() -> str:
    s3 = session().client("s3")
    sm = session().client("sagemaker")
    submit_dir = upload_submit_tgz(s3)

    name = f"nbaws-omni-tts-hero-v1-{time.strftime('%H%M%S')}"
    sm.create_training_job(
        TrainingJobName=name,
        AlgorithmSpecification={
            "TrainingImage": IMAGE,
            "TrainingInputMode": "File",
        },
        RoleArn=ROLE,
        InputDataConfig=[
            {"ChannelName": "model",
             "DataSource": {"S3DataSource": {"S3DataType": "S3Prefix",
                                             "S3Uri": f"s3://{BUCKET}/{MODEL_PREFIX}",
                                             "S3DataDistributionType": "FullyReplicated"}}},
        ],
        OutputDataConfig={"S3OutputPath": OUTPUT_PATH},
        HyperParameters={
            "sagemaker_program": "train.sh",
            "sagemaker_submit_directory": submit_dir,
            "sagemaker_region": "us-east-1",
            "sagemaker_container_log_level": "20",
        },
        Environment={"PYTHONUNBUFFERED": "1"},
        ResourceConfig={
            "InstanceType": "ml.g5.xlarge",
            "InstanceCount": 1,
            "VolumeSizeInGB": 50,
        },
        StoppingCondition={"MaxRuntimeInSeconds": 3600},
    )
    print(f"job submitted: {name}")
    return name


def watch(name: str):
    sm = session().client("sagemaker")
    while True:
        d = sm.describe_training_job(TrainingJobName=name)
        status = d["TrainingJobStatus"]
        sec = d.get("SecondaryStatusTransitions", [{}])[-1]
        print(f"[{time.strftime('%H:%M:%S')}] {status}/{sec.get('Status','')} "
              f"sec={int(time.time() - d['CreationTime'].timestamp())}", flush=True)
        if status in ("Completed", "Failed", "Stopped"):
            if status != "Completed":
                print("FailureReason:", d.get("FailureReason"))
            print("ModelArtifacts:", d.get("ModelArtifacts", {}).get("S3ModelArtifacts"))
            return status
        time.sleep(60)


if __name__ == "__main__":
    if "--status" in sys.argv:
        name = sys.argv[sys.argv.index("--status") + 1]
    else:
        name = submit()
    watch(name)
