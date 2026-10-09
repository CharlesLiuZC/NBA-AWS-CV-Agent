"""Render a validated ``freeze_scene.v1`` with Blender 4.2 or newer.

The module deliberately has no top-level Blender import.  This keeps argument
parsing, schema validation, and CI contract tests usable on ordinary Python.
"""

from __future__ import annotations

import argparse
from bisect import bisect_right
import hashlib
import importlib
import json
import math
import os
import re
import sys
import traceback
from pathlib import Path
from typing import Any, Iterable


PIPELINE_DIR = Path(__file__).resolve().parent
if str(PIPELINE_DIR) not in sys.path:
    sys.path.insert(0, str(PIPELINE_DIR))

from validate_freeze_scene import (  # noqa: E402
    AssetPackValidationError,
    COURT_LENGTH_M,
    COURT_WIDTH_M,
    FreezeSceneValidationError,
    ResolvedAssetPack,
    load_scene,
    resolve_asset_pack,
)


FPS = 30
OUTPUT_NAME = "freeze.mp4"
MANIFEST_NAME = "freeze_manifest.json"
EXPECTED_BONES = frozenset(
    {
        "root",
        "pelvis",
        "spine",
        "chest",
        "neck",
        "head",
        "clavicle.L",
        "upper_arm.L",
        "lower_arm.L",
        "hand.L",
        "clavicle.R",
        "upper_arm.R",
        "lower_arm.R",
        "hand.R",
        "upper_leg.L",
        "lower_leg.L",
        "foot.L",
        "toe.L",
        "upper_leg.R",
        "lower_leg.R",
        "foot.R",
        "toe.R",
    }
)

DISCOURSE_COLORS = {
    "O": (0.08, 0.72, 0.92, 1.0),
    "D": (0.96, 0.62, 0.10, 1.0),
    "S": (0.72, 0.30, 0.92, 1.0),
    "F": (0.16, 0.78, 0.38, 1.0),
}
DISCOURSE_NAMES = {"O": "OBSERVED", "D": "DERIVED", "S": "SCENARIO", "F": "OFFICIAL"}

PART_OFFSETS = {
    "nose": (0.0, 0.0, 1.88),
    "left_eye": (-0.04, 0.0, 1.90),
    "right_eye": (0.04, 0.0, 1.90),
    "left_ear": (-0.11, 0.0, 1.88),
    "right_ear": (0.11, 0.0, 1.88),
    "left_shoulder": (-0.28, 0.0, 1.56),
    "right_shoulder": (0.28, 0.0, 1.56),
    "left_elbow": (-0.57, 0.0, 1.29),
    "right_elbow": (0.57, 0.0, 1.29),
    "left_wrist": (-0.71, 0.0, 1.02),
    "right_wrist": (0.71, 0.0, 1.02),
    "left_hip": (-0.14, 0.0, 0.94),
    "right_hip": (0.14, 0.0, 0.94),
    "left_knee": (-0.18, 0.0, 0.52),
    "right_knee": (0.18, 0.0, 0.52),
    "left_ankle": (-0.19, 0.0, 0.10),
    "right_ankle": (0.19, 0.0, 0.10),
}


def parse_resolution(value: str) -> tuple[int, int]:
    match = re.fullmatch(r"(\d+)[xX](\d+)", value)
    if not match:
        raise argparse.ArgumentTypeError("resolution must use WIDTHxHEIGHT, for example 1920x1080")
    width, height = (int(match.group(1)), int(match.group(2)))
    if width < 320 or height < 180 or width > 7680 or height > 4320:
        raise argparse.ArgumentTypeError("resolution must be within 320x180 and 7680x4320")
    if width % 2 or height % 2:
        raise argparse.ArgumentTypeError("H.264 resolution dimensions must be even")
    return width, height


def _blender_arguments() -> list[str]:
    if "--" in sys.argv:
        return sys.argv[sys.argv.index("--") + 1 :]
    return sys.argv[1:]


