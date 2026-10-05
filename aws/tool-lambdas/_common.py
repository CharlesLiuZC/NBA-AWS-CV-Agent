"""Gateway 工具 Lambda 共用层：读站点桶 bus/default/ 下的标注总线 JSON。

数据契约（与本地 agent/commentator/tools/_bus.py 同源）：
  s3://<bucket>/<prefix>/events.json   [{t, kind, conf, actors:[{tid,team,no}], ...}]
  s3://<bucket>/<prefix>/moments.json  {t: {frame_desc, players, score}}
  s3://<bucket>/<prefix>/official.json {players: {"7号": {xFG, gravity, leverage}}}
  s3://<bucket>/<prefix>/similar.json  [{desc, source, tags}]
"""
import json
import os

import boto3

s3 = boto3.client("s3")
_bucket = os.environ.get("EVENT_BUS_BUCKET")
_prefix = os.environ.get("EVENT_BUS_PREFIX", "bus/default")
_cache = {}


def _load(name, default):
    if name not in _cache:
        try:
            raw = s3.get_object(Bucket=_bucket, Key=f"{_prefix}/{name}")["Body"].read()
            _cache[name] = json.loads(raw)
        except s3.exceptions.NoSuchKey:
            _cache[name] = default
    return _cache[name]


def events():
    return _load("events.json", [])


def moments():
    return _load("moments.json", {})


def official():
    return _load("official.json", {})


def similar():
    return _load("similar.json", [])


def arguments(event):
    """Gateway Lambda target 的入参适配：兼容 arguments/parameters/裸 body 三种形态。"""
    if not isinstance(event, dict):
        return {}
    for key in ("arguments", "parameters", "input", "body"):
        if key in event and isinstance(event[key], dict):
            return event[key]
    return {k: v for k, v in event.items() if k not in ("toolName", "toolUseId", "sessionId")}
