# -*- coding: utf-8 -*-
"""会话记忆：本地 jsonl 追加（比赛日平移 AgentCore Memory，接口保持）。"""
import json
import time
import uuid
from pathlib import Path

_DIR = Path(__file__).resolve().parent / "data"


def new_session() -> str:
    _DIR.mkdir(exist_ok=True)
    return time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]


def append(session_id: str, role: str, content: str):
    _DIR.mkdir(exist_ok=True)
    rec = {"ts": round(time.time(), 3), "session_id": session_id, "role": role, "content": content}
    with (_DIR / f"{session_id}.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def history(session_id: str, limit: int = 20) -> list:
    p = _DIR / f"{session_id}.jsonl"
    if not p.exists():
        return []
    lines = p.read_text(encoding="utf-8").splitlines()[-limit:]
    return [json.loads(l) for l in lines if l.strip()]