def parse_argv(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Render a freeze_scene.v1 clip in Blender")
    parser.add_argument("--scene", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--assets", required=True, type=Path)
    parser.add_argument("--engine", choices=("EEVEE", "CYCLES"), default="EEVEE")
    parser.add_argument("--res", type=parse_resolution, default=(1920, 1080), metavar="WIDTHxHEIGHT")
    return parser.parse_args(_blender_arguments() if argv is None else argv)


def court_xy_to_world(court_xy: Iterable[float], z: float = 0.0) -> tuple[float, float, float]:
    x, y = court_xy
    return (float(x), float(y), float(z))


def evidence_label(layer: dict[str, Any]) -> str:
    evidence_ref = layer["evidence_ref"]
    if len(evidence_ref) > 40:
        evidence_ref = evidence_ref[:25] + "..." + evidence_ref[-12:]
    return (
        f"[{layer['discourse']}:{DISCOURSE_NAMES[layer['discourse']]}] {layer['kind'].upper()}\n"
        f"REF: {evidence_ref}\n"
        f"ILLUSTRATIVE GEOMETRY / \u793a\u610f"
    )


def sample_ball_trajectory(trajectory: list[list[float]], t: float) -> tuple[float, float, float]:
    """Sample a time-parameterized trajectory with local quadratic interpolation.

    Values outside the observed trajectory are held at the nearest endpoint. For
    an interior time, the interval's adjacent three samples define one quadratic
    Lagrange polynomial independently for x, y, and z.
    """

    if len(trajectory) < 3:
        raise ValueError("ball trajectory requires at least three samples")
    times = [float(sample[0]) for sample in trajectory]
    if any(right <= left for left, right in zip(times, times[1:])):
        raise ValueError("ball trajectory sample times must be strictly increasing")
    if t <= times[0]:
        return tuple(float(value) for value in trajectory[0][1:4])
    if t >= times[-1]:
        return tuple(float(value) for value in trajectory[-1][1:4])

    interval = bisect_right(times, t) - 1
    start = min(max(interval - 1, 0), len(trajectory) - 3)
    samples = trajectory[start : start + 3]
    result: list[float] = []
    for coordinate_index in range(1, 4):
        value = 0.0
        for point_index, sample in enumerate(samples):
            basis = 1.0
            sample_t = float(sample[0])
            for other_index, other in enumerate(samples):
                if other_index != point_index:
                    other_t = float(other[0])
                    basis *= (t - other_t) / (sample_t - other_t)
            value += float(sample[coordinate_index]) * basis
        result.append(value)
    return tuple(result)


def _require_blender():
    try:
        bpy = importlib.import_module("bpy")
        mathutils = importlib.import_module("mathutils")
    except ImportError as exc:
        raise RuntimeError("render_freeze.py must render inside Blender 4.2 or newer") from exc
    version = tuple(getattr(bpy.app, "version", (0, 0, 0)))
    if version < (4, 2, 0):
        raise RuntimeError(f"Blender 4.2 or newer is required; found {version}")
    return bpy, mathutils.Vector


def _clear_scene(bpy) -> None:
    if bpy.context.object and bpy.context.object.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for collection in list(bpy.data.collections):
        if collection.users == 0:
            bpy.data.collections.remove(collection)


def _principled_input(node, *names: str):
    for name in names:
        socket = node.inputs.get(name)
        if socket is not None:
            return socket
    return None


def _material(
    bpy,
    name: str,
    rgba: tuple[float, float, float, float],
    *,
    emission: float = 0.0,
    metallic: float = 0.0,
    roughness: float = 0.55,
):
    material = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    material.diffuse_color = rgba
    material.use_nodes = True
    node = material.node_tree.nodes.get("Principled BSDF")
    if node:
        _principled_input(node, "Base Color").default_value = rgba
        _principled_input(node, "Roughness").default_value = roughness
        _principled_input(node, "Metallic").default_value = metallic
        alpha = _principled_input(node, "Alpha")
        if alpha:
            alpha.default_value = rgba[3]
        emission_color = _principled_input(node, "Emission Color", "Emission")
        emission_strength = _principled_input(node, "Emission Strength")
        if emission_color and emission:
            emission_color.default_value = rgba
        if emission_strength:
            emission_strength.default_value = emission
    if rgba[3] < 1.0:
        if hasattr(material, "surface_render_method"):
            material.surface_render_method = "DITHERED"
        elif hasattr(material, "blend_method"):
            material.blend_method = "BLEND"
        if hasattr(material, "use_transparency_overlap"):
            material.use_transparency_overlap = False
    return material


def _assign_material(obj, material) -> None:
    if getattr(obj, "data", None) is not None and hasattr(obj.data, "materials"):
        obj.data.materials.clear()
        obj.data.materials.append(material)


def _import_proxy_pack(bpy, pack: ResolvedAssetPack):
    before = set(bpy.data.objects)
    result = bpy.ops.import_scene.gltf(filepath=str(pack.glb_path))
    if "FINISHED" not in result:
        raise RuntimeError(f"Blender failed to import {pack.glb_path}: {result}")
    imported = [obj for obj in bpy.data.objects if obj not in before]
    if not imported:
        raise RuntimeError(f"Blender imported no objects from {pack.glb_path}")

    root = bpy.data.objects.new("FREEZE_PROXY_Y_UP_TO_Z_UP", None)
    bpy.context.scene.collection.objects.link(root)
    imported_set = set(imported)
    for obj in imported:
        if obj.parent not in imported_set:
            obj.parent = root
    # The procedural pack was authored with Y vertical and court length on Z.
    # +90 degrees around X maps (x, y, z) -> (x, -z, y): Z-up and yaw=0
    # facing +Y, matching retarget_map.json's local forward_axis=-Z.
    root.rotation_euler[0] = math.radians(90.0)
    root.location = (COURT_WIDTH_M / 2.0, COURT_LENGTH_M / 2.0, 0.0)

    armatures = [obj for obj in imported if obj.type == "ARMATURE"]
    by_team: dict[str, list[Any]] = {"HOU": [], "DAL": []}
    for armature in armatures:
        upper_name = armature.name.upper()
        for team in by_team:
            if upper_name.startswith(team + "_"):
                by_team[team].append(armature)
                break
        bone_names = {bone.name for bone in armature.data.bones}
        missing = EXPECTED_BONES - bone_names
        if missing:
            raise RuntimeError(f"{armature.name}: nba_humanoid_v1 bones missing: {sorted(missing)}")
    for team, team_armatures in by_team.items():
        team_armatures.sort(key=lambda obj: obj.name)
        if len(team_armatures) != 5:
            raise RuntimeError(f"proxy GLB must contain five {team} armatures; found {len(team_armatures)}")
    print(f"[render_freeze] imported monolithic proxy pack: {pack.glb_path}")
    return root, by_team


def _cjk_font(bpy):
    existing = bpy.data.fonts.get("freeze_scene_cjk")
    if existing is not None:
        return existing
    candidates = (
        Path("C:/Windows/Fonts/msyh.ttc"),
        Path("C:/Windows/Fonts/msyh.ttf"),
        Path("C:/Windows/Fonts/simhei.ttf"),
        Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
        Path("/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"),
        Path("/System/Library/Fonts/PingFang.ttc"),
    )
    for path in candidates:
        if path.is_file():
            font = bpy.data.fonts.load(str(path), check_existing=True)
            font.name = "freeze_scene_cjk"
            return font
    raise RuntimeError("no supported CJK font found; cannot render the required visible \u793a\u610f label")


def _new_text(
    bpy,
    body: str,
    location,
    camera,
    *,
    size: float = 0.32,
    name: str = "label",
    panel_size: tuple[float, float] = (2.4, 0.58),
    camera_space: bool = False,
):
    root = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(root)
    if camera_space:
        root.parent = camera
    else:
        constraint = root.constraints.new(type="TRACK_TO")
        constraint.target = camera
        constraint.track_axis = "TRACK_Z"
        constraint.up_axis = "UP_Y"
    root.location = location

    curve = bpy.data.curves.new(name + "_data", "FONT")
    curve.font = _cjk_font(bpy)
    curve.body = body
    curve.align_x = "CENTER"
    curve.align_y = "CENTER"
    curve.size = size
    curve.extrude = 0.0
    curve.bevel_depth = 0.0
    curve.space_line = 1.15
    text = bpy.data.objects.new(name + "_text", curve)
    bpy.context.scene.collection.objects.link(text)
    text.parent = root
    _assign_material(
        text,
        _material(bpy, "freeze_label_text", (1.0, 1.0, 1.0, 1.0), emission=0.8, roughness=0.42),
    )

    half_width, half_height = (panel_size[0] / 2.0, panel_size[1] / 2.0)
    mesh = bpy.data.meshes.new(name + "_panel_mesh")
    mesh.from_pydata(
        [
            (-half_width, -half_height, 0.0),
            (half_width, -half_height, 0.0),
            (half_width, half_height, 0.0),
            (-half_width, half_height, 0.0),
        ],
        [],
        [(0, 1, 2, 3)],
    )
    mesh.update()
    panel = bpy.data.objects.new(name + "_panel", mesh)
    bpy.context.scene.collection.objects.link(panel)
    panel.parent = root
    panel.location = (0.0, 0.0, -0.015)
    _assign_material(
        panel,
        _material(bpy, "freeze_label_panel", (0.008, 0.012, 0.020, 1.0), roughness=0.72),
    )
    return root


def _animate_visibility(obj, reveal_frame: int, end_frame: int, hide_frame: int | None = None) -> None:
    objects = [obj]
    for current in objects:
        objects.extend(current.children)

    hidden_frame = max(1, reveal_frame - 1)
    for current in objects:
        current.hide_render = True
        current.keyframe_insert(data_path="hide_render", frame=1)
        current.keyframe_insert(data_path="hide_render", frame=hidden_frame)
        current.hide_render = False
        current.keyframe_insert(data_path="hide_render", frame=reveal_frame)
        if hide_frame is not None:
            current.hide_render = False
            current.keyframe_insert(data_path="hide_render", frame=max(reveal_frame, hide_frame - 1))
            current.hide_render = True
            current.keyframe_insert(data_path="hide_render", frame=hide_frame)
        else:
            current.hide_render = False
            current.keyframe_insert(data_path="hide_render", frame=end_frame)
        action = getattr(getattr(current, "animation_data", None), "action", None)
        if action:
            for curve in action.fcurves:
                for point in curve.keyframe_points:
                    point.interpolation = "CONSTANT"


def _curve_object(bpy, name: str, points: list[tuple[float, float, float]], material, bevel: float = 0.045):
    curve = bpy.data.curves.new(name + "_data", "CURVE")
    curve.dimensions = "3D"
    curve.bevel_depth = bevel
    curve.bevel_resolution = 3
    spline = curve.splines.new("BEZIER")
    spline.bezier_points.add(len(points) - 1)
    for point, coordinate in zip(spline.bezier_points, points):
        point.co = coordinate
        point.handle_left_type = "AUTO"
        point.handle_right_type = "AUTO"
    obj = bpy.data.objects.new(name, curve)
    bpy.context.scene.collection.objects.link(obj)
    obj.data.materials.append(material)
    return obj


def _player_marker(bpy, camera, location, text: str, name: str, material) -> list[Any]:
    bpy.ops.mesh.primitive_torus_add(
        major_radius=0.34,
        minor_radius=0.035,
        major_segments=32,
        minor_segments=8,
        location=(location[0], location[1], 0.055),
    )
    ring = bpy.context.object
    ring.name = name + "_ring"
    ring.data.materials.append(material)
    label = _new_text(
        bpy,
        text,
        (location[0], location[1], 2.25),
        camera,
        size=0.14,
        name=name + "_label",
        panel_size=(2.4, 0.58),
    )
    return [ring, label]


def _freeze_action_at_phase(bpy, armature, clip: str, phase: float, end_frame: int) -> bool:
    candidates = [action for action in bpy.data.actions if clip.casefold() in action.name.casefold()]
    if not candidates:
        return False
    action = sorted(candidates, key=lambda item: item.name)[0]
    armature.animation_data_create()
    track = armature.animation_data.nla_tracks.new()
    track.name = "freeze_scene_clip"
    start, stop = action.frame_range
    strip = track.strips.new(action.name, 1, action)
    strip.use_animated_time = True
    strip.strip_time = start + float(phase) * max(0.0, stop - start)
    strip.keyframe_insert(data_path="strip_time", frame=1)
    strip.keyframe_insert(data_path="strip_time", frame=end_frame)
    return True


def place_players(bpy, camera, players: list[dict[str, Any]], by_team: dict[str, list[Any]], end_frame: int) -> None:
    illustrative_material = _material(
        bpy,
        "freeze_illustrative",
        (1.0, 0.30, 0.06, 0.72),
        emission=2.0,
        roughness=0.35,
    )
    assigned = {team: 0 for team in by_team}
    for player in players:
        team = player["team"]
        armature = by_team[team][assigned[team]]
        assigned[team] += 1
        world = court_xy_to_world(player["court_xy"])
        # Clear the builder's demo placement before applying the spec.  Because
        # the normalization root maps local (x, y, z) to world (x, -z, y), the
        # desired world (x, y, 0), after the root's corner-origin translation,
        # is authored-local (x-W/2, 0, -(y-L/2)).
        armature.location = (
            world[0] - COURT_WIDTH_M / 2.0,
            0.0,
            -(world[1] - COURT_LENGTH_M / 2.0),
        )
        armature.rotation_mode = "XYZ"
        armature.rotation_euler = (0.0, math.radians(float(player["yaw_deg"])), 0.0)
        armature["freeze_track_id"] = player["track_id"]

        fallback_reason: str | None = None
        if player["drive_mode"] == "retarget_per_frame":
            fallback_reason = "RETARGET V1 REST POSE"
        else:
            animation = player["animation"]
            if not _freeze_action_at_phase(
                bpy,
                armature,
                animation["clip"],
                animation["phase_at_t0"],
                end_frame,
            ):
                fallback_reason = f"CLIP UNAVAILABLE: {animation['clip']} / REST POSE"
        if fallback_reason:
            identity = player["identity"] or f"TRACK {player['track_id']}"
            print(
                f"[render_freeze] player {player['track_id']} ({identity}) uses illustrative fallback: "
                f"{fallback_reason}"
            )
            _player_marker(
                bpy,
                camera,
                world,
                f"{team} #{player['track_id']} {identity[:24]}\nILLUSTRATIVE / \u793a\u610f",
                f"player_{player['track_id']}_fallback",
                illustrative_material,
            )

        yaw = math.radians(float(player["yaw_deg"]))
        cos_yaw, sin_yaw = math.cos(yaw), math.sin(yaw)
        for part in player["illustrative_parts"]:
            dx, dy, dz = PART_OFFSETS[part]
            marker_location = (
                world[0] + dx * cos_yaw - dy * sin_yaw,
                world[1] + dx * sin_yaw + dy * cos_yaw,
                dz,
            )
            bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=8, radius=0.13, location=marker_location)
            marker = bpy.context.object
            marker.name = f"player_{player['track_id']}_{part}_illustrative"
            marker.display_type = "WIRE"
            marker.data.materials.append(illustrative_material)
            _new_text(
                bpy,
                f"ILLUSTRATIVE / \u793a\u610f: {part}",
                (marker_location[0], marker_location[1], marker_location[2] + 0.25),
                camera,
                size=0.11,
                name=marker.name + "_label",
                panel_size=(2.5, 0.34),
            )


def place_ball(bpy, ball: dict[str, Any], end_frame: int) -> None:
    orange = _material(bpy, "freeze_ball", (0.92, 0.24, 0.035, 1.0), roughness=0.68)
    location = court_xy_to_world(ball["xyz"][:2], ball["xyz"][2])
    bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, radius=0.12, location=location)
    obj = bpy.context.object
    obj.name = "freeze_ball"
    obj.data.materials.append(orange)
    if ball["frozen"]:
        return
    trajectory = ball["trajectory"]
    for frame in range(1, end_frame + 1):
        presentation_t = (frame - 1) / FPS
        x, y, z = sample_ball_trajectory(trajectory, presentation_t)
        obj.location = court_xy_to_world((x, y), z)
        obj.keyframe_insert(data_path="location", frame=frame)
    if obj.animation_data and obj.animation_data.action:
        for curve in obj.animation_data.action.fcurves:
            for point in curve.keyframe_points:
                point.interpolation = "LINEAR"


