"""Auditable Gaussian space-control derivation.

This module is deliberately a pure consumer of canonical court observations. It
does not write ``FrameState`` and it never calls the official Gravity metric.
The returned values are a normalized, derived ``space_control_score``. They are
not probabilities and are not a replacement for NBA/AWS Gravity.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Iterable, Mapping, Sequence


SCHEMA_VERSION = "space_control.v1"


@dataclass(frozen=True)
class GaussianConfig:
    """Versioned, interpretable parameters in court-feet and seconds."""

    anticipation_s: float = 0.65
    sigma_base_ft: float = 3.0
    speed_forward_gain: float = 0.18
    speed_lateral_loss: float = 0.08
    distance_gain: float = 0.015
    lateral_floor_ft: float = 1.2
    amplitude: float = 1.0


@dataclass(frozen=True)
class PlayerVector:
    entity_id: str
    team: str
    court_xy_ft: tuple[float, float] | None
    velocity_ft_s: tuple[float, float] | None = None
    facing_deg: float | None = None
    ball_distance_ft: float | None = None
    confidence: float | None = None
    status: str = "observed"


@dataclass(frozen=True)
class GaussianSummary:
    entity_id: str
    team: str
    mu_ft: tuple[float, float]
    sigma_parallel_ft: float
    sigma_lateral_ft: float
    heading_deg: float
    amplitude: float


def _finite(value: object) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _point(value: object) -> tuple[float, float] | None:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)) or len(value) < 2:
        return None
    x, y = _finite(value[0]), _finite(value[1])
    return (x, y) if x is not None and y is not None else None


def _velocity(vector: PlayerVector) -> tuple[float, float]:
    point = vector.velocity_ft_s
    if point is not None:
        vx, vy = _finite(point[0]), _finite(point[1])
        if vx is not None and vy is not None and math.hypot(vx, vy) > 1e-9:
            return vx, vy
    # A heading is descriptive orientation only. It is never promoted to a
    # one-foot-per-second velocity when motion evidence is absent.
    return 0.0, 0.0


def summarize_player(vector: PlayerVector, config: GaussianConfig = GaussianConfig()) -> GaussianSummary | None:
    """Build one oriented Gaussian summary, or ``None`` for an unknown point."""

    if vector.status not in {"observed", "derived", "valid"} or vector.team in {"", "unknown", "REF"}:
        return None
    point = _point(vector.court_xy_ft)
    if point is None:
        return None
    vx, vy = _velocity(vector)
    speed = math.hypot(vx, vy)
    if speed > 1e-9:
        ux, uy = vx / speed, vy / speed
        heading = math.degrees(math.atan2(uy, ux))
    else:
        heading = _finite(vector.facing_deg) or 0.0
        radians = math.radians(heading)
        ux, uy = math.cos(radians), math.sin(radians)
    anticipation = max(0.0, config.anticipation_s)
    mu = (point[0] + anticipation * vx, point[1] + anticipation * vy)
    distance = max(0.0, _finite(vector.ball_distance_ft) or 0.0)
    scale = config.sigma_base_ft * (1.0 + config.distance_gain * distance)
    sigma_parallel = max(0.1, scale * (1.0 + config.speed_forward_gain * speed))
    sigma_lateral = max(config.lateral_floor_ft, scale * (1.0 - config.speed_lateral_loss * speed))
    # Confidence is returned as provenance by the caller; scaling the physical
    # peak by confidence would make an uncertain defender look absent.
    amplitude = max(0.0, config.amplitude)
    return GaussianSummary(vector.entity_id, vector.team, mu, sigma_parallel, sigma_lateral, heading, amplitude)


def gaussian_value(summary: GaussianSummary, point_ft: tuple[float, float]) -> float:
    """Evaluate the oriented Gaussian at a court point."""

    theta = math.radians(summary.heading_deg)
    dx, dy = point_ft[0] - summary.mu_ft[0], point_ft[1] - summary.mu_ft[1]
    parallel = dx * math.cos(theta) + dy * math.sin(theta)
    lateral = -dx * math.sin(theta) + dy * math.cos(theta)
    exponent = -0.5 * ((parallel / summary.sigma_parallel_ft) ** 2 + (lateral / summary.sigma_lateral_ft) ** 2)
    return summary.amplitude * math.exp(exponent)


def derive_space_control(
    players: Iterable[PlayerVector],
    grid: Sequence[Sequence[tuple[float, float]]],
    *,
    config: GaussianConfig = GaussianConfig(),
    team_a: str = "HOU",
    team_b: str = "DAL",
) -> dict:
    """Return an auditable net field on a supplied court grid.

    ``grid`` must already be in canonical court feet. Missing or invalid player
    coordinates are retained in ``unknown_entities`` and do not get a guessed
    position. The result is suitable for a derived sidecar/ScenePacket field.
    """

    summaries: list[GaussianSummary] = []
    unknown: list[str] = []
    for player in players:
        summary = summarize_player(player, config)
        if summary is None:
            unknown.append(player.entity_id)
        else:
            summaries.append(summary)
    field: list[list[float | None]] = []
    for row in grid:
        output_row: list[float | None] = []
        for point in row:
            court_point = _point(point)
            if court_point is None:
                output_row.append(None)
                continue
            offense = sum(gaussian_value(s, court_point) for s in summaries if s.team == team_a)
            defense = sum(gaussian_value(s, court_point) for s in summaries if s.team == team_b)
            denominator = offense + defense
            output_row.append(round((offense - defense) / denominator, 6) if denominator > 1e-12 else 0.0)
        field.append(output_row)
    return {
        "schema_version": SCHEMA_VERSION,
        "status": "derived" if summaries else "insufficient",
        "metric_name": "space_control_score",
        "unit": "normalized",
        "is_probability": False,
        "official_metric": None,
        "field": field if summaries else [],
        "players": [
            {
                "entity_id": s.entity_id,
                "team": s.team,
                "mu_ft": list(s.mu_ft),
                "sigma_parallel_ft": round(s.sigma_parallel_ft, 6),
                "sigma_lateral_ft": round(s.sigma_lateral_ft, 6),
                "heading_deg": round(s.heading_deg, 6),
                "amplitude": round(s.amplitude, 6),
            }
            for s in summaries
        ],
        "unknown_entities": unknown,
        "provenance": {
            "source": "world_state_observations",
            "method": "oriented_gaussian_v1",
            "config": config.__dict__,
            "notes": [
                "derived from canonical court-feet observations",
                "not official Gravity",
                "not calibrated probability",
                f"team_a={team_a}; team_b={team_b}",
            ],
        },
    }


__all__ = ["GaussianConfig", "PlayerVector", "GaussianSummary", "derive_space_control", "gaussian_value", "summarize_player"]
