"""Renderer-owned expansion of allowlisted visual presets."""

from __future__ import annotations


def resolve(style: dict) -> dict:
    preset = str(style.get("preset", "clean_broadcast_v2"))
    role = str(style.get("role", "neutral"))
    semantic_chip = {
        "observed": "O 观测",
        "derived": "D 派生",
        "scenario": "S 情景",
        "official": "F 官方",
        "neutral": "证据",
    }.get(role, "证据")
    if preset == "high_contrast_accessible_v1":
        return {
            "edge_bgra": (20, 218, 255, 250),
            "face_bgra": (8, 54, 78, 150),
            "floor_alpha": 112,
            "beam_alpha": 42,
            "zone_fill_alpha": 100,
            "semantic_chip": semantic_chip,
        }
    return {
        "edge_bgra": (42, 42, 242, 235),
        "face_bgra": (22, 18, 112, 118),
        "floor_alpha": 92,
        "beam_alpha": 34,
        "zone_fill_alpha": 86,
        "semantic_chip": semantic_chip,
    }