def build_camera(bpy, Vector, camera_spec: dict[str, Any], end_frame: int):
    data = bpy.data.cameras.new("freeze_camera_data")
    data.sensor_fit = "HORIZONTAL"
    data.sensor_width = 36.0
    camera = bpy.data.objects.new("freeze_camera", data)
    bpy.context.scene.collection.objects.link(camera)
    bpy.context.scene.camera = camera
    target = bpy.data.objects.new("freeze_camera_target", None)
    bpy.context.scene.collection.objects.link(target)
    target.empty_display_type = "PLAIN_AXES"
    target.empty_display_size = 0.35
    constraint = camera.constraints.new(type="TRACK_TO")
    constraint.name = "freeze_camera_look_at"
    constraint.target = target
    constraint.track_axis = "TRACK_NEGATIVE_Z"
    constraint.up_axis = "UP_Y"
    total_sec = float(camera_spec["total_sec"])
    for keyframe in camera_spec["keyframes"]:
        fraction = float(keyframe["t"]) / total_sec
        frame = 1 + round(fraction * (end_frame - 1))
        camera.location = Vector(keyframe["pos"])
        target.location = Vector(keyframe["look_at"])
        data.lens = data.sensor_width / (2.0 * math.tan(math.radians(float(keyframe["fov"])) / 2.0))
        camera.keyframe_insert(data_path="location", frame=frame)
        target.keyframe_insert(data_path="location", frame=frame)
        data.keyframe_insert(data_path="lens", frame=frame)
    interpolation = "BEZIER" if camera_spec["easing"] == "ease_in_out" else "LINEAR"
    for owner in (camera, target, data):
        action = getattr(getattr(owner, "animation_data", None), "action", None)
        if not action:
            continue
        for curve in action.fcurves:
            for point in curve.keyframe_points:
                point.interpolation = interpolation
                if interpolation == "BEZIER":
                    point.handle_left_type = "AUTO_CLAMPED"
                    point.handle_right_type = "AUTO_CLAMPED"
    return camera


