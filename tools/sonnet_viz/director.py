# -*- coding: utf-8 -*-
"""director — AWS Bedrock Claude Sonnet 4.6 渲染导演。

每个关键帧(默认2s)把 画面jpeg + 场景摘要JSON 喂给 global.anthropic.claude-sonnet-4-6,
拿回渲染指令: 球位置/球权/焦点球员/比分时钟/HUD文案/风格强度。
话语纪律: V观测层——只报看得见的, 读不出填 null, 禁止编造(gate_numbers 同源纪律)。
像素不由模型生成(账号模型无生图能力), 但构图/强调/文案由模型实时导演。
"""
from __future__ import annotations

import base64
import json
import os
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import boto3

MODEL_ID = "global.anthropic.claude-sonnet-4-6"

SYSTEM = """你是NBA转播"光绘可视化"的渲染导演。输入一帧比赛画面和该帧的追踪摘要(球员坐标/队伍/速度)。
你的输出将被确定性渲染器执行(发光骨骼+球场网格+拖尾风格)。严格遵守:
1) 只报告画面里看得见的信息; 看不清/被遮挡 → 填 null, 严禁编造比分/号码/球位置。
2) 输出只有一个 JSON 对象, 无 markdown, 无解释。字段:
{"ball": {"xy": [x,y] | null, "holder_id": <track id|int> | null, "state": "held|in_flight|loose"|null},
 "score": {"text": "HOU 35 : DAL 32" | null, "clock": "Q2 09:55" | null},
 "focus": {"id": <track id>|null, "reason": "≤16字中文"},
 "caption": "≤20字中文情节标签",
 "style": {"glow": 0..1, "trails": 0..1, "grid": 0..1}}
坐标用原帧像素坐标系(输入摘要里会给出宽高)。ball.xy 是球(橙色篮球)在画面中的中心点。"""


def _client():
    os.environ.setdefault("AWS_PROFILE", "nba")
    return boto3.client("bedrock-runtime", region_name="us-east-1")


def ask_director(jpeg_bytes: bytes, scene: dict, width: int, height: int,
                 retries: int = 2) -> dict:
    """单帧导演调用。scene 为追踪摘要(球员坐标等)。失败抛异常由上层降级。"""
    b64 = base64.b64encode(jpeg_bytes).decode()
    user_json = json.dumps(scene, ensure_ascii=False)
    body = {
        "anthropic_version": "bedrock-2023-05-31",
        "max_tokens": 1024,
        "temperature": 0.0,
        "system": SYSTEM,
        "messages": [{
            "role": "user",
            "content": [
                {"type": "image", "source": {"type": "base64",
                                             "media_type": "image/jpeg", "data": b64}},
                {"type": "text", "text":
                    f"帧尺寸 {width}x{height}(像素坐标以此为准)。追踪摘要:\n{user_json}\n"
                    "按系统指令输出 JSON。"},
            ],
        }],
    }
    br = _client()
    last_err = None
    for _ in range(retries + 1):
        try:
            resp = br.invoke_model(modelId=MODEL_ID, body=json.dumps(body))
            out = json.loads(resp["body"].read())
            text = "".join(b.get("text", "") for b in out.get("content", [])
                           if b.get("type") == "text")
            m = re.search(r"\{.*\}", text, re.S)
            if not m:
                raise ValueError(f"no json in reply: {text[:120]}")
            return json.loads(m.group(0))
        except Exception as e:  # noqa: BLE001 - 统一重试后上抛
            last_err = e
    raise RuntimeError(f"director call failed: {last_err}")


def run_keyframes(keyframes: list[dict], cache_path: Path, workers: int = 4) -> dict[float, dict]:
    """并行跑关键帧列表 [{t, jpeg_bytes, scene, width, height}] → {t: result}。
    结果落盘缓存, 重跑只补缺失的。"""
    cache = {}
    if cache_path.exists():
        cache = {float(k): v for k, v in json.loads(
            cache_path.read_text(encoding="utf-8")).items()}
    todo = [kf for kf in keyframes if round(kf["t"], 3) not in cache]
    if todo:
        def _one(kf):
            return kf["t"], ask_director(kf["jpeg_bytes"], kf["scene"],
                                         kf["width"], kf["height"])
        with ThreadPoolExecutor(max_workers=workers) as ex:
            for t, res in ex.map(_one, todo):
                cache[round(t, 3)] = res
        cache_path.write_text(json.dumps(cache, ensure_ascii=False, indent=1),
                              encoding="utf-8")
    return cache
