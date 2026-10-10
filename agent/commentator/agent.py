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
    return ("请为以下 narrate_events 逐条产出中文解说（纯 JSON 数组输出，每条 {\"t\":…,\"text\":…}）。\n"
            "硬性规则：1) 输出条数=narrate_events 条数，逐条对应；2) 每条的 t 必须原样取自对应事件的 t，"
            "禁止自创或修改 t；3) 解说内容必须描述该事件本身（type/make/zone/conf），"
            "禁止描述输入中不存在的内容（如开场/热身/哨声）；4) 比分/时钟等 game_state 标注不可用时须明说。\n"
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


def commentate(bus_or_path, style: str | None = None, stance: str | None = None) -> dict:
    """端到端：总线（dict 或 json 路径）→ 解说 narration。style=styles/ 包名，stance=stances/ 包名。

    批量路径优先直连快车道（同 SOUL system + openai 兼容客户端）：
    弱模型（glm-4-flash 等）在 strands 长 system+tools 下注意力塌缩会输出罐头解说，
    直连实测 t 锚定与内容忠实度正常；strands/工具链留给交互 chat。
    """
    if isinstance(bus_or_path, dict):
        bus = bus_or_path
    else:
        bus = json.loads(Path(bus_or_path).read_text(encoding="utf-8"))
    prompt = build_commentary_prompt(bus)
    system = personality.compose_system(style, stance=stance)
    raw = ""
    try:
        from .models import direct_client
        raw = direct_client().chat.completions.create(
            model=_direct_model_id(), temperature=0.4, max_tokens=1200,
            messages=[{"role": "system", "content": system},
                      {"role": "user", "content": prompt}]).choices[0].message.content
    except Exception as e:  # 直连不可用 → 回退 strands 全链
        print(f"[commentate] 直连快车道失败({e})，回退 strands", flush=True)
        agent = build_agent(style)
        raw = str(agent(prompt))
    return {"narration": parse_narration(raw), "raw": raw}


def _direct_model_id() -> str:
    from . import settings
    return settings.DEEPSEEK_MODEL if settings.MODEL_PROVIDER != "bedrock" else settings.BEDROCK_MODEL_ID