def _attention_cone(bpy, material, index: int) -> list[Any]:
    center = (
        COURT_WIDTH_M / 2.0 - 2.0 + index * 0.8,
        COURT_LENGTH_M / 2.0 - 1.5 + index * 1.2,
        0.035,
    )
    mesh = bpy.data.meshes.new(f"attention_cone_{index}_mesh")
    mesh.from_pydata(
        [center, (center[0] - 2.0, center[1] + 4.0, center[2]), (center[0] + 2.0, center[1] + 4.0, center[2])],
        [],
        [(0, 1, 2)],
    )
    obj = bpy.data.objects.new(f"attention_cone_{index}", mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.data.materials.append(material)
    return [obj]


def _window_race(bpy, material, index: int) -> list[Any]:
    y = COURT_LENGTH_M / 2.0 - 3.0 + index * 1.5
    first = _curve_object(
        bpy,
        f"window_race_ball_{index}",
        [
            (COURT_WIDTH_M / 2.0 - 4.0, y, 0.10),
            (COURT_WIDTH_M / 2.0, y + 1.8, 1.1),
            (COURT_WIDTH_M / 2.0 + 4.0, y + 3.6, 0.10),
        ],
        material,
        bevel=0.055,
    )
    second = _curve_object(
        bpy,
        f"window_race_defender_{index}",
        [
            (COURT_WIDTH_M / 2.0 - 3.5, y + 4.0, 0.08),
            (COURT_WIDTH_M / 2.0 + 0.2, y + 2.9, 0.18),
            (COURT_WIDTH_M / 2.0 + 4.0, y + 3.6, 0.08),
        ],
        material,
        bevel=0.035,
    )
    return [first, second]


def _gaussian_control(bpy, material, index: int) -> list[Any]:
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=48,
        radius=2.1,
        depth=0.025,
        location=(COURT_WIDTH_M / 2.0, COURT_LENGTH_M / 2.0 + index * 1.1, 0.025),
    )
    obj = bpy.context.object
    obj.name = f"gaussian_control_{index}"
    obj.data.materials.append(material)
    return [obj]


