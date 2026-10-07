"""Apply Marble-style scale/ground metadata and a 3x3+translation transform.

This utility only transforms numeric coordinates in a JSON list. It does not
decode SPZ/PLY; the renderer/decoder remains responsible for Gaussian fields.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def mat_vec(matrix, vector):
    return [sum(matrix[row][col] * vector[col] for col in range(3)) for row in range(3)]


def to_metric(point_raw, metric_scale_factor, ground_plane_offset):
    point = [float(v) * metric_scale_factor for v in point_raw]
    point[1] -= ground_plane_offset
    return point


def to_court(point_metric, rotation_3x3, translation_m):
    return [a + b for a, b in zip(mat_vec(rotation_3x3, point_metric), translation_m)]


def transform(points, semantics, transform):
    scale = semantics["metric_scale_factor"]
    offset = semantics["ground_plane_offset"]
    rotation = transform["rotation_3x3"]
    translation = transform["translation_m"]
    if scale is None or offset is None or rotation is None or translation is None:
        raise ValueError("metric scale, ground offset, rotation and translation are required")
    return [to_court(to_metric(point, scale, offset), rotation, translation) for point in points]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("scene_json", type=Path, help="scene manifest or metadata JSON")
    parser.add_argument("--points", type=Path, required=True, help="JSON array of raw [x,y,z] points")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    scene = json.loads(args.scene_json.read_text(encoding="utf-8"))
    points = json.loads(args.points.read_text(encoding="utf-8"))
    result = transform(points, scene["semantics"], scene["transform_raw_to_court"])
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"transformed {len(result)} points -> {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
