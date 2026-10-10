# -*- coding: utf-8 -*-
"""解说员 Agent 组装（Strands）。strands 延迟导入，离线测试可在无 strands 环境跑工具。"""
import json
import re
from pathlib import Path

from . import personality
from .tools import TOOLS


def build_agent(style: str | None = None, stance: str | None = None):
    from strands import Agent  # 延迟导入
    from .models import get_model
    return Agent(model=get_model(), tools=TOOLS,
                 system_prompt=personality.compose_system(style, stance=stance), callback_handler=None)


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


_BUS_DEGRADE = "这句的数据没对上来源，先看画面，稍后核实。"

# 事件类型级降级句：被守门拦截时按事件类型给无数字的语义句（保覆盖率，不占位）
_TYPE_FALLBACK = {
    "make": "进了！这一下处理得干脆。",
    "shot": "出手了——看这球的弧线。",
    "miss": "可惜，这一投没能落袋。",
    "possession_change": "球权转换，攻防节奏要变了。",
    "on_ball_screen": "这一挡质量不错。",
    "cut": "这一趟空切很坚决。",
    "steal": "球被断了！攻守瞬间易位。",
    "block": "这球被盖了出去！",
}
_CN_JERSEY = re.compile(r"[零一二两三四五六七八九十百]+\s*号")  # 中文数字+号: _NUM_PAT 盲区, 总线层补拦


def _degrade_text(n: dict, bus: dict) -> str:
    """按 narration 条目的 t 回链事件类型，给类型级降级句（回链不到用通用句）。"""
    t = n.get("t")
    for e in bus.get("events", []):
        if abs(float(e.get("t", -1e9)) - float(t)) < 0.05:
            return _TYPE_FALLBACK.get(e.get("type"), _BUS_DEGRADE)
    return _BUS_DEGRADE


def _bus_claim(bus: dict) -> dict:
    """事件总线 → gate_numbers_v2 伪 claim。

    白名单=比分/节次/时钟(分+秒+总秒)/队名actors里的球衣号/官方 metric 值(×1与×100)。
    已知边界：中文数字（如"六分"）不在 _NUM_PAT 内，靠 SOUL 规则1 prompt 纪律兜底。
    """
    from .hero.gatekeeper import _TEAM
    gs = bus.get("game_state") or {}
    score_nums, score_team = [], {}
    for side in ("home", "away"):
        team = gs.get(side) or {}
        name, score = str(team.get("name") or ""), team.get("score")
        code = next((c for k, c in _TEAM.items() if k in name), None)
        if code is not None and isinstance(score, (int, float)):
            score_team[code] = float(score)
            score_nums.append(float(score))
    ev = {"period": gs.get("period"),
          "score": score_nums or None,
          "score_team": score_team or None}
    m = re.match(r"^\s*(\d+):(\d+)\s*$", str(gs.get("clock") or ""))
    if m:
        mm, ss = int(m.group(1)), int(m.group(2))
        ev["clock_s"] = [float(mm), float(ss), float(mm * 60 + ss)]
    jerseys = []
    for e in bus.get("events", []):
        for a in e.get("actors") or []:
            sa = str(a)
            jm = re.search(r"(\d{1,2})$", sa)
            if jm and any(k in sa for k in _TEAM):
                jerseys.append(float(jm.group(1)))
    ev["jersey"] = jerseys or None
    extra = []
    for mv in (bus.get("metrics") or {}).values():
        v = mv.get("value") if isinstance(mv, dict) else None
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            extra += [round(float(v), 2), round(float(v) * 100, 1)]
    ev["extra"] = extra or None
    return {"evidence": ev}


def gate_bus_narration(narration: list, bus: dict) -> tuple:
    """commentate 出口守门：每条解说过 gate_numbers_v2 + 中文「X号」补拦，无源数字降级为事件类型句（不静默）。"""
    from .hero.gatekeeper import gate_numbers_v2
    claim = _bus_claim(bus)
    out, blocked = [], 0
    for n in narration:
        text = str(n.get("text", ""))
        r = gate_numbers_v2(text, claim)
        if r.ok and _CN_JERSEY.search(text):
            r = type(r)(False, [], "中文数字球衣号无源(总线层补拦)")
        if r.ok:
            out.append(n)
        else:
            n2 = dict(n)
            n2["text"] = _degrade_text(n, bus)
            n2["_gate_reason"] = r.reason
            out.append(n2)
            blocked += 1
    return out, blocked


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
        agent = build_agent(style, stance=stance)
        raw = str(agent(prompt))
    narration, blocked = gate_bus_narration(parse_narration(raw), bus)
    return {"narration": narration, "raw": raw, "gate_blocked": blocked}


def _direct_model_id() -> str:
    from . import settings
    return settings.DEEPSEEK_MODEL if settings.MODEL_PROVIDER != "bedrock" else settings.BEDROCK_MODEL_ID
