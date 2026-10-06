#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SageMaker 最小验证作业:一次实证 ①WorkloadRole 身份 ②GPU 可用 ③Bedrock 白名单模型可调
容器内无 aws cli → 全部用 boto3(容器自带);结果写 /opt/ml/output/data/verify_report.json"""
import json
from pathlib import Path

import boto3

report = {"schema": "sagemaker_probe/v1"}

# ① 身份:应为 NBAHackathonWorkloadRole
try:
    ident = boto3.client("sts", region_name="us-east-1").get_caller_identity()
    report["identity"] = ident["Arn"]
except Exception as e:  # noqa: BLE001
    report["identity"] = f"ERR {type(e).__name__}: {e}"

# ② GPU:nvidia-smi(子进程)
import subprocess  # noqa: E402
try:
    r = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total",
                        "--format=csv,noheader"], capture_output=True, text=True, timeout=30)
    report["gpu"] = (r.stdout or r.stderr).strip()
except Exception as e:  # noqa: BLE001
    report["gpu"] = f"ERR {type(e).__name__}: {e}"

# ③ Bedrock 白名单模型实测(Converse)
br = boto3.client("bedrock-runtime", region_name="us-east-1")
for tag, mid in [("bedrock_claude", "global.anthropic.claude-sonnet-4-6"),
                 ("bedrock_qwen_vl", "qwen.qwen3-vl-235b-a22b")]:
    try:
        r = br.converse(modelId=mid, messages=[{"role": "user", "content": [
            {"text": f"reply with exactly: OK-{tag}"}]}], maxTokens=2000,
            inferenceConfig={"maxTokens": 2000})
        report[tag] = r["output"]["message"]["content"][0]["text"][:100]
    except Exception as e:  # noqa: BLE001
        report[tag] = f"ERR {type(e).__name__}: {str(e)[:200]}"

out = Path("/opt/ml/output/data")
out.mkdir(parents=True, exist_ok=True)
(out / "verify_report.json").write_text(
    json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(report, ensure_ascii=False, indent=1))
