"""Validate ``freeze_scene.v1`` inputs without importing Blender.

The renderer treats this module as its fail-closed boundary.  Keep it limited to
the Python standard library so CI can validate scenes and collect renderer tests
on machines that do not have ``bpy`` installed.
"""

from __future__ import annotations

import argparse
import json
import math
import struct
import sys
from dataclasses import dataclass
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any, NoReturn


SCHEMA_VERSION = "freeze_scene.v1"
COURT_WIDTH_M = 15.24
COURT_LENGTH_M = 28.6512
SUPPORTED_TEAMS = frozenset({"HOU", "DAL"})
DRIVE_MODES = frozenset({"animation_clip", "retarget_per_frame"})
DISCOURSE_TYPES = frozenset({"O", "D", "S", "F"})
EVIDENCE_KINDS = frozenset({"attention_cone", "window_race", "gaussian_control"})
POSE_SOURCES = frozenset({"ftv4", "pose_n", "pose_s_r3b"})
RENDER_FPS = 30
POSE_PARTS = (
    "nose",
    "left_eye",
    "right_eye",
    "left_ear",
    "right_ear",
    "left_shoulder",
    "right_shoulder",
    "left_elbow",
    "right_elbow",
    "left_wrist",
    "right_wrist",
    "left_hip",
    "right_hip",
    "left_knee",
    "right_knee",
    "left_ankle",
    "right_ankle",
)


class ContractValidationError(ValueError):
    """Base class for user-controlled contract failures."""


class FreezeSceneValidationError(ContractValidationError):
    """The scene JSON does not satisfy ``freeze_scene.v1``."""


class AssetPackValidationError(ContractValidationError):
    """The local asset pack is missing, incompatible, or escapes its root."""


@dataclass(frozen=True)
class ResolvedAssetPack:
    root: Path
    manifest_path: Path
    glb_path: Path
    manifest: dict[str, Any]


def _fail(path: str, message: str) -> NoReturn:
    raise FreezeSceneValidationError(f"{path}: {message}")


def _reject_constant(value: str) -> NoReturn:
    raise FreezeSceneValidationError(f"JSON contains non-finite number {value!r}")


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ContractValidationError(f"JSON contains duplicate key {key!r}")
        result[key] = value
    return result


def _load_json_bytes(raw: bytes, source: Path, error_type: type[ContractValidationError]) -> dict[str, Any]:
    try:
        text = raw.decode("utf-8")
        value = json.loads(text, parse_constant=_reject_constant, object_pairs_hook=_unique_object)
    except ContractValidationError as exc:
        raise error_type(f"{source}: {exc}") from exc
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise error_type(f"{source}: invalid UTF-8 JSON ({exc})") from exc
    if not isinstance(value, dict):
        raise error_type(f"{source}: root must be an object")
    return value