def build_evidence_layers(
    bpy,
    camera,
    layers: list[dict[str, Any]],
    withdrawal: dict[str, Any] | None,
    end_frame: int,
) -> None:
    remove_ref = withdrawal["remove_evidence"] if withdrawal and withdrawal["enabled"] else None
    hide_frame = round(end_frame * 0.80) if remove_ref else None
    for index, layer in enumerate(layers):
        rgba = DISCOURSE_COLORS[layer["discourse"]]
        if layer.get("illustrative_parts"):
            rgba = (*rgba[:3], 0.35)
        else:
            rgba = (*rgba[:3], 0.42)
        material = _material(
            bpy,
            f"evidence_{layer['layer']}_{layer['discourse']}",
            rgba,
            emission=1.4,
            roughness=0.3,
        )
        if layer["kind"] == "attention_cone":
            objects = _attention_cone(bpy, material, index)
        elif layer["kind"] == "window_race":
            objects = _window_race(bpy, material, index)
        else:
            objects = _gaussian_control(bpy, material, index)
        column = index % 2
        row = index // 2
        label_location = (-0.59 if column == 0 else 0.59, 0.47 - row * 0.38, -3.0)
        label = _new_text(
            bpy,
            evidence_label(layer),
            label_location,
            camera,
            size=0.055,
            name=f"evidence_label_{layer['layer']}",
            panel_size=(1.12, 0.34),
            camera_space=True,
        )
        objects.append(label)
        reveal_fraction = 0.25 + (0.28 * index / max(1, len(layers) - 1))
        reveal_frame = max(2, round(end_frame * reveal_fraction))
        layer_hide = hide_frame if layer["evidence_ref"] == remove_ref else None
        for obj in objects:
            _animate_visibility(obj, reveal_frame, end_frame, layer_hide)

    if remove_ref and hide_frame is not None:
        removed_index = next(
            index for index, layer in enumerate(layers) if layer["evidence_ref"] == remove_ref
        )
        column = removed_index % 2
        row = removed_index // 2
        notice_location = (-0.59 if column == 0 else 0.59, 0.47 - row * 0.38, -3.0)
        short_ref = remove_ref if len(remove_ref) <= 40 else remove_ref[:25] + "..." + remove_ref[-12:]
        notice = _new_text(
            bpy,
            f"[WITHDRAWN]\nEVIDENCE: {short_ref}",
            notice_location,
            camera,
            size=0.06,
            name="withdrawal_notice",
            panel_size=(1.12, 0.34),
            camera_space=True,
        )
        _animate_visibility(notice, hide_frame, end_frame)


