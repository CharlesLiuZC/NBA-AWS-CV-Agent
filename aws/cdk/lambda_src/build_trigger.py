"""CodeBuild 触发器（Custom Resource）：StartBuild → 轮询 → cfnresponse。

内嵌 cfnresponse（Code.from_asset 打包的 Lambda 没有内置 cfnresponse 模块）。
仅处理 Create/Update 触发构建；Delete 直接成功（ECR empty_on_delete 兜底清理）。
"""
import json
import logging
import time
import urllib3

import boto3

log = logging.getLogger()
log.setLevel(logging.INFO)
cfn = boto3.client("codebuild")
http = urllib3.PoolManager()

POLL_SEC = 10
MAX_WAIT_SEC = 780  # Lambda 14min 上限内留足 cfnresponse 时间


def _send(event, context, status, reason=""):
    body = {
        "Status": status,
        "Reason": reason or f"See CloudWatch: {context.log_stream_name}",
        "PhysicalResourceId": event.get("PhysicalResourceId") or context.log_stream_name,
        "StackId": event["StackId"],
        "RequestId": event["RequestId"],
        "LogicalResourceId": event["LogicalResourceId"],
    }
    http.request(
        "PUT", event["ResponseURL"], body=json.dumps(body),
        headers={"content-type": "", "content-length": str(len(json.dumps(body)))},
    )


def handler(event, context):
    try:
        if event["RequestType"] == "Delete":
            _send(event, context, "SUCCESS")
            return
        name = event["ResourceProperties"]["ProjectName"]
        build = cfn.start_build(projectName=name)["build"]
        bid = build["id"]
        deadline = time.time() + MAX_WAIT_SEC
        while time.time() < deadline:
            builds = cfn.batch_get_builds(ids=[bid])["builds"]
            status = builds[0]["buildStatus"]
            if status == "SUCCEEDED":
                _send(event, context, "SUCCESS", f"build {bid} succeeded")
                return
            if status in ("FAILED", "FAULT", "TIMED_OUT", "STOPPED"):
                _send(event, context, "FAILED", f"build {bid} {status}")
                return
            time.sleep(POLL_SEC)
        _send(event, context, "FAILED", f"build {bid} polling timeout")
    except Exception as e:  # noqa: BLE001
        log.exception("trigger failed")
        _send(event, context, "FAILED", repr(e))