def _object(value: Any, path: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        _fail(path, "must be an object")
    return value


def _list(value: Any, path: str) -> list[Any]:
    if not isinstance(value, list):
        _fail(path, "must be an array")
    return value


def _fields(
    value: dict[str, Any],
    path: str,
    required: set[str],
    optional: set[str] | None = None,
) -> None:
    optional = optional or set()
    missing = sorted(required - value.keys())
    if missing:
        _fail(path, f"missing required field(s): {', '.join(missing)}")
    extra = sorted(value.keys() - required - optional)
    if extra:
        _fail(path, f"unknown field(s): {', '.join(extra)}")


def _string(value: Any, path: str, *, max_length: int = 160) -> str:
    if not isinstance(value, str) or not value.strip():
        _fail(path, "must be a non-empty string")
    if len(value) > max_length:
        _fail(path, f"must be at most {max_length} characters")
    if any(ord(char) < 32 for char in value):
        _fail(path, "must not contain control characters")
    return value


def _finite(value: Any, path: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        _fail(path, "must be a JSON number")
    number = float(value)
    if not math.isfinite(number):
        _fail(path, "must be finite")
    return number


def _bounded(value: Any, path: str, low: float, high: float) -> float:
    number = _finite(value, path)
    if number < low or number > high:
        _fail(path, f"must be within [{low}, {high}]")
    return number


def _integer(value: Any, path: str, *, low: int = 0) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        _fail(path, "must be an integer")
    if value < low:
        _fail(path, f"must be >= {low}")
    return value


def _boolean(value: Any, path: str) -> bool:
    if not isinstance(value, bool):
        _fail(path, "must be a boolean")
    return value


def _vector(
    value: Any,
    path: str,
    length: int,
    limits: tuple[tuple[float, float], ...] | None = None,
) -> tuple[float, ...]:
    items = _list(value, path)
    if len(items) != length:
        _fail(path, f"must contain exactly {length} numbers")
    result = tuple(_finite(item, f"{path}[{index}]") for index, item in enumerate(items))
    if limits:
        for index, (number, (low, high)) in enumerate(zip(result, limits)):
            if number < low or number > high:
                _fail(f"{path}[{index}]", f"must be within [{low}, {high}]")
    return result


def _validate_pose17(value: Any, path: str, illustrative_parts: set[str]) -> None:
    pose = _object(value, path)
    _fields(pose, path, {"kpts", "confidences", "source"})
    source = _string(pose["source"], f"{path}.source", max_length=32)
    if source not in POSE_SOURCES:
        _fail(f"{path}.source", f"unsupported source {source!r}")

    points = _list(pose["kpts"], f"{path}.kpts")
    confidences = _list(pose["confidences"], f"{path}.confidences")
    if len(points) != len(POSE_PARTS) or len(confidences) != len(POSE_PARTS):
        _fail(path, f"kpts and confidences must each contain {len(POSE_PARTS)} entries")
    for index, (part, point, confidence) in enumerate(zip(POSE_PARTS, points, confidences)):
        point_path = f"{path}.kpts[{index}]"
        confidence_path = f"{path}.confidences[{index}]"
        if point is None:
            if part not in illustrative_parts:
                _fail(point_path, f"unknown {part} must be listed in illustrative_parts")
            if confidence not in (None, 0, 0.0):
                _fail(confidence_path, "must be null or zero when the keypoint is unknown")
            continue
        _vector(point, point_path, 2, ((0.0, 100_000.0), (0.0, 100_000.0)))
        _bounded(confidence, confidence_path, 0.0, 1.0)


def _validate_animation(value: Any, path: str) -> None:
    animation = _object(value, path)
    _fields(animation, path, {"event", "clip", "phase_at_t0"})
    _string(animation["event"], f"{path}.event", max_length=80)
    _string(animation["clip"], f"{path}.clip", max_length=120)
    _bounded(animation["phase_at_t0"], f"{path}.phase_at_t0", 0.0, 1.0)


def _validate_player(value: Any, index: int) -> dict[str, Any]:
    path = f"players[{index}]"
    player = _object(value, path)
    _fields(
        player,
        path,
        {"track_id", "identity", "team", "court_xy", "yaw_deg", "pose17", "drive_mode", "illustrative_parts"},
        {"animation"},
    )
    _integer(player["track_id"], f"{path}.track_id")
    if player["identity"] is not None:
        _string(player["identity"], f"{path}.identity", max_length=120)
    team = _string(player["team"], f"{path}.team", max_length=8)
    if team not in SUPPORTED_TEAMS:
        _fail(f"{path}.team", f"must be one of {sorted(SUPPORTED_TEAMS)}")
    _vector(
        player["court_xy"],
        f"{path}.court_xy",
        2,
        ((0.0, COURT_WIDTH_M), (0.0, COURT_LENGTH_M)),
    )
    _bounded(player["yaw_deg"], f"{path}.yaw_deg", -180.0, 180.0)

    parts = _list(player["illustrative_parts"], f"{path}.illustrative_parts")
    if any(not isinstance(part, str) for part in parts):
        _fail(f"{path}.illustrative_parts", "entries must be strings")
    if len(parts) != len(set(parts)):
        _fail(f"{path}.illustrative_parts", "entries must be unique")
    unknown_parts = sorted(set(parts) - set(POSE_PARTS))
    if unknown_parts:
        _fail(f"{path}.illustrative_parts", f"unknown pose part(s): {', '.join(unknown_parts)}")

    drive_mode = _string(player["drive_mode"], f"{path}.drive_mode", max_length=32)
    if drive_mode not in DRIVE_MODES:
        _fail(f"{path}.drive_mode", f"must be one of {sorted(DRIVE_MODES)}")
    _validate_pose17(player["pose17"], f"{path}.pose17", set(parts))
    if drive_mode == "animation_clip":
        if "animation" not in player:
            _fail(path, "animation is required for animation_clip drive mode")
        _validate_animation(player["animation"], f"{path}.animation")
    elif "animation" in player:
        _validate_animation(player["animation"], f"{path}.animation")
    return player


def _validate_ball(value: Any, total_sec: float) -> None:
    path = "ball"
    ball = _object(value, path)
    _fields(ball, path, {"xyz", "trajectory", "frozen"})
    _vector(
        ball["xyz"],
        f"{path}.xyz",
        3,
        ((0.0, COURT_WIDTH_M), (0.0, COURT_LENGTH_M), (0.0, 30.0)),
    )
    _boolean(ball["frozen"], f"{path}.frozen")
    trajectory = _list(ball["trajectory"], f"{path}.trajectory")
    if len(trajectory) < 3:
        _fail(f"{path}.trajectory", "must contain at least three samples")
    previous_t: float | None = None
    for index, sample in enumerate(trajectory):
        t, x, y, z = _vector(
            sample,
            f"{path}.trajectory[{index}]",
            4,
            ((0.0, total_sec), (0.0, COURT_WIDTH_M), (0.0, COURT_LENGTH_M), (0.0, 30.0)),
        )
        if previous_t is not None and t <= previous_t:
            _fail(f"{path}.trajectory[{index}][0]", "sample times must be strictly increasing")
        previous_t = t


def _validate_evidence(value: Any) -> list[dict[str, Any]]:
    layers = _list(value, "evidence_layers")
    if not layers:
        _fail("evidence_layers", "must contain at least one evidence layer")
    result: list[dict[str, Any]] = []
    previous_layer = 0
    refs: set[str] = set()
    for index, item in enumerate(layers):
        path = f"evidence_layers[{index}]"
        layer = _object(item, path)
        _fields(layer, path, {"layer", "kind", "evidence_ref", "discourse"}, {"illustrative_parts"})
        layer_number = _integer(layer["layer"], f"{path}.layer", low=1)
        if layer_number <= previous_layer:
            _fail(f"{path}.layer", "layers must be strictly increasing in display order")
        previous_layer = layer_number
        kind = _string(layer["kind"], f"{path}.kind", max_length=64)
        if kind not in EVIDENCE_KINDS:
            _fail(f"{path}.kind", f"must be one of {sorted(EVIDENCE_KINDS)}")
        evidence_ref = _string(layer["evidence_ref"], f"{path}.evidence_ref", max_length=160)
        if evidence_ref in refs:
            _fail(f"{path}.evidence_ref", "must be unique")
        refs.add(evidence_ref)
        discourse = _string(layer["discourse"], f"{path}.discourse", max_length=1)
        if discourse not in DISCOURSE_TYPES:
            _fail(f"{path}.discourse", f"must be one of {sorted(DISCOURSE_TYPES)}")
        if "illustrative_parts" in layer:
            parts = _list(layer["illustrative_parts"], f"{path}.illustrative_parts")
            if not parts or any(not isinstance(part, str) or not part.strip() for part in parts):
                _fail(f"{path}.illustrative_parts", "must contain non-empty strings")
            if len(parts) != len(set(parts)):
                _fail(f"{path}.illustrative_parts", "entries must be unique")
        result.append(layer)
    return result


def _validate_camera(value: Any) -> float:
    path = "camera"
    camera = _object(value, path)
    _fields(camera, path, {"keyframes", "easing", "total_sec"})
    total_sec = _bounded(camera["total_sec"], f"{path}.total_sec", 1.0 / 30.0, 120.0)
    frame_count = total_sec * RENDER_FPS
    if not math.isclose(frame_count, round(frame_count), abs_tol=1e-8):
        _fail(f"{path}.total_sec", f"must equal an integer number of frames at {RENDER_FPS} fps")
    easing = _string(camera["easing"], f"{path}.easing", max_length=32)
    if easing not in {"ease_in_out", "linear"}:
        _fail(f"{path}.easing", "must be ease_in_out or linear")
    keyframes = _list(camera["keyframes"], f"{path}.keyframes")
    if len(keyframes) < 2:
        _fail(f"{path}.keyframes", "must contain at least two keyframes")
    previous_t: float | None = None
    for index, item in enumerate(keyframes):
        key_path = f"{path}.keyframes[{index}]"
        keyframe = _object(item, key_path)
        _fields(keyframe, key_path, {"t", "pos", "look_at", "fov"})
        t = _bounded(keyframe["t"], f"{key_path}.t", 0.0, total_sec)
        if previous_t is not None and t <= previous_t:
            _fail(f"{key_path}.t", "camera keyframe times must be strictly increasing")
        previous_t = t
        pos = _vector(
            keyframe["pos"],
            f"{key_path}.pos",
            3,
            ((-100.0, 100.0), (-100.0, 100.0), (0.05, 100.0)),
        )
        look_at = _vector(
            keyframe["look_at"],
            f"{key_path}.look_at",
            3,
            ((-100.0, 100.0), (-100.0, 100.0), (-10.0, 100.0)),
        )
        if math.dist(pos, look_at) < 0.01:
            _fail(key_path, "pos and look_at must differ")
        _bounded(keyframe["fov"], f"{key_path}.fov", 10.0, 120.0)
    if not math.isclose(float(keyframes[0]["t"]), 0.0, abs_tol=1e-9):
        _fail(f"{path}.keyframes[0].t", "must start at 0")
    if not math.isclose(float(keyframes[-1]["t"]), total_sec, abs_tol=1e-9):
        _fail(f"{path}.keyframes[-1].t", "must equal camera.total_sec")
    return total_sec


def _validate_withdrawal(value: Any, layers: list[dict[str, Any]]) -> None:
    path = "withdrawal_demo"
    withdrawal = _object(value, path)
    _fields(withdrawal, path, {"enabled", "remove_evidence", "expect_vanish_layer"})
    enabled = _boolean(withdrawal["enabled"], f"{path}.enabled")
    evidence_ref = _string(withdrawal["remove_evidence"], f"{path}.remove_evidence", max_length=160)
    expected_layer = _integer(withdrawal["expect_vanish_layer"], f"{path}.expect_vanish_layer", low=1)
    if enabled:
        matches = [layer for layer in layers if layer["evidence_ref"] == evidence_ref]
        if len(matches) != 1:
            _fail(f"{path}.remove_evidence", "must identify exactly one evidence layer")
        if matches[0]["layer"] != expected_layer:
            _fail(f"{path}.expect_vanish_layer", "does not match remove_evidence")


def validate_scene(scene: Any) -> dict[str, Any]:
    root = _object(scene, "$")
    _fields(
        root,
        "$",
        {"schema_version", "run_id", "episode", "t0", "players", "ball", "evidence_layers", "camera"},
        {"withdrawal_demo"},
    )
    if root["schema_version"] != SCHEMA_VERSION:
        _fail("schema_version", f"must equal {SCHEMA_VERSION!r}")
    _string(root["run_id"], "run_id", max_length=120)
    _string(root["episode"], "episode", max_length=120)
    _bounded(root["t0"], "t0", 0.0, 1_000_000.0)

    players = _list(root["players"], "players")
    if len(players) != 10:
        _fail("players", "must contain exactly ten on-court players")
    validated_players = [_validate_player(player, index) for index, player in enumerate(players)]
    track_ids = [player["track_id"] for player in validated_players]
    if len(track_ids) != len(set(track_ids)):
        _fail("players", "track_id values must be unique")
    team_counts = {team: sum(player["team"] == team for player in validated_players) for team in SUPPORTED_TEAMS}
    if any(count != 5 for count in team_counts.values()):
        _fail("players", "must contain five HOU and five DAL players")

    total_sec = _validate_camera(root["camera"])
    _validate_ball(root["ball"], total_sec)
    layers = _validate_evidence(root["evidence_layers"])
    if "withdrawal_demo" in root:
        _validate_withdrawal(root["withdrawal_demo"], layers)
    return root


def load_scene(path: Path | str) -> dict[str, Any]:
    source = Path(path)
    try:
        raw = source.read_bytes()
    except OSError as exc:
        raise FreezeSceneValidationError(f"{source}: cannot read scene ({exc})") from exc
    scene = _load_json_bytes(raw, source, FreezeSceneValidationError)
    return validate_scene(scene)


def _relative_asset_ref(value: Any, path: str) -> Path:
    reference = _string(value, path, max_length=240)
    posix = PurePosixPath(reference)
    windows = PureWindowsPath(reference)
    if posix.is_absolute() or windows.is_absolute() or windows.drive:
        raise AssetPackValidationError(f"{path}: asset file must be relative to --assets")
    if ".." in posix.parts or ".." in windows.parts:
        raise AssetPackValidationError(f"{path}: parent traversal is not allowed")
    return Path(reference)


def _is_relative_to(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def _glb_image_uris(path: Path) -> list[str]:
    raw = path.read_bytes()
    if len(raw) < 20:
        raise AssetPackValidationError(f"{path}: GLB is too short")
    json_length, json_type = struct.unpack_from("<II", raw, 12)
    if json_type != 0x4E4F534A or 20 + json_length > len(raw):
        raise AssetPackValidationError(f"{path}: GLB has no valid JSON chunk")
    try:
        document = json.loads(raw[20 : 20 + json_length].decode("utf-8").rstrip(" \t\r\n\x00"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise AssetPackValidationError(f"{path}: invalid GLB JSON chunk ({exc})") from exc
    return [image["uri"] for image in document.get("images", []) if isinstance(image, dict) and "uri" in image]


def resolve_asset_pack(assets_dir: Path | str) -> ResolvedAssetPack:
    try:
        root = Path(assets_dir).resolve(strict=True)
    except OSError as exc:
        raise AssetPackValidationError(f"{assets_dir}: asset directory does not exist ({exc})") from exc
    if not root.is_dir():
        raise AssetPackValidationError(f"{root}: --assets must name a directory")
    manifest_path = root / "asset_manifest.json"
    try:
        raw = manifest_path.read_bytes()
    except OSError as exc:
        raise AssetPackValidationError(f"{manifest_path}: cannot read asset manifest ({exc})") from exc
    manifest = _load_json_bytes(raw, manifest_path, AssetPackValidationError)

    if manifest.get("manifest_version") != "asset_manifest.v1":
        raise AssetPackValidationError(f"{manifest_path}: unsupported manifest_version")
    if manifest.get("skeleton_schema") != "nba_humanoid_v1":
        raise AssetPackValidationError(f"{manifest_path}: skeleton_schema must be nba_humanoid_v1")
    coordinate = manifest.get("coordinate_frame")
    if not isinstance(coordinate, dict):
        raise AssetPackValidationError(f"{manifest_path}: coordinate_frame must be an object")
    if coordinate.get("units") != "m" or coordinate.get("up_axis") != "Y":
        raise AssetPackValidationError(f"{manifest_path}: proxy assets must use metre units and Y-up")
    files = manifest.get("files")
    if not isinstance(files, dict) or "glb" not in files:
        raise AssetPackValidationError(f"{manifest_path}: files.glb is required")
    relative_glb = _relative_asset_ref(files["glb"], "asset_manifest.files.glb")
    try:
        glb_path = (root / relative_glb).resolve(strict=True)
    except OSError as exc:
        raise AssetPackValidationError(f"{root / relative_glb}: GLB does not exist ({exc})") from exc
    if not _is_relative_to(glb_path, root):
        raise AssetPackValidationError("asset_manifest.files.glb resolves outside --assets")
    if not glb_path.is_file() or glb_path.suffix.lower() != ".glb":
        raise AssetPackValidationError(f"{glb_path}: asset must be a .glb file")

    try:
        from validate_asset_pack import validate_glb

        glb_info = validate_glb(glb_path)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        raise AssetPackValidationError(str(exc)) from exc
    if glb_info["external_uris"]:
        raise AssetPackValidationError(f"{glb_path}: GLB must not contain external URIs")
    image_uris = _glb_image_uris(glb_path)
    if image_uris:
        raise AssetPackValidationError(f"{glb_path}: GLB images must use internal bufferView data, not uri")
    return ResolvedAssetPack(root=root, manifest_path=manifest_path, glb_path=glb_path, manifest=manifest)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Validate a freeze_scene.v1 JSON document")
    parser.add_argument("scene", type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        scene = load_scene(args.scene)
    except FreezeSceneValidationError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 3
    print(
        "OK: "
        f"{args.scene} (players={len(scene['players'])}, "
        f"evidence_layers={len(scene['evidence_layers'])}, "
        f"duration_sec={scene['camera']['total_sec']})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
