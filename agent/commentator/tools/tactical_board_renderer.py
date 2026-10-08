"""Pure Python SVG renderer for a small NBA half-court tactics board.

The renderer deliberately has no image, plotting, or web dependencies.  It accepts a
JSON-like mapping and returns an SVG string, which makes it useful in offline jobs and
easy to embed in a report or a browser.  Coordinates use the repository's half-court
convention: ``x`` is 0..50 feet across the baseline and ``y`` is 0..47 feet from the
baseline toward half court.

Unknown or null projections are treated as missing observations.  They are reported
in the side panel and never placed at a guessed court coordinate.

CLI examples::

    python -m tools.tactical_board.renderer \
        --input tools/tactical_board/schema.example.json \
        --output tactical_board.svg
    python tools/tactical_board/renderer.py --demo --output tactical_board.svg
"""

from __future__ import annotations

import argparse
import html
import json
import math
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence


COURT_WIDTH_FT = 50.0
COURT_LENGTH_FT = 47.0
PAINT_X = (17.0, 33.0)
PAINT_Y = 19.0
BASKET = (25.0, 5.25)
FREE_THROW_RADIUS = 6.0
THREE_RADIUS = 23.75
THREE_CORNER_X = (3.0, 47.0)
THREE_CORNER_Y = 14.0
RESTRICTED_RADIUS = 4.0
METERS_TO_FEET = 3.280839895013123

_UNKNOWN_PROJECTION = {
    "unknown",
    "null",
    "none",
    "invalid",
    "unavailable",
    "not_projected",
    "not-projected",
}
_SUPPORTED_PROJECTION = {
    "court",
    "court_ft",
    "court_xy",
    "court_xy_ft",
    "court_xy_m",
    "feet",
    "ft",
    "meters",
    "meter",
    "m",
    "projected",
    "valid",
    "homography",
}
_NON_COURT_PROJECTION = {
    "image",
    "image_px",
    "pixel",
    "pixels",
    "screen",
    "video_px",
}
_EPSILON = 1e-9

Point = tuple[float, float]


def _esc(value: Any) -> str:
    """Escape a value for XML text or an attribute."""

    return html.escape(str(value), quote=True)


