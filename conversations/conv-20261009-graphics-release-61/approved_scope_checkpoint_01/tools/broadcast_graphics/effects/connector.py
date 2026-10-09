"""Outlined relationship connector with evidence-gated directional material."""

from __future__ import annotations

import cv2
import numpy as np

from ..geometry import clipped_int_points
from .common import canvas, dashed_polyline


DIRECTED_RELATIONS = {"directed_relationship", "observed_motion_prefix"}


def render(
    shape_hw: tuple[int, int], geometry: dict, style: dict, *, direction_approved: bool = False
) -> tuple[np.ndarray, dict]:
    height, width = shape_hw
    points = clipped_int_points(geometry["points_px"], width, height)
    if len(points) < 2:
        raise ValueError("connector needs at least two points")
    relation_kind = str(geometry.get("relation_kind", "relationship"))
    if relation_kind.lower() in {"ball_flight", "measured_ball_flight"}:
        raise ValueError("connector cannot claim measured ball flight")
    scale = max(1.0, width / 1280.0)
    out = canvas(shape_hw)
    outer = max(5, round(8 * scale))
    inner = max(2, round(3.5 * scale))
    cv2.polylines(out, [points], False, (4, 6, 8, 220), outer, cv2.LINE_AA)
    cv2.polylines(out, [points], False, (246, 247, 250, 245), inner, cv2.LINE_AA)
    dashed_polyline(out, points, (40, 45, 230, 255), max(1, round(1.7 * scale)), 14 * scale, 10 * scale)
    directed = (
        relation_kind in DIRECTED_RELATIONS
        and direction_approved is True
        and geometry.get("approved_direction") is True
        and bool(geometry.get("direction_evidence_ref_ids"))
    )
    metrics = {"semantic": "relationship_not_measured_ball_flight", "relation_kind": relation_kind,
               "direction_status": "APPROVED" if directed else "UNDIRECTED"}
    if directed:
        tip = points[-1].astype(np.float64)
        previous = next((point.astype(np.float64) for point in reversed(points[:-1])
                         if np.linalg.norm(tip - point) > 1e-6), None)
        if previous is None:
            raise ValueError("directed connector needs a nonzero terminal segment")
        vector = tip - previous
        segment_length = float(np.linalg.norm(vector))
        unit = vector / segment_length
        normal = np.array([-unit[1], unit[0]])
        length = min(28.0 * scale, segment_length * 0.7)
        half_width = min(12.0 * scale, length * 0.45)
        base = tip - unit * length
        arrow = np.rint([tip, base + normal * half_width, base - normal * half_width]).astype(np.int32)
        cv2.fillConvexPoly(out, arrow, (246, 247, 250, 255), cv2.LINE_AA)
        cv2.polylines(out, [arrow], True, (4, 6, 8, 255), max(2, round(3 * scale)), cv2.LINE_AA)
        centroid = np.mean(arrow, axis=0)
        accent = np.rint(centroid + (arrow - centroid) * 0.5).astype(np.int32)
        cv2.fillConvexPoly(out, accent, (30, 38, 228, 255), cv2.LINE_AA)
        metrics["arrowhead_points_px"] = arrow.tolist()
    else:
        end = tuple(points[-1])
        cv2.circle(out, end, max(4, round(6 * scale)), (245, 247, 255, 255), -1, cv2.LINE_AA)
        cv2.circle(out, end, max(2, round(3 * scale)), (30, 38, 228, 255), -1, cv2.LINE_AA)
        if relation_kind in DIRECTED_RELATIONS:
            metrics["direction_status"] = "UNSUPPORTED_DIRECTION_EVIDENCE"
    return out, metrics

