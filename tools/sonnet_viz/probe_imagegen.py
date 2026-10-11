# -*- coding: utf-8 -*-
"""probe_imagegen — 实测 Claude Sonnet 4.6 (Bedrock) 图像生成能力。

两种姿势:
  1) plain: 直接要求生成图片, 看响应是否含 image content block
  2) image_gen tool: 启用 image_gen 服务端工具
判定结果决定 sonnet_viz 管线架构 (直接渲染 vs 结构化+本地渲染)。
"""
import json
import sys

import boto3

MODEL = sys.argv[1] if len(sys.argv) > 1 else "anthropic.claude-sonnet-4-6"

br = boto3.client("bedrock-runtime", region_name="us-east-1")


def show(tag, resp):
    body = json.loads(resp["body"].read())
    print(f"== {tag} model={MODEL} stop={body.get('stop_reason')}")
    for b in body.get("content", []):
        t = b.get("type")
        if t == "text":
            print("  text:", b.get("text", "")[:400].replace("\n", " "))
        else:
            compact = {k: (f"<{len(v)} chars>" if isinstance(v, str) and len(v) > 80 else v)
                       for k, v in b.items()}
            print("  block:", t, json.dumps(compact, ensure_ascii=False)[:400])
    usage = body.get("usage", {})
    print("  usage:", usage)


PROMPT = ("Generate an image: glowing cyan wireframe skeleton figure of a basketball player "
          "standing on a dark navy perspective grid court, neon Tron style.")

body1 = {
    "anthropic_version": "bedrock-2023-05-31",
    "max_tokens": 2048,
    "messages": [{"role": "user", "content": PROMPT}],
}
try:
    show("plain", br.invoke_model(modelId=MODEL, body=json.dumps(body1)))
except Exception as e:
    print("plain FAIL:", type(e).__name__, str(e)[:400])

body2 = {
    "anthropic_version": "bedrock-2023-05-31",
    "max_tokens": 4096,
    "tools": [{"type": "image_gen", "name": "image_gen"}],
    "messages": [{"role": "user", "content": "Use the image_gen tool to generate: " + PROMPT}],
}
try:
    show("image_gen tool", br.invoke_model(modelId=MODEL, body=json.dumps(body2)))
except Exception as e:
    print("image_gen tool FAIL:", type(e).__name__, str(e)[:400])
