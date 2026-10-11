# -*- coding: utf-8 -*-
"""人格层装载：SOUL.md 基座 + styles/ 风格包（数据不进代码）。"""
import json
from pathlib import Path

_P = Path(__file__).resolve().parent.parent / "personality"   # agent/personality/


def list_styles() -> list:
    return sorted(p.stem for p in (_P / "styles").glob("*.md"))


def list_stances() -> list:
    d = _P / "stances"
    return sorted(p.stem for p in d.glob("*.md")) if d.is_dir() else []


def compose_system(style: str | None = None, knowledge: list | None = None,
                   stance: str | None = None) -> str:
    """组装 system prompt：SOUL + 风格包 + 立场 + knowledge 知识文件。

    组装顺序不能乱：语言标准（knowledge）→ 风格 → 立场。
    反过来（先情绪后语言）会产出"很激动但什么也没说"的解说。
    """
    parts = [_P.joinpath("SOUL.md").read_text(encoding="utf-8")]
    if style:
        f = _P / "styles" / f"{style}.md"
        if not f.exists():
            raise ValueError(f"未知风格包: {style}（可用 {list_styles()}）")
        parts.append(f.read_text(encoding="utf-8"))

    if stance:
        f = _P / "stances" / f"{stance}.md"
        if not f.exists():
            raise ValueError(f"未知立场: {stance}（可用 {list_stances()}）")
        parts.append(f.read_text(encoding="utf-8"))

    names = knowledge
    if names is None:
        man = _P / "knowledge" / "_active.txt"
        names = ([l.strip() for l in man.read_text(encoding="utf-8").splitlines()
                  if l.strip() and not l.startswith("#")] if man.exists() else [])
    for n in names:
        f = _P / "knowledge" / n
        if f.exists():
            parts.append(f.read_text(encoding="utf-8"))
    return "\n\n".join(parts)


def voice_config(style: str) -> dict:
    """风格对应的声音参数（Nova Sonic 主 + Polly 兜底）。"""
    conf = json.loads((_P / "styles" / "_voice.json").read_text(encoding="utf-8"))
    return conf.get(style, {"polly": {"voiceId": "Zhiyu", "engine": "standard"}})