def _build_lighting(bpy, Vector) -> None:
    world = bpy.context.scene.world or bpy.data.worlds.new("freeze_world")
    bpy.context.scene.world = world
    world.use_nodes = True
    background = world.node_tree.nodes.get("Background")
    if background:
        background.inputs["Color"].default_value = (0.012, 0.018, 0.030, 1.0)
        background.inputs["Strength"].default_value = 0.28

    for name, location, energy, color, size in (
        (
            "key",
            (COURT_WIDTH_M / 2.0 - 8.0, COURT_LENGTH_M / 2.0 - 7.0, 14.0),
            1800.0,
            (1.0, 0.72, 0.50),
            8.0,
        ),
        (
            "fill",
            (COURT_WIDTH_M / 2.0 + 9.0, COURT_LENGTH_M / 2.0 + 3.0, 10.0),
            1300.0,
            (0.45, 0.68, 1.0),
            7.0,
        ),
        (
            "rim",
            (COURT_WIDTH_M / 2.0, COURT_LENGTH_M / 2.0 + 12.0, 8.0),
            1000.0,
            (0.75, 0.88, 1.0),
            5.0,
        ),
    ):
        data = bpy.data.lights.new(f"freeze_{name}_data", type="AREA")
        data.energy = energy
        data.color = color
        data.shape = "DISK"
        data.size = size
        light = bpy.data.objects.new(f"freeze_{name}", data)
        bpy.context.scene.collection.objects.link(light)
        light.location = location
        target = Vector((COURT_WIDTH_M / 2.0, COURT_LENGTH_M / 2.0, 0.8))
        direction = (target - light.location).to_track_quat("-Z", "Y")
        light.rotation_euler = direction.to_euler()


