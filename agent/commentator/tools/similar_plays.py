# -*- coding: utf-8 -*-
"""similar_plays — 相似回合/知识检索。优先 KB RAG API；无端点时退化本地语料。"""
import json
import pathlib
import urllib.parse
import urllib.request

from ..compat import tool

from .. import settings

_LOCAL = pathlib.Path(__file__).resolve().parent.parent.parent / "eval" / "fixtures" / "similar_plays_local.jsonl"


def _kb_search(q: str, k: int):
    if not settings.KB_API_URL:
        return None
    req = urllib.request.Request(
        f"{settings.KB_API_URL}/search?q={urllib.parse.quote(q)}&k={k}",
        headers={"Authorization": f"Bearer {settings.KB_API_TOKEN}"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode("utf-8"))


def _local_search(q: str, k: int):
    if not _LOCAL.exists():
        return []
    q_chars = set(q)
    scored = []
    for line in _LOCAL.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        d = json.loads(line)
        score = len(q_chars & set(d.get("text", ""))) / (len(q_chars) or 1)
        scored.append((score, d))
    scored.sort(key=lambda x: -x[0])
    return [d for s, d in scored[:k] if s > 0]


@tool
def similar_plays(description: str, k: int = 3) -> str:
    """检索相似回合与战术/解说知识（知识库 RAG）。用于丰富解说的战术与历史背景。

    Args:
        description: 回合或战术的自然语言描述
        k: 返回条数（默认3）
    """
    try:
        res = _kb_search(description, k)
        src = "kb_api"
    except Exception:
        res, src = None, "kb_api_error"
    if not res:
        res, src = _local_search(description, k), "local_fallback"
    return json.dumps({"source": src, "results": res}, ensure_ascii=False)
