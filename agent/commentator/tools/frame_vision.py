# -*- coding: utf-8 -*-
"""frame_vision — 视觉帧分析工具(GLM-5.3-flash 默认 / Qwen3-vl-plus 可选)。

复用 tools/mm/ab_scene.py 验证过的 Anthropic 兼容调用模式(9/9 盲评 flash 全胜管线);
Qwen3-vl-plus 走百炼 OpenAI 兼容 chat 端点(图片 base64)。

用途: 解说 Agent 实时识别画面内容(比分/号码/球衣/阵型/攻防态势), 辅助 YOLO/BasketJEV
的结构化输出做交叉印证 —— 视觉证据层(V观测), 与感知模型的 D派生 层分开标注。
"""
import base64
import json
import os
import urllib.request
import urllib.error

from ..compat import tool

GLM_URL = "https://open.bigmodel.cn/api/anthropic/v1/messages"
GLM_MODEL = "glm-5.3-flash"
QWEN_URL_ENV = "BAILIAN_BASE_URL"
QWEN_URL_DEFAULT = "https://ws-yq40059nrzohnpwu.cn-beijing.maas.aliyuncs.com/compatible-mode/v1/chat/completions"
QWEN_MODEL = "qwen3-vl-plus"

SYSTEM = (
    "你是篮球转播画面分析器。对给定帧输出紧凑 JSON: "
    '{"score_visible": "比分牌可见时读出的比分,否则 null,'
    '"jerseys": [{"team_hint": "球衣颜色线索", "numbers": [可见号码]}], '
    '"court_state": "半场阵地|攻防转换|罚球|暂停|特写回放 之一", '
    '"players_visible": 数量, "notable": "一个最值得解说的细节(15字内)"}。 '
    "读不出的字段填 null,禁止编造。"
)


def _http(url, headers, body, timeout=90):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    req = urllib.request.Request(url, data=body, headers=headers)
    with opener.open(req, timeout=timeout) as r:
        return json.loads(r.read())


def _glm_vision(image_b64: str, question: str) -> str:
    body = json.dumps({
        "model": GLM_MODEL, "max_tokens": 2048,
        "thinking": {"type": "enabled", "budget_tokens": 1024},
        "system": SYSTEM,
        "messages": [{"role": "user", "content": [
            {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": image_b64}},
            {"type": "text", "text": question or "分析这一帧"},
        ]}],
    }).encode()
    d = _http(GLM_URL, {"x-api-key": os.environ.get("ZHIPU_API_KEY", ""),
                        "anthropic-version": "2023-06-01", "content-type": "application/json"}, body)
    return "".join(b.get("text", "") for b in d.get("content", []) if b.get("type") == "text")


def _qwen_vision(image_b64: str, question: str) -> str:
    url = os.environ.get(QWEN_URL_ENV, QWEN_URL_DEFAULT)
    body = json.dumps({
        "model": QWEN_MODEL,
        "messages": [{"role": "system", "content": SYSTEM},
                     {"role": "user", "content": [
                         {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{image_b64}"}},
                         {"type": "text", "text": question or "分析这一帧"},
                     ]}],
    }).encode()
    d = _http(url, {"Authorization": "Bearer " + os.environ.get("BAILIAN_API_KEY", ""),
                    "Content-Type": "application/json"}, body)
    return (d.get("choices") or [{}])[0].get("message", {}).get("content", "")


@tool
def frame_vision(frame_path: str, provider: str = "glm", question: str = "") -> str:
    """视觉帧分析(V观测层): 识别画面中的比分/球衣号码/攻防态势/可解说细节。
    与 YOLO/BasketJEV 的结构化输出交叉印证用。

    Args:
        frame_path: 帧图片路径(容器内 /tmp 或工作目录; jpeg)
        provider: glm(默认,glm-5.3-flash) | qwen(qwen3-vl-plus)
        question: 可选追加问题
    """
    try:
        b64 = base64.b64encode(open(frame_path, "rb").read()).decode()
    except OSError as exc:
        return json.dumps({"error": f"frame unreadable: {exc}"}, ensure_ascii=False)
    try:
        text = (_qwen_vision if provider.startswith("qwen") else _glm_vision)(b64, question)
    except Exception as exc:
        return json.dumps({"error": f"{type(exc).__name__}: {str(exc)[:160]}"}, ensure_ascii=False)
    return json.dumps({"layer": "V观测(视觉模型)", "provider": "qwen3-vl-plus" if provider.startswith("qwen") else GLM_MODEL,
                       "frame": frame_path, "analysis": text[:1500]}, ensure_ascii=False)