def _configure_render(bpy, output: Path, engine: str, resolution: tuple[int, int], end_frame: int) -> None:
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE_NEXT" if engine == "EEVEE" else "CYCLES"
    scene.frame_start = 1
    scene.frame_end = end_frame
    scene.render.fps = FPS
    scene.render.fps_base = 1.0
    scene.render.resolution_x, scene.render.resolution_y = resolution
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "FFMPEG"
    scene.render.ffmpeg.format = "MPEG4"
    scene.render.ffmpeg.codec = "H264"
    scene.render.ffmpeg.constant_rate_factor = "MEDIUM"
    scene.render.ffmpeg.ffmpeg_preset = "GOOD"
    scene.render.ffmpeg.gopsize = 15
    scene.render.ffmpeg.audio_codec = "AAC"
    scene.render.ffmpeg.audio_bitrate = 192
    scene.render.filepath = str(output)
    scene.render.use_file_extension = True
    scene.render.film_transparent = False
    scene.render.image_settings.color_mode = "RGB"
    scene.render.use_simplify = True
    scene.render.simplify_subdivision = 1
    if engine == "EEVEE" and hasattr(scene, "eevee") and hasattr(scene.eevee, "taa_render_samples"):
        scene.eevee.taa_render_samples = 16
    if engine == "CYCLES":
        scene.cycles.samples = 32
        scene.cycles.use_denoising = True
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except TypeError:
        pass


