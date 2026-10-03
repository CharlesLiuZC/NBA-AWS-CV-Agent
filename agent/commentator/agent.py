# -*- coding: utf-8 -*-
"""解说员 Agent 组装（Strands）。strands 延迟导入，离线测试可在无 strands 环境跑工具。"""
import json
import re
from pathlib import Path

from . import personality
from .tools import TOOLS


def build_agent(style: str | None = None):
    from strands import Agent  # 延迟导入
    from .models import get_model
    return Agent(model=get_model(), tools=TOOLS,
                 system_prompt=personality.compose_system(style), callback_handler=None)


def build_commentary_prompt(bus: dict) -> str:
    """把总线片段压成一次解说调用的 prompt（narrate=true 事件 + 上下文）。"""
    narrate = [e for e in bus.get("events", []) if e.get("narrate")]
    ctx_events = [e for e in bus.get("events", []) if not e.get("narrate")]
    payload = {
        "game_state": bus.get("game_state", {}),
        "metrics": bus.get("metrics", {}),
        "narrate_events": narrate,
        "context_events": ctx_events,
    }
    return ("请为以下事件流逐条产出中文解说（纯 JSON 数组输出，每条 {\"t\":…,\"text\":…}）：\n"
            + json.dumps(payload, ensure_ascii=False))


def parse_narration(text: str) -> list:
    """从模型回复中提取 narration JSON 数组（容忍代码围栏/前后缀文本）。"""
    m = re.search(r"\[.*\]", text, re.S)
    if not m:
        return []
    try:
        arr = json.loads(m.group(0))
        return arr if isinstance(arr, list) else []
    except json.JSONDecodeError:
        return []


def commentate(bus_or_path, style: str | None = None) -> dict:
    """端到端：总线（dict 或 json 路径）→ 解说 narration。style=personality/styles/ 包名。"""
    if isinstance(bus_or_path, dict):
        bus = bus_or_path
    else:
        bus = json.loads(Path(bus_or_path).read_text(encoding="utf-8"))
    agent = build_agent(style)
    result = agent(build_commentary_prompt(bus))
    raw = str(result)
    return {"narration": parse_narration(raw), "raw": raw}
