"""repo_cognition(AWS 版): 读站点桶 bus/default/aoci.code.txt 做同样的 Entry 检索。

与 agent/commentator/tools/repo_cognition.py 同名同参(Gateway 平移设计);
检索纯函数复制自该文件(单文件 Lambda,不跨目录 import 业务包)。

数据同步(部署/索引更新后执行,SSM /nbaws/site/bucket 解析桶名):
  aws s3 cp aoci.code.txt s3://$BUCKET/bus/default/aoci.code.txt
  aws s3 cp aoci.meta.txt  s3://$BUCKET/bus/default/aoci.meta.txt
"""
import json
import os

import boto3

from _common import arguments

s3 = boto3.client("s3")
_bucket = os.environ.get("EVENT_BUS_BUCKET")
_prefix = os.environ.get("EVENT_BUS_PREFIX", "bus/default")
_cache = {}


def _vol(name: str) -> str:
    if name not in _cache:
        try:
            raw = s3.get_object(Bucket=_bucket, Key=f"{_prefix}/{name}")["Body"].read()
            _cache[name] = raw.decode("utf-8")
        except s3.exceptions.NoSuchKey:
            _cache[name] = ""
    return _cache[name]


def search_entries(entries_text: str, query: str, max_results: int = 8) -> list:
    kws = [k.lower() for k in
           (query.replace("，", " ").replace("、", " ").replace(",", " ")).split() if k]
    if not kws:
        return []
    out, cur_dir = [], ""
    for line in entries_text.splitlines():
        s = line.strip()
        if s.startswith("===") and s.endswith("==="):
            cur_dir = s.strip("= ")
            continue
        if ": F:" not in s:
            continue
        low = s.lower()
        score = sum(1 for k in kws if k in low)
        if score:
            out.append({"file": s.split("[", 1)[0], "dir": cur_dir,
                        "score": score, "entry": s})
    out.sort(key=lambda r: -r["score"])
    return out[:max_results]


def handler(event, ctx):
    args = arguments(event)
    query = str(args.get("query", ""))
    max_results = int(args.get("max_results", 8) or 8)
    text = _vol("aoci.code.txt")
    if not text:
        return {"entries": [], "note": "aoci.code.txt 未同步到站点桶(见文件头同步命令),诚实返回空"}
    hits = search_entries(text, query, max_results)
    resp = {"source": f"s3://{_bucket}/{_prefix}/aoci.code.txt",
            "query": query, "count": len(hits), "entries": hits}
    if not hits:
        resp["hint"] = "无命中;可换模块级关键词(court/state_builder/AgentCore/mm/gold)"
    return resp