def render_scene(bpy, output: Path) -> None:
    print(f"[render_freeze] rendering {bpy.context.scene.frame_end} frames to {output}")
    result = bpy.ops.render.render(animation=True)
    if "FINISHED" not in result:
        raise RuntimeError(f"Blender render failed: {result}")
    if not output.is_file() or output.stat().st_size <= 0:
        raise RuntimeError(f"Blender did not create a non-empty {output.name}")


def write_manifest(
    output_dir: Path,
    *,
    duration_sec: float,
    resolution: tuple[int, int],
    source_scene_sha256: str,
) -> Path:
    manifest = {
        "duration_sec": duration_sec,
        "fps": FPS,
        "width": resolution[0],
        "height": resolution[1],
        "in_point_hint": 0.0,
        "source_scene_sha256": source_scene_sha256,
    }
    path = output_dir / MANIFEST_NAME
    path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def _source_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(argv: list[str] | None = None) -> int:
    args = parse_argv(argv)
    try:
        scene_spec = load_scene(args.scene)
        pack = resolve_asset_pack(args.assets)
    except (FreezeSceneValidationError, AssetPackValidationError) as exc:
        print(f"[render_freeze] CONTRACT ERROR: {exc}", file=sys.stderr)
        return 3

    try:
        source_sha256 = _source_sha256(args.scene)
        output_dir = args.out.resolve()
        output_dir.mkdir(parents=True, exist_ok=True)
        output = output_dir / OUTPUT_NAME
        bpy, Vector = _require_blender()
        _clear_scene(bpy)
        duration_sec = float(scene_spec["camera"]["total_sec"])
        end_frame = round(duration_sec * FPS)
        _configure_render(bpy, output, args.engine, args.res, end_frame)
        _import_root, by_team = _import_proxy_pack(bpy, pack)
        camera = build_camera(bpy, Vector, scene_spec["camera"], end_frame)
        place_players(bpy, camera, scene_spec["players"], by_team, end_frame)
        place_ball(bpy, scene_spec["ball"], end_frame)
        build_evidence_layers(
            bpy,
            camera,
            scene_spec["evidence_layers"],
            scene_spec.get("withdrawal_demo"),
            end_frame,
        )
        _build_lighting(bpy, Vector)
        bpy.context.scene.frame_set(1)
        render_scene(bpy, output)
        if _source_sha256(args.scene) != source_sha256:
            raise RuntimeError("source scene changed during rendering; manifest was not written")
        manifest_path = write_manifest(
            output_dir,
            duration_sec=duration_sec,
            resolution=args.res,
            source_scene_sha256=source_sha256,
        )
        print(f"[render_freeze] wrote {output}")
        print(f"[render_freeze] wrote {manifest_path}")
        return 0
    except Exception:
        print("[render_freeze] RENDER ERROR", file=sys.stderr)
        traceback.print_exc()
        return 1


def _running_in_blender() -> bool:
    return "blender" in Path(sys.executable).name.lower() or "blender" in Path(sys.argv[0]).name.lower()


def _exit(code: int) -> None:
    if code and _running_in_blender():
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(code)
    raise SystemExit(code)


if __name__ == "__main__":
    try:
        _exit(main())
    except SystemExit as exc:
        code = exc.code if isinstance(exc.code, int) else 1
        if code and _running_in_blender():
            sys.stdout.flush()
            sys.stderr.flush()
            os._exit(code)
        raise