def _number(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _fmt(value: Any, digits: int = 2, missing: str = "unknown") -> str:
    number = _number(value)
    if number is None:
        return missing
    text = f"{number:.{digits}f}".rstrip("0").rstrip(".")
    return "0" if text in {"-0", ""} else text


def _is_unknown_token(value: Any) -> bool:
    return isinstance(value, str) and value.strip().lower() in _UNKNOWN_PROJECTION


def _explicit_unknown_projection(record: Mapping[str, Any]) -> bool:
    """Return whether a record explicitly says that its projection is unavailable."""

    for key in ("projection", "projection_status", "projection_state"):
        if key not in record:
            continue
        value = record.get(key)
        if value is None or _is_unknown_token(value):
            return True
        if isinstance(value, str):
            token = value.strip().lower()
            if token in _NON_COURT_PROJECTION or (token not in _SUPPORTED_PROJECTION and key == "projection"):
                # A point in image/screen coordinates must not silently be read as feet.
                return True
        if isinstance(value, Mapping):
            for status_key in ("status", "state", "validity"):
                if status_key in value and _is_unknown_token(value.get(status_key)):
                    return True
            if value.get("valid") is False:
                return True
            unit = str(value.get("unit", "") or "").strip().lower()
            if unit in _NON_COURT_PROJECTION:
                return True
    return False


def _point_from_value(value: Any, unit_hint: str | None = None) -> Point | None:
    """Parse an explicit point without inventing values for absent fields.

    ``court_xy_m`` is converted only because the unit is explicit in the field name.
    Generic arrays and ``x``/``y`` mappings are interpreted as feet, matching the
    tactical-board schema.
    """

    unit = unit_hint.lower() if isinstance(unit_hint, str) else None
    if isinstance(value, Mapping):
        if "court_xy_ft" in value:
            return _point_from_value(value.get("court_xy_ft"), "ft")
        if "court_xy_m" in value:
            return _point_from_value(value.get("court_xy_m"), "m")
        if "point" in value:
            return _point_from_value(value.get("point"), value.get("unit", unit))
        if "position" in value:
            return _point_from_value(value.get("position"), value.get("unit", unit))
        if "xy" in value:
            return _point_from_value(value.get("xy"), value.get("unit", unit))
        if "x" in value and "y" in value:
            x = _number(value.get("x"))
            y = _number(value.get("y"))
            if x is None or y is None:
                return None
            if (value.get("unit") or unit or "ft").lower() in {"m", "meter", "meters"}:
                x *= METERS_TO_FEET
                y *= METERS_TO_FEET
            return (x, y)
        return None
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        return None
    if len(value) < 2:
        return None
    x = _number(value[0])
    y = _number(value[1])
    if x is None or y is None:
        return None
    if (unit or "ft") in {"m", "meter", "meters"}:
        x *= METERS_TO_FEET
        y *= METERS_TO_FEET
    return (x, y)


def _inside_court(point: Point | None) -> bool:
    if point is None:
        return False
    x, y = point
    return (
        -_EPSILON <= x <= COURT_WIDTH_FT + _EPSILON
        and -_EPSILON <= y <= COURT_LENGTH_FT + _EPSILON
    )


def _extract_point(record: Any, keys: Iterable[str] = ()) -> Point | None:
    """Extract a valid court point from a record.

    A point outside the half-court domain is withheld as well.  The caller can then
    show the entity as unplaced instead of clipping it into a misleading location.
    """

    if record is None:
        return None
    if isinstance(record, Mapping):
        if _explicit_unknown_projection(record):
            return None
        projection_unit: str | None = None
        projection = record.get("projection")
        if isinstance(projection, str) and projection.strip().lower() in {"court_xy_m", "meters", "meter", "m"}:
            projection_unit = "m"
        elif isinstance(projection, Mapping) and str(projection.get("unit", "") or "").lower() in {"m", "meter", "meters"}:
            projection_unit = "m"
        candidate_keys = list(keys) or [
            "position",
            "court_xy_ft",
            "court_xy_m",
            "court_xy",
            "point",
            "xy",
        ]
        for key in candidate_keys:
            if key not in record or record.get(key) is None:
                continue
            unit = "m" if key.endswith("_m") else (record.get("unit") or projection_unit)
            point = _point_from_value(record.get(key), unit)
            if _inside_court(point):
                return point
        # A projection object may carry the coordinates itself.
        projection = record.get("projection")
        if isinstance(projection, Mapping):
            point = _point_from_value(projection)
            if _inside_court(point):
                return point
        return None
    point = _point_from_value(record)
    return point if _inside_court(point) else None


def _attr_name(value: Any, fallback: str = "") -> str:
    text = str(value if value is not None else fallback)
    # Keep data attributes stable and harmless even for user supplied IDs.
    return "".join(ch if ch.isalnum() or ch in "-_:." else "_" for ch in text)


def _label(record: Mapping[str, Any], fallback: str = "?") -> str:
    for key in ("label", "jersey", "number", "name", "id", "entity_ref", "track_id"):
        value = record.get(key)
        if value is not None and str(value).strip():
            return str(value)
    return fallback


def _entity_kind(record: Mapping[str, Any], default: str = "player") -> str:
    value = record.get("kind", record.get("type", record.get("role", default)))
    text = str(value or default).lower()
    if text in {"ref", "official", "referee", "umpire"}:
        return "referee"
    if text in {"ball", "basketball"}:
        return "ball"
    return "player"


def _team_kind(record: Mapping[str, Any], kind: str, context: Mapping[str, Any] | None = None) -> str:
    if kind == "referee":
        return "referee"
    if kind == "ball":
        return "ball"
    text = str(record.get("team", record.get("side", "")) or "").lower()
    if text in {"offense", "offensive", "attack", "home", "o", "a"}:
        return "offense"
    if text in {"defense", "defensive", "defence", "away", "d", "b"}:
        return "defense"
    if text in {"ref", "referee", "official"}:
        return "referee"
    # Production WorldState usually keeps the real team id (for example HOU/DAL)
    # instead of replacing it with offense/defense.  The scene may declare which
    # team has the ball for this frame; use that explicit context only.
    if context:
        offense = str(context.get("offense_team", "") or "").lower()
        defense = str(context.get("defense_team", "") or "").lower()
        if text and text == offense:
            return "offense"
        if text and text == defense:
            return "defense"
    if record.get("is_offense") is True or record.get("offensive") is True:
        return "offense"
    if record.get("is_defense") is True or record.get("defensive") is True:
        return "defense"
    return "unknown"


def _color_for(team: str) -> str:
    return {
        "offense": "#1769e0",
        "defense": "#c43d3d",
        "referee": "#4b5563",
        "ball": "#e57b20",
        "unknown": "#707985",
    }.get(team, "#707985")


@dataclass(frozen=True)
class _Layout:
    width: int
    height: int
    court_left: float
    court_top: float
    scale: float
    panel_x: float
    panel_y: float
    panel_w: float
    panel_h: float

    @property
    def court_width(self) -> float:
        return COURT_WIDTH_FT * self.scale

    @property
    def court_height(self) -> float:
        return COURT_LENGTH_FT * self.scale

    def xy(self, point: Point) -> tuple[float, float]:
        x, y = point
        return (self.court_left + x * self.scale, self.court_top + self.court_height - y * self.scale)

    def radius(self, feet: float) -> float:
        return feet * self.scale


def _layout(width: int, height: int) -> _Layout:
    width = max(480, int(width))
    height = max(420, int(height))
    margin = 36.0
    gap = 24.0
    if width >= 760:
        panel_w = min(350.0, max(255.0, width * 0.285))
        available_w = max(240.0, width - 2 * margin - gap - panel_w)
        available_h = max(240.0, height - 2 * margin - 36.0)
        scale = min(available_w / COURT_WIDTH_FT, available_h / COURT_LENGTH_FT)
        court_w = COURT_WIDTH_FT * scale
        court_h = COURT_LENGTH_FT * scale
        court_left = margin
        court_top = margin + max(0.0, (available_h - court_h) / 2.0)
        panel_x = court_left + court_w + gap
        panel_y = court_top
        panel_h = min(court_h, height - panel_y - margin)
    else:
        panel_w = width - 2 * margin
        available_w = width - 2 * margin
        available_h = max(200.0, height * 0.54)
        scale = min(available_w / COURT_WIDTH_FT, available_h / COURT_LENGTH_FT)
        court_w = COURT_WIDTH_FT * scale
        court_h = COURT_LENGTH_FT * scale
        court_left = (width - court_w) / 2.0
        court_top = margin
        panel_x = margin
        panel_y = court_top + court_h + 18.0
        panel_h = max(120.0, height - panel_y - margin)
    return _Layout(
        width=width,
        height=height,
        court_left=court_left,
        court_top=court_top,
        scale=scale,
        panel_x=panel_x,
        panel_y=panel_y,
        panel_w=panel_w,
        panel_h=panel_h,
    )


def _world_path(layout: _Layout, points: Sequence[Point], close: bool = False) -> str:
    if not points:
        return ""
    coords = [layout.xy(point) for point in points]
    command = [f"M {coords[0][0]:.2f},{coords[0][1]:.2f}"]
    command.extend(f"L {x:.2f},{y:.2f}" for x, y in coords[1:])
    if close:
        command.append("Z")
    return " ".join(command)


def _arc_points(center: Point, radius: float, start_deg: float, end_deg: float, steps: int = 48) -> list[Point]:
    steps = max(2, steps)
    return [
        (
            center[0] + radius * math.cos(math.radians(start_deg + (end_deg - start_deg) * i / steps)),
            center[1] + radius * math.sin(math.radians(start_deg + (end_deg - start_deg) * i / steps)),
        )
        for i in range(steps + 1)
    ]


def _court_svg(layout: _Layout) -> list[str]:
    """Draw the fixed NBA half-court geometry in the repository's coordinate system."""

    x0, y0 = layout.xy((0.0, 0.0))
    x1, y1 = layout.xy((COURT_WIDTH_FT, COURT_LENGTH_FT))
    stroke = "#202a34"
    light = "#8a96a3"
    line = max(1.25, layout.scale * 0.13)
    court = [
        f'<g id="court" data-court="nba-half-court" stroke="{stroke}" stroke-width="{line:.2f}" fill="none" stroke-linecap="round" stroke-linejoin="round">',
        f'<rect x="{x0:.2f}" y="{y1:.2f}" width="{layout.court_width:.2f}" height="{layout.court_height:.2f}" fill="#ffffff" stroke="{stroke}"/>',
    ]
    # Paint and free-throw circle.
    paint_a = layout.xy((PAINT_X[0], 0.0))
    paint_b = layout.xy((PAINT_X[1], PAINT_Y))
    court.append(
        f'<rect x="{paint_a[0]:.2f}" y="{paint_b[1]:.2f}" width="{(PAINT_X[1] - PAINT_X[0]) * layout.scale:.2f}" height="{PAINT_Y * layout.scale:.2f}" fill="#f4f7fb" stroke="{light}"/>'
    )
    ft = layout.xy((25.0, 19.0))
    court.append(
        f'<circle cx="{ft[0]:.2f}" cy="{ft[1]:.2f}" r="{layout.radius(FREE_THROW_RADIUS):.2f}" stroke="{light}"/>'
    )
    # Backboard and rim at the baseline end.
    backboard_a = layout.xy((22.0, 4.0))
    backboard_b = layout.xy((28.0, 4.0))
    court.append(
        f'<path d="M {backboard_a[0]:.2f},{backboard_a[1]:.2f} L {backboard_b[0]:.2f},{backboard_b[1]:.2f}" stroke-width="{max(2.0, line * 1.4):.2f}"/>'
    )
    rim = layout.xy(BASKET)
    court.append(
        f'<circle cx="{rim[0]:.2f}" cy="{rim[1]:.2f}" r="{layout.radius(0.75):.2f}" stroke="#d65a2a" stroke-width="{max(1.5, line):.2f}"/>'
    )
    court.append(
        f'<path d="{_world_path(layout, _arc_points(BASKET, RESTRICTED_RADIUS, 0, 180, 24))}" stroke="{light}"/>'
    )
    # Three-point corner lines and arc.  The arc is sampled to keep the module
    # dependency-free while retaining the true NBA radius.
    left0 = layout.xy((THREE_CORNER_X[0], 0.0))
    left1 = layout.xy((THREE_CORNER_X[0], THREE_CORNER_Y))
    right0 = layout.xy((THREE_CORNER_X[1], 0.0))
    right1 = layout.xy((THREE_CORNER_X[1], THREE_CORNER_Y))
    court.append(f'<path d="M {left0[0]:.2f},{left0[1]:.2f} L {left1[0]:.2f},{left1[1]:.2f}" stroke="{light}"/>')
    court.append(f'<path d="M {right0[0]:.2f},{right0[1]:.2f} L {right1[0]:.2f},{right1[1]:.2f}" stroke="{light}"/>')
    court.append(
        f'<path d="{_world_path(layout, _arc_points(BASKET, THREE_RADIUS, 158.72, 21.28, 64))}" stroke="{stroke}"/>'
    )
    # Half-court line and a subtle center tick make the orientation unambiguous.
    half_a = layout.xy((0.0, COURT_LENGTH_FT))
    half_b = layout.xy((COURT_WIDTH_FT, COURT_LENGTH_FT))
    court.append(f'<path d="M {half_a[0]:.2f},{half_a[1]:.2f} L {half_b[0]:.2f},{half_b[1]:.2f}" stroke="{stroke}"/>')
    court.append(
        f'<path d="M {ft[0] - layout.radius(1.0):.2f},{half_a[1]:.2f} L {ft[0] + layout.radius(1.0):.2f},{half_a[1]:.2f}" stroke="{light}" stroke-dasharray="3 4"/>'
    )
    court.append(f'<text x="{x0 + 6:.2f}" y="{y0 + 18:.2f}" class="court-label">BASELINE | 0 FT</text>')
    court.append(f'<text x="{x1 - 38:.2f}" y="{y0 + 18:.2f}" class="court-label">HOOP</text>')
    court.append(f'<text x="{x0 + 6:.2f}" y="{y1 - 8:.2f}" class="court-label">HALF COURT | 47 FT</text>')
    court.append("</g>")
    return court


def _iter_entities(scene: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Normalize player/referee/ball collections while retaining source records."""

    result: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()

    def add(record: Any, default_kind: str) -> None:
        if not isinstance(record, Mapping):
            return
        item = dict(record)
        kind = _entity_kind(item, default_kind)
        identity = str(item.get("id", item.get("entity_ref", item.get("track_id", ""))))
        key = (kind, identity) if identity else (kind, str(len(result)))
        if identity and key in seen:
            return
        if identity:
            seen.add(key)
        item.setdefault("kind", kind)
        result.append(item)

    for key, default_kind in (("players", "player"), ("officials", "referee"), ("referees", "referee")):
        values = scene.get(key, [])
        if isinstance(values, Mapping):
            values = list(values.values())
        if isinstance(values, Sequence) and not isinstance(values, (str, bytes)):
            for value in values:
                add(value, default_kind)
    entities = scene.get("entities", [])
    if isinstance(entities, Mapping):
        entities = list(entities.values())
    if isinstance(entities, Sequence) and not isinstance(entities, (str, bytes)):
        for value in entities:
            add(value, "player")
    ball = scene.get("ball")
    if isinstance(ball, Mapping):
        add(ball, "ball")
    elif ball is not None:
        add({"id": "ball", "position": ball, "kind": "ball"}, "ball")
    return result


def _entity_id(record: Mapping[str, Any], index: int) -> str:
    return str(record.get("id", record.get("entity_ref", record.get("track_id", f"entity-{index + 1}"))))


def _trajectory_values(record: Mapping[str, Any]) -> list[Any]:
    value = record.get("trajectory", record.get("trail", record.get("history", [])))
    if isinstance(value, Mapping):
        value = value.get("points", value.get("samples", []))
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
        return list(value)
    return []


def _draw_trajectory(layout: _Layout, points: Sequence[Any], color: str, entity_id: str) -> tuple[list[str], int]:
    out: list[str] = []
    segments: list[list[Point]] = []
    current: list[Point] = []
    invalid = 0
    for value in points:
        point = _extract_point(value)
        if point is None:
            invalid += 1
            if len(current) >= 2:
                segments.append(current)
            current = []
        else:
            current.append(point)
    if len(current) >= 2:
        segments.append(current)
    for index, segment in enumerate(segments):
        out.append(
            f'<path class="trajectory" data-entity-id="{_esc(_attr_name(entity_id))}" d="{_esc(_world_path(layout, segment))}" fill="none" stroke="{color}" stroke-width="{max(1.4, layout.scale * 0.22):.2f}" stroke-linecap="round" stroke-linejoin="round" stroke-dasharray="5 5" opacity="0.52" aria-label="trajectory {index + 1}"/>'
        )
    return out, invalid


def _resolve_arrow_point(value: Any, by_id: Mapping[str, Point]) -> Point | None:
    if isinstance(value, str):
        return by_id.get(value)
    if isinstance(value, Mapping):
        ref = value.get("entity_id", value.get("entity_ref", value.get("track_id")))
        if ref is not None and not any(key in value for key in ("x", "y", "point", "position", "court_xy_ft", "court_xy_m", "xy")):
            return by_id.get(str(ref))
    return _extract_point(value)


def _arrow_color(kind: str) -> str:
    return {
        "pass": "#e57b20",
        "run": "#8957b8",
        "drive": "#c43d3d",
        "screen": "#138a72",
        "cut": "#8957b8",
        "movement": "#596675",
    }.get(kind, "#596675")


def _draw_arrow(layout: _Layout, arrow: Mapping[str, Any], by_id: Mapping[str, Point], index: int) -> tuple[list[str], bool]:
    start_value = arrow.get("from", arrow.get("start", arrow.get("source")))
    end_value = arrow.get("to", arrow.get("end", arrow.get("target")))
    start = _resolve_arrow_point(start_value, by_id)
    end = _resolve_arrow_point(end_value, by_id)
    if start is None or end is None:
        return [], False
    sx, sy = layout.xy(start)
    ex, ey = layout.xy(end)
    kind = str(arrow.get("kind", arrow.get("type", "movement")) or "movement").lower()
    marker_kind = kind if kind in {"pass", "run", "drive", "screen", "cut", "movement"} else "movement"
    color = _arrow_color(kind)
    dash = "7 5" if kind in {"run", "cut", "movement"} else "none"
    label = arrow.get("label", kind.upper())
    # A small bend keeps the single focus route readable without turning the board
    # into a bundle of straight spokes.  ``curve`` is expressed as a fraction of
    # the route length; negative values bend to the other side.
    curve = _number(arrow.get("curve", 0.0)) or 0.0
    if abs(curve) > _EPSILON:
        dx, dy = ex - sx, ey - sy
        distance = math.hypot(dx, dy) or 1.0
        mx, my = (sx + ex) / 2.0, (sy + ey) / 2.0
        cx = mx - (dy / distance) * distance * curve
        cy = my + (dx / distance) * distance * curve
        path = f"M {sx:.2f},{sy:.2f} Q {cx:.2f},{cy:.2f} {ex:.2f},{ey:.2f}"
    else:
        path = f"M {sx:.2f},{sy:.2f} L {ex:.2f},{ey:.2f}"
    mx, my = (sx + ex) / 2.0, (sy + ey) / 2.0
    out = [
        f'<path class="tactical-arrow arrow-{_attr_name(kind)}" data-arrow-index="{index}" data-arrow-kind="{_esc(kind)}" d="{path}" fill="none" stroke="{color}" stroke-width="{max(2.0, layout.scale * 0.3):.2f}" stroke-linecap="round" stroke-dasharray="{dash}" marker-end="url(#arrow-{marker_kind})" aria-label="{_esc(label)}"/>',
        f'<text x="{mx + 5:.2f}" y="{my - 5:.2f}" class="arrow-label" fill="{color}">{_esc(label)}</text>',
    ]
    return out, True


def _presentation(scene: Mapping[str, Any]) -> Mapping[str, Any]:
    """Read the optional presentation policy without changing the fact contract.

    The world model may contain many trajectories, routes, and Gaussian fields.  A
    tactical board should select the one explanation that is currently useful.  The
    producer owns that interpretation; the renderer only applies deterministic caps
    after checking ``mode=focused``.  Without the policy, legacy scenes render exactly
    as before.
    """

    value = scene.get("presentation", scene.get("display", {}))
    return value if isinstance(value, Mapping) else {}


def _focused_records(value: Any, policy: Mapping[str, Any], name: str, default_limit: int) -> list[Any]:
    """Return records selected for the focused board view.

    ``active=true`` or a numeric ``priority`` are the producer's evidence-backed
    choice.  Ties retain source order so the output remains deterministic.  The
    policy never invents geometry and does not affect the underlying WorldState.
    """

    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)):
        return []
    records = list(value)
    mode = str(policy.get("mode", "") or "").lower()
    if mode not in {"focused", "focus", "minimal"}:
        return records
    limit_value = _number(policy.get(f"max_{name}", default_limit))
    limit = max(0, int(limit_value if limit_value is not None else default_limit))
    if limit == 0:
        return []
    ranked = list(enumerate(records))

    def rank(pair: tuple[int, Any]) -> tuple[int, float, int]:
        index, record = pair
        if not isinstance(record, Mapping):
            return (0, 0.0, index)
        active = 1 if record.get("active") is True or record.get("display") in {"focus", "primary"} else 0
        priority = _number(record.get("priority", record.get("score", 0.0))) or 0.0
        return (active, priority, -index)

    ranked.sort(key=rank, reverse=True)
    return [record for _, record in ranked[:limit]]


def _space_kind(record: Mapping[str, Any]) -> str:
    value = str(record.get("kind", record.get("type", "")) or "").lower()
    if value in {"defense", "defensive", "defender", "control"}:
        return "defense"
    return "offense"


def _space_dimensions(record: Mapping[str, Any]) -> tuple[float, float] | None:
    rx = _number(record.get("rx", record.get("radius_x")))
    ry = _number(record.get("ry", record.get("radius_y")))
    if rx is None or ry is None:
        sigma = record.get("sigma")
        if isinstance(sigma, Sequence) and not isinstance(sigma, (str, bytes)) and len(sigma) >= 2:
            rx = _number(sigma[0])
            ry = _number(sigma[1])
        elif _number(sigma) is not None:
            rx = ry = _number(sigma)
    if rx is None or ry is None:
        radius = _number(record.get("radius"))
        if radius is not None:
            rx = ry = radius
    if rx is None or ry is None or rx <= 0 or ry <= 0:
        return None
    return rx, ry


def _draw_space(layout: _Layout, record: Mapping[str, Any], index: int) -> tuple[list[str], bool]:
    center = _extract_point(record, ("center", "mu", "position", "point"))
    dimensions = _space_dimensions(record)
    if center is None or dimensions is None:
        return [], False
    cx, cy = layout.xy(center)
    rx, ry = dimensions
    kind = _space_kind(record)
    color = "#1769e0" if kind == "offense" else "#7d8792"
    angle = _number(record.get("angle_deg", record.get("theta_deg", record.get("angle", 0)))) or 0.0
    label = record.get("label", "Offensive space" if kind == "offense" else "Defensive space")
    opacity = _number(record.get("opacity", 0.18))
    opacity = min(0.65, max(0.04, opacity if opacity is not None else 0.18))
    out = [
        f'<ellipse class="gaussian-space space-{kind}" data-space-index="{index}" data-space-kind="{kind}" data-model="gaussian" cx="{cx:.2f}" cy="{cy:.2f}" rx="{layout.radius(rx):.2f}" ry="{layout.radius(ry):.2f}" transform="rotate({-angle:.2f} {cx:.2f} {cy:.2f})" fill="{color}" fill-opacity="{opacity:.3f}" stroke="{color}" stroke-width="{max(1.2, layout.scale * 0.18):.2f}" stroke-dasharray="6 4" aria-label="{_esc(label)}"/>',
        f'<text x="{cx + layout.radius(rx) + 5:.2f}" y="{cy - layout.radius(ry) - 5:.2f}" class="space-label" fill="{color}">{_esc(label)}</text>',
    ]
    return out, True


def _gravity_record(scene: Mapping[str, Any]) -> Mapping[str, Any]:
    gravity = scene.get("gravity")
    if isinstance(gravity, Mapping):
        return gravity
    metrics = scene.get("metrics")
    if isinstance(metrics, Mapping):
        gravity = metrics.get("gravity")
        if isinstance(gravity, Mapping):
            return gravity
        if isinstance(gravity, Sequence) and gravity and isinstance(gravity[0], Mapping):
            return gravity[0]
    if isinstance(gravity, Sequence) and gravity and isinstance(gravity[0], Mapping):
        return gravity[0]
    return {}


def _metric_value(record: Mapping[str, Any], names: Sequence[str]) -> tuple[Any, str]:
    for name in names:
        if name not in record:
            continue
        value = record.get(name)
        if isinstance(value, Mapping):
            return value.get("value"), str(value.get("source", value.get("status", "unknown")) or "unknown")
        return value, str(record.get(f"{name}_source", record.get("source", "unknown")) or "unknown")
    return None, "unknown"


def _card_rect(x: float, y: float, width: float, height: float, title: str) -> list[str]:
    return [
        f'<g class="panel-card" data-card="{_attr_name(title)}">',
        f'<rect x="{x:.2f}" y="{y:.2f}" width="{width:.2f}" height="{height:.2f}" rx="7" fill="#f7f9fc" stroke="#d7dee7"/>',
        f'<text x="{x + 15:.2f}" y="{y + 24:.2f}" class="card-title">{_esc(title)}</text>',
    ]


def _draw_gravity_card(layout: _Layout, gravity: Mapping[str, Any]) -> list[str]:
    x = layout.panel_x
    y = layout.panel_y + 46
    w = layout.panel_w
    h = 185.0
    out = _card_rect(x, y, w, h, "GRAVITY | supplied metrics")
    rows = [
        ("expected", ("expected", "gravity_expected", "expected_value")),
        ("actual", ("actual", "gravity_actual", "actual_value")),
        ("proxy", ("proxy", "gravity_proxy", "proxy_value")),
    ]
    for index, (label, names) in enumerate(rows):
        value, source = _metric_value(gravity, names)
        row_y = y + 57 + index * 36
        out.append(f'<text x="{x + 15:.2f}" y="{row_y:.2f}" class="metric-label">{_esc(label)}</text>')
        out.append(f'<text x="{x + w - 104:.2f}" y="{row_y:.2f}" class="metric-value" text-anchor="end">{_esc(_fmt(value, 3, "-"))}</text>')
        out.append(f'<text x="{x + w - 15:.2f}" y="{row_y:.2f}" class="metric-source" text-anchor="end">{_esc(source)}</text>')
    note = gravity.get("note", "Actual and proxy are shown only when supplied")
    out.append(f'<text x="{x + 15:.2f}" y="{y + h - 17:.2f}" class="card-note">{_esc(note)}</text>')
    out.append("</g>")
    return out


def _draw_insights(layout: _Layout, scene: Mapping[str, Any]) -> list[str]:
    """Draw optional evidence-backed HUD callouts such as OPEN_ZONE or HELP_LATE.

    These are display records only.  The renderer never derives a duration or shot
    quality value; the producer must supply the value, unit, source and confidence.
    """

    records = scene.get("insights", scene.get("hud", []))
    if not isinstance(records, Sequence) or isinstance(records, (str, bytes)):
        return []
    out: list[str] = []
    palette = {
        "open_zone": "#20a06a",
        "shot_q": "#e57b20",
        "help_late": "#d63a88",
        "gravity": "#1e9bd7",
    }
    for index, record in enumerate(records):
        if not isinstance(record, Mapping):
            continue
        kind = str(record.get("kind", record.get("type", "insight")) or "insight").lower()
        title = str(record.get("label", kind.replace("_", " ")).upper())
        value = record.get("value", record.get("text"))
        if value is None:
            continue
        unit = str(record.get("unit", "") or "")
        source = str(record.get("source", record.get("provenance", "unknown")) or "unknown")
        if isinstance(value, Mapping):
            source = str(value.get("source", source) or source)
            unit = str(value.get("unit", unit) or unit)
            value = value.get("value", value.get("text"))
        if value is None:
            continue
        confidence = _number(record.get("confidence"))
        text_value = f"{_fmt(value, 2)}{unit}" if _number(value) is not None else str(value)
        if confidence is not None:
            text_value += f"  ·  conf {_fmt(confidence, 2)}"
        anchor = _extract_point(record, ("anchor", "position", "center", "point"))
        if anchor is None:
            # Keep a missing spatial anchor visible in the panel without inventing a
            # court position.  It is still useful as an evidence card.
            x = layout.panel_x
            y = layout.panel_y + 12 + index * 31
        else:
            ax, ay = layout.xy(anchor)
            x = min(max(layout.court_left + 8, ax - 70), layout.court_left + layout.court_width - 155)
            y = min(max(layout.court_top + 8, ay - 40), layout.court_top + layout.court_height - 38)
        color = palette.get(kind, "#596675")
        width = 148.0
        height = 29.0
        out.append(f'<g class="hud-insight" data-insight-kind="{_attr_name(kind)}" data-source="{_attr_name(source)}" aria-label="{_esc(title)}">')
        out.append(f'<rect x="{x:.2f}" y="{y:.2f}" width="{width:.2f}" height="{height:.2f}" rx="5" fill="#ffffff" fill-opacity="0.94" stroke="{color}" stroke-width="1.8"/>')
        out.append(f'<text x="{x + 9:.2f}" y="{y + 12:.2f}" class="hud-title" fill="{color}">{_esc(title)}</text>')
        out.append(f'<text x="{x + 9:.2f}" y="{y + 24:.2f}" class="hud-value">{_esc(text_value)}</text>')
        out.append(f'<title>{_esc(title)} · {_esc(text_value)} · {_esc(source)}</title>')
        out.append("</g>")
    return out


def _draw_legend(layout: _Layout, unknown_count: int, skipped_count: int) -> list[str]:
    x = layout.panel_x
    y = layout.panel_y + 244
    w = layout.panel_w
    h = max(190.0, layout.panel_h - 258.0)
    out = _card_rect(x, y, w, h, "LEGEND | evidence")
    entries = [
        ("#1769e0", "Offense / player", "observed"),
        ("#c43d3d", "Defense / player", "observed"),
        ("#e57b20", "Ball / pass", "observed"),
        ("#e47722", "Offensive Gaussian", "derived"),
        ("#2f6fb3", "Defensive Gaussian", "derived"),
        ("#707985", "Unknown projection", "unknown"),
    ]
    for index, (color, label, source) in enumerate(entries):
        row_y = y + 53 + index * 22
        if source == "unknown":
            out.append(f'<circle cx="{x + 23:.2f}" cy="{row_y - 4:.2f}" r="7" fill="#fff" stroke="{color}" stroke-dasharray="3 2"/>')
            out.append(f'<text x="{x + 23:.2f}" y="{row_y - 1:.2f}" text-anchor="middle" class="unknown-mark">?</text>')
        elif "Gaussian" in label:
            out.append(f'<ellipse cx="{x + 23:.2f}" cy="{row_y - 4:.2f}" rx="10" ry="6" fill="{color}" fill-opacity="0.18" stroke="{color}" stroke-dasharray="3 2"/>')
        else:
            out.append(f'<circle cx="{x + 23:.2f}" cy="{row_y - 4:.2f}" r="7" fill="{color}"/>')
        out.append(f'<text x="{x + 39:.2f}" y="{row_y:.2f}" class="legend-label">{_esc(label)}</text>')
        out.append(f'<text x="{x + w - 14:.2f}" y="{row_y:.2f}" text-anchor="end" class="metric-source">{_esc(source)}</text>')
    status_y = y + 53 + len(entries) * 22 + 10
    out.append(f'<path d="M {x + 14:.2f},{status_y:.2f} L {x + w - 14:.2f},{status_y:.2f}" stroke="#e0e6ed"/>')
    out.append(f'<text x="{x + 15:.2f}" y="{status_y + 21:.2f}" class="card-note">Projection gaps: {_esc(unknown_count)}</text>')
    out.append(f'<text x="{x + 15:.2f}" y="{status_y + 39:.2f}" class="card-note">Skipped geometry: {_esc(skipped_count)}</text>')
    out.append("</g>")
    return out


def _draw_unplaced(layout: _Layout, records: Sequence[Mapping[str, Any]], start_y: float, context: Mapping[str, Any] | None = None) -> list[str]:
    if not records:
        return []
    out = [f'<g class="unplaced-entities" data-count="{len(records)}">']
    y = start_y
    for record in records[:7]:
        kind = _entity_kind(record)
        team = _team_kind(record, kind, context)
        label = _label(record)
        out.append(f'<circle cx="{layout.panel_x + 16:.2f}" cy="{y - 4:.2f}" r="6" fill="#fff" stroke="{_color_for(team)}" stroke-dasharray="3 2"/>')
        out.append(f'<text x="{layout.panel_x + 16:.2f}" y="{y - 1:.2f}" text-anchor="middle" class="unknown-mark">?</text>')
        out.append(f'<text x="{layout.panel_x + 29:.2f}" y="{y:.2f}" class="card-note">{_esc(label)} | unknown position</text>')
        y += 17
    if len(records) > 7:
        out.append(f'<text x="{layout.panel_x + 29:.2f}" y="{y:.2f}" class="card-note">+ {len(records) - 7} more</text>')
    out.append("</g>")
    return out


def _styles() -> str:
    return """
      .title { font: 700 22px Arial, sans-serif; fill: #15202b; letter-spacing: .3px; }
      .subtitle { font: 12px Arial, sans-serif; fill: #687582; }
      .court-label { font: 10px Arial, sans-serif; fill: #6b7785; letter-spacing: .5px; }
      .card-title { font: 700 12px Arial, sans-serif; fill: #24313d; letter-spacing: .8px; }
      .metric-label { font: 12px Arial, sans-serif; fill: #40505e; }
      .metric-value { font: 700 16px Arial, sans-serif; fill: #14202b; }
      .metric-source { font: 10px Arial, sans-serif; fill: #77838e; }
      .card-note { font: 10px Arial, sans-serif; fill: #7b8792; }
      .legend-label { font: 11px Arial, sans-serif; fill: #40505e; }
      .arrow-label { font: 700 10px Arial, sans-serif; paint-order: stroke; stroke: #fff; stroke-width: 3px; }
      .space-label { font: 10px Arial, sans-serif; paint-order: stroke; stroke: #fff; stroke-width: 3px; }
      .unknown-mark { font: 700 10px Arial, sans-serif; fill: #707985; }
      .entity-label { font: 700 11px Arial, sans-serif; fill: #fff; pointer-events: none; }
      .ball-label { font: 700 9px Arial, sans-serif; fill: #fff; pointer-events: none; }
      .hud-title { font: 700 9px Arial, sans-serif; letter-spacing: .7px; }
      .hud-value { font: 700 11px Arial, sans-serif; fill: #16212b; }
      .focus-ring { pointer-events: none; }
    """


def _marker_defs(layout: _Layout) -> str:
    colors = {
        "pass": "#e57b20",
        "run": "#8957b8",
        "drive": "#c43d3d",
        "screen": "#138a72",
        "cut": "#8957b8",
        "movement": "#596675",
    }
    markers = []
    for kind, color in colors.items():
        markers.append(
            f'<marker id="arrow-{kind}" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto" markerUnits="strokeWidth"><path d="M 0,0 L 8,4 L 0,8 z" fill="{color}"/></marker>'
        )
    return (
        f'<defs><clipPath id="court-clip"><rect x="{layout.court_left:.2f}" '
        f'y="{layout.court_top:.2f}" width="{layout.court_width:.2f}" '
        f'height="{layout.court_height:.2f}"/></clipPath>'
        + "".join(markers) + "</defs>"
    )


def demo_scene() -> dict[str, Any]:
    """Return a compact, deterministic scene used by the CLI and smoke test."""

    return {
        "title": "Horns set | half-court read",
        "subtitle": "Focused read · 5 on 5 · one action, one opening, one defensive response",
        "canvas": {"width": 1200, "height": 900},
        "presentation": {
            "mode": "focused",
            "max_arrows": 1,
            "max_spaces": 2,
            "max_trajectories": 1,
        },
        "players": [
            # The demo deliberately contains a complete 5-on-5 frame. The first
            # version should show the world before it adds optional annotations.
            {"id": "o1", "label": "1", "team": "offense", "position": [25.0, 9.0], "active": True, "trajectory": [[25.0, 9.0], [26.0, 11.0], [28.0, 13.5]]},
            {"id": "o2", "label": "2", "team": "offense", "position": [7.0, 25.0], "trajectory": [[7.0, 25.0], [11.0, 26.0], [15.0, 25.0]]},
            {"id": "o3", "label": "3", "team": "offense", "position": [43.0, 25.0]},
            {"id": "o4", "label": "4", "team": "offense", "position": [17.0, 12.0]},
            {"id": "o5", "label": "5", "team": "offense", "position": [8.0, 33.0]},
            {"id": "d1", "label": "A", "team": "defense", "position": [28.5, 12.5]},
            {"id": "d2", "label": "B", "team": "defense", "position": [20.0, 19.0]},
            {"id": "d3", "label": "C", "team": "defense", "position": [39.0, 24.0]},
            {"id": "d4", "label": "D", "team": "defense", "position": [11.0, 23.0]},
            {"id": "d5", "label": "E", "team": "defense", "position": [25.0, 33.0]},
        ],
        "officials": [
            {"id": "r1", "label": "R", "position": [5.0, 8.0]},
            {"id": "r2", "label": "R2", "position": None, "projection": "unknown"},
        ],
        "ball": {"id": "ball", "position": [25.0, 9.0]},
        "arrows": [
            {"kind": "drive", "from": "o1", "to": [34.0, 18.0], "label": "DRIVE", "curve": 0.12, "active": True},
        ],
        "spaces": [
            {"kind": "offense", "center": [36.0, 24.0], "rx": 5.8, "ry": 3.2, "angle_deg": -18, "label": "open window", "active": True},
            {"kind": "defense", "center": [28.5, 14.0], "rx": 4.3, "ry": 2.4, "angle_deg": 24, "label": "help range", "active": True},
        ],
        "gravity": {
            "expected": {"value": 1.8, "source": "official"},
            "actual": {"value": 2.4, "source": "official"},
            "proxy": {"value": 0.6, "source": "computed_proxy"},
            "note": "Proxy is an explanatory field, not an NBA official replay field",
        },
        "insights": [
            {"kind": "open_zone", "label": "OPEN_ZONE", "value": 1.34, "unit": "s", "source": "window_race", "confidence": 0.86, "anchor": [34.0, 24.0]},
            {"kind": "shot_q", "label": "SHOT_Q", "value": 0.62, "source": "illustrative_example", "confidence": 0.99, "anchor": [25.0, 9.0]},
            {"kind": "help_late", "label": "HELP_LATE", "value": -0.4, "unit": "s", "source": "derived_window_race", "confidence": 0.71, "anchor": [28.5, 14.0]},
        ],
    }


def render_svg(scene: Mapping[str, Any], width: int | None = None, height: int | None = None) -> str:
    """Render a scene mapping to a standalone SVG document.

    The function is intentionally side-effect free.  Use :func:`render_to_file` or the
    CLI when a file is desired.
    """

    if not isinstance(scene, Mapping):
        raise TypeError("scene must be a mapping")
    canvas = scene.get("canvas") if isinstance(scene.get("canvas"), Mapping) else {}
    canvas_width = width if width is not None else canvas.get("width", scene.get("width", 1200))
    canvas_height = height if height is not None else canvas.get("height", scene.get("height", 900))
    width_number = _number(canvas_width) or 1200
    height_number = _number(canvas_height) or 900
    layout = _layout(int(width_number), int(height_number))
    team_context = {
        "offense_team": scene.get("offense_team", scene.get("possession_team")),
        "defense_team": scene.get("defense_team"),
    }
    title = str(scene.get("title", "NBA half-court tactical board"))
    subtitle = str(scene.get("subtitle", "Coordinates shown only when projected to court space"))
    presentation = _presentation(scene)

    entities = _iter_entities(scene)
    entity_points: dict[str, Point] = {}
    unplaced: list[Mapping[str, Any]] = []
    for index, entity in enumerate(entities):
        point = _extract_point(entity)
        entity_id = _entity_id(entity, index)
        if point is None:
            unplaced.append(entity)
        else:
            entity_points[entity_id] = point

    unknown_count = len(unplaced)
    skipped_geometry = 0
    svg: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{layout.width}" height="{layout.height}" viewBox="0 0 {layout.width} {layout.height}" role="img" aria-labelledby="board-title board-desc">',
        f"<title id=\"board-title\">{_esc(title)}</title>",
        f"<desc id=\"board-desc\">{_esc(subtitle)} Unknown projections remain unplaced.</desc>",
        f"<style>{_styles()}</style>",
        _marker_defs(layout),
        f'<rect width="{layout.width}" height="{layout.height}" fill="#ffffff"/>',
        f'<text x="{layout.court_left:.2f}" y="25" class="title">{_esc(title)}</text>',
        f'<text x="{layout.court_left:.2f}" y="42" class="subtitle">{_esc(subtitle)}</text>',
    ]
    svg.extend(_court_svg(layout))
    svg.extend(_draw_insights(layout, scene))

    # Trajectories are underneath current positions, arrows, and space annotations.
    # Current positions are always shown so the board communicates the complete
    # five-on-five world.  Focus policy applies only to explanatory layers.
    trajectory_entities = _focused_records(
        [entity for entity in entities if _trajectory_values(entity)],
        presentation,
        "trajectories",
        1,
    )
    trajectory_ids = {id(entity) for entity in trajectory_entities}
    for index, entity in enumerate(entities):
        values = _trajectory_values(entity)
        if not values or (presentation and id(entity) not in trajectory_ids):
            continue
        team = _team_kind(entity, _entity_kind(entity), team_context)
        paths, invalid = _draw_trajectory(layout, values, _color_for(team), _entity_id(entity, index))
        svg.extend(paths)
        skipped_geometry += invalid
    top_trajectories = scene.get("trajectories", [])
    selected_top_trajectories = _focused_records(top_trajectories, presentation, "trajectories", 1)
    if isinstance(selected_top_trajectories, Sequence) and not isinstance(selected_top_trajectories, (str, bytes)):
        for index, trajectory in enumerate(selected_top_trajectories):
            if not isinstance(trajectory, Mapping):
                continue
            values = trajectory.get("points", trajectory.get("trajectory", []))
            if not isinstance(values, Sequence) or isinstance(values, (str, bytes)):
                continue
            entity_id = str(trajectory.get("entity_id", trajectory.get("id", f"trajectory-{index + 1}")))
            color = _color_for(_team_kind(trajectory, "player", team_context))
            paths, invalid = _draw_trajectory(layout, list(values), color, entity_id)
            svg.extend(paths)
            skipped_geometry += invalid

    # Gaussian spaces are clipped by the court group in the browser naturally; all
    # centers still have to be valid so an unknown projection cannot become a fake oval.
    svg.append(f'<g id="spaces" clip-path="url(#court-clip)">')
    spaces = _focused_records(scene.get("spaces", []), presentation, "spaces", 2)
    for index, space in enumerate(spaces):
        if isinstance(space, Mapping):
            rendered, valid = _draw_space(layout, space, index)
            svg.extend(rendered)
            if not valid:
                skipped_geometry += 1
    svg.append("</g>")

    svg.append('<g id="arrows">')
    arrows = _focused_records(scene.get("arrows", scene.get("actions", [])), presentation, "arrows", 1)
    if isinstance(arrows, Sequence) and not isinstance(arrows, (str, bytes)):
        for index, arrow in enumerate(arrows):
            if isinstance(arrow, Mapping):
                rendered, valid = _draw_arrow(layout, arrow, entity_points, index)
                svg.extend(rendered)
                if not valid:
                    skipped_geometry += 1
    svg.append("</g>")

    # Current entities sit on top of all explanatory fields.
    svg.append('<g id="entities" clip-path="url(#court-clip)">')
    for index, entity in enumerate(entities):
        point = _extract_point(entity)
        if point is None:
            continue
        kind = _entity_kind(entity)
        team = _team_kind(entity, kind, team_context)
        color = _color_for(team)
        x, y = layout.xy(point)
        entity_id = _attr_name(_entity_id(entity, index))
        label = _label(entity)
        if kind == "ball":
            radius = max(6.0, layout.radius(0.65))
            svg.append(f'<g class="entity ball" data-entity-id="{entity_id}" data-entity-kind="ball" aria-label="ball">')
            svg.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{radius:.2f}" fill="{color}" stroke="#8f431a" stroke-width="1.2"/>')
            svg.append(f'<text x="{x:.2f}" y="{y + 3:.2f}" text-anchor="middle" class="ball-label">B</text>')
            svg.append("</g>")
        else:
            radius = max(10.0, min(16.0, layout.radius(0.85)))
            svg.append(f'<g class="entity {kind}" data-entity-id="{entity_id}" data-team="{team}" aria-label="{_esc(label)}">')
            stroke = "#1e2933" if kind == "referee" else "#ffffff"
            dash = ' stroke-dasharray="3 2"' if team == "unknown" else ""
            if entity.get("active") is True or entity.get("display") in {"focus", "primary"}:
                svg.append(f'<circle class="focus-ring" cx="{x:.2f}" cy="{y:.2f}" r="{radius + 5:.2f}" fill="none" stroke="{color}" stroke-width="1.2" stroke-opacity="0.44"/>')
            svg.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{radius:.2f}" fill="{color}" stroke="{stroke}" stroke-width="1.6"{dash}/>')
            svg.append(f'<text x="{x:.2f}" y="{y + 4:.2f}" text-anchor="middle" class="entity-label">{_esc(label)}</text>')
            svg.append(f'<title>{_esc(label)} · {_esc(team)}</title>')
            svg.append("</g>")
    svg.append("</g>")

    # Side panel and unknown-coordinate audit trail.
    svg.append(f'<g id="panel" data-panel="metrics" aria-label="metrics and legend">')
    svg.extend(_draw_gravity_card(layout, _gravity_record(scene)))
    svg.extend(_draw_legend(layout, unknown_count, skipped_geometry))
    if unplaced:
        svg.extend(_draw_unplaced(layout, unplaced, layout.panel_y + layout.panel_h - 92, team_context))
    svg.append("</g>")
    svg.append("</svg>")
    return "\n".join(svg) + "\n"


def render_to_file(scene: Mapping[str, Any], output: str | Path, width: int | None = None, height: int | None = None) -> Path:
    """Render and write UTF-8 SVG, returning the resolved output path."""

    path = Path(output)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_svg(scene, width=width, height=height), encoding="utf-8")
    return path


def _load_scene(path: Path) -> Mapping[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        value = json.load(handle)
    if not isinstance(value, Mapping):
        raise ValueError("input JSON must contain an object")
    return value


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Render a pure-Python SVG NBA half-court tactics board")
    parser.add_argument("--input", type=Path, help="JSON scene file; omitted with --demo")
    parser.add_argument("--output", type=Path, required=True, help="output SVG path")
    parser.add_argument("--width", type=int, help="override SVG width")
    parser.add_argument("--height", type=int, help="override SVG height")
    parser.add_argument("--demo", action="store_true", help="render the bundled deterministic demo scene")
    args = parser.parse_args(argv)
    if args.input is not None and args.demo:
        parser.error("use either --input or --demo, not both")
    if args.input is None and not args.demo:
        parser.error("--input or --demo is required")
    try:
        scene = demo_scene() if args.demo else _load_scene(args.input)
        output = render_to_file(scene, args.output, width=args.width, height=args.height)
    except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
        print(f"tactical-board: {exc}", file=sys.stderr)
        return 2
    print(output)
    return 0


if __name__ == "__main__":  # pragma: no cover - exercised by the CLI smoke command
    raise SystemExit(main())
