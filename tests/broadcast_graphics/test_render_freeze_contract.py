from __future__ import annotations

import copy
import importlib
import json
import struct
import subprocess
import sys
from pathlib import Path

import pytest


REPO_ROOT = Path(__file__).resolve().parents[2]
PIPELINE_DIR = REPO_ROOT / "tools" / "blender_pipeline"
FIXTURE = REPO_ROOT / "tests" / "fixtures" / "freeze_scene_smoke.json"
if str(PIPELINE_DIR) not in sys.path:
    sys.path.insert(0, str(PIPELINE_DIR))

from validate_freeze_scene import (  # noqa: E402
    AssetPackValidationError,
    FreezeSceneValidationError,
    load_scene,
    resolve_asset_pack,
    validate_scene,
)


def test_smoke_fixture_satisfies_v1_contract() -> None:
    scene = load_scene(FIXTURE)

    assert scene["schema_version"] == "freeze_scene.v1"
    assert len(scene["players"]) == 10
    assert {player["drive_mode"] for player in scene["players"]} == {
        "animation_clip",
        "retarget_per_frame",
    }
    assert [layer["discourse"] for layer in scene["evidence_layers"]] == ["D", "S"]
    assert len(scene["camera"]["keyframes"]) == 3
    assert scene["camera"]["total_sec"] == 7.5


def test_validator_rejects_wrong_schema_and_non_finite_values(tmp_path: Path) -> None:
    scene = json.loads(FIXTURE.read_text(encoding="utf-8"))
    wrong_schema = copy.deepcopy(scene)
    wrong_schema["schema_version"] = "freeze_scene.v2"
    with pytest.raises(FreezeSceneValidationError, match="freeze_scene.v1"):
        validate_scene(wrong_schema)

    nan_scene = tmp_path / "nan.json"
    nan_scene.write_text('{"schema_version": NaN}', encoding="utf-8")
    with pytest.raises(FreezeSceneValidationError, match="non-finite"):
        load_scene(nan_scene)


def test_validator_rejects_out_of_court_coordinates() -> None:
    scene = json.loads(FIXTURE.read_text(encoding="utf-8"))
    scene["players"][0]["court_xy"] = [15.2401, 10.0]

    with pytest.raises(FreezeSceneValidationError, match=r"players\[0\]\.court_xy\[0\]"):
        validate_scene(scene)


def test_validator_rejects_missing_evidence_and_invalid_discourse() -> None:
    scene = json.loads(FIXTURE.read_text(encoding="utf-8"))
    scene["evidence_layers"] = []
    with pytest.raises(FreezeSceneValidationError, match="at least one evidence"):
        validate_scene(scene)

    scene = json.loads(FIXTURE.read_text(encoding="utf-8"))
    scene["evidence_layers"][0]["discourse"] = "P"
    with pytest.raises(FreezeSceneValidationError, match="must be one of"):
        validate_scene(scene)


def test_validator_rejects_unknown_joint_without_illustrative_marker() -> None:
    scene = json.loads(FIXTURE.read_text(encoding="utf-8"))
    scene["players"][1]["pose17"]["kpts"][13] = None
    scene["players"][1]["pose17"]["confidences"][13] = None

    with pytest.raises(FreezeSceneValidationError, match="left_knee must be listed"):
        validate_scene(scene)


def test_validator_rejects_withdrawal_reference_mismatch() -> None:
    scene = json.loads(FIXTURE.read_text(encoding="utf-8"))
    scene["withdrawal_demo"]["remove_evidence"] = "scenario:missing"

    with pytest.raises(FreezeSceneValidationError, match="exactly one evidence"):
        validate_scene(scene)


def test_validator_rejects_duration_that_is_not_a_whole_frame() -> None:
    scene = json.loads(FIXTURE.read_text(encoding="utf-8"))
    scene["camera"]["total_sec"] = 7.51

    with pytest.raises(FreezeSceneValidationError, match="integer number of frames"):
        validate_scene(scene)


def test_asset_manifest_cannot_escape_assets_directory(tmp_path: Path) -> None:
    assets = tmp_path / "assets"
    assets.mkdir()
    manifest = {
        "manifest_version": "asset_manifest.v1",
        "coordinate_frame": {"name": "court_m", "units": "m", "up_axis": "Y"},
        "skeleton_schema": "nba_humanoid_v1",
        "files": {"glb": "../outside.glb"},
    }
    (assets / "asset_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    with pytest.raises(AssetPackValidationError, match="traversal"):
        resolve_asset_pack(assets)


def test_asset_pack_rejects_image_uri_inside_glb(tmp_path: Path) -> None:
    assets = tmp_path / "assets"
    assets.mkdir()
    document = {
        "asset": {"version": "2.0"},
        "images": [{"uri": "external-texture.png"}],
    }
    json_chunk = json.dumps(document, separators=(",", ":")).encode("utf-8")
    json_chunk += b" " * (-len(json_chunk) % 4)
    total_length = 12 + 8 + len(json_chunk)
    glb = b"glTF" + struct.pack("<II", 2, total_length)
    glb += struct.pack("<II", len(json_chunk), 0x4E4F534A) + json_chunk
    (assets / "proxy.glb").write_bytes(glb)
    manifest = {
        "manifest_version": "asset_manifest.v1",
        "coordinate_frame": {"name": "court_m", "units": "m", "up_axis": "Y"},
        "skeleton_schema": "nba_humanoid_v1",
        "files": {"glb": "proxy.glb"},
    }
    (assets / "asset_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    with pytest.raises(AssetPackValidationError, match="images.*bufferView"):
        resolve_asset_pack(assets)


def test_renderer_import_and_labels_do_not_require_bpy() -> None:
    bpy_was_loaded = "bpy" in sys.modules
    renderer = importlib.import_module("render_freeze")

    if not bpy_was_loaded:
        assert "bpy" not in sys.modules
    layer = load_scene(FIXTURE)["evidence_layers"][0]
    label = renderer.evidence_label(layer)
    assert "[D:DERIVED]" in label
    assert layer["evidence_ref"] in label
    assert "ILLUSTRATIVE GEOMETRY / \u793a\u610f" in label
    assert renderer.court_xy_to_world((7.62, 14.3256)) == pytest.approx((7.62, 14.3256, 0.0))


def test_ball_trajectory_uses_time_parameterized_quadratic_interpolation() -> None:
    renderer = importlib.import_module("render_freeze")
    trajectory = [
        [0.0, 0.0, 1.0, 2.0],
        [1.0, 1.0, 6.0, 5.0],
        [2.0, 4.0, 15.0, 6.0],
    ]

    assert renderer.sample_ball_trajectory(trajectory, 0.0) == pytest.approx((0.0, 1.0, 2.0))
    assert renderer.sample_ball_trajectory(trajectory, 0.5) == pytest.approx((0.25, 3.0, 3.75))
    assert renderer.sample_ball_trajectory(trajectory, 1.5) == pytest.approx((2.25, 10.0, 5.75))
    assert renderer.sample_ball_trajectory(trajectory, 2.0) == pytest.approx((4.0, 15.0, 6.0))


def test_ball_trajectory_clamps_outside_endpoint_times() -> None:
    renderer = importlib.import_module("render_freeze")
    trajectory = [
        [0.0, 0.0, 1.0, 2.0],
        [1.0, 1.0, 6.0, 5.0],
        [2.0, 4.0, 15.0, 6.0],
    ]

    assert renderer.sample_ball_trajectory(trajectory, -1.0) == pytest.approx((0.0, 1.0, 2.0))
    assert renderer.sample_ball_trajectory(trajectory, 3.0) == pytest.approx((4.0, 15.0, 6.0))


def test_renderer_cli_missing_arguments_exits_two() -> None:
    result = subprocess.run(
        [sys.executable, str(PIPELINE_DIR / "render_freeze.py")],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 2
    assert "--scene" in result.stderr
    assert "--assets" in result.stderr


def test_renderer_cli_schema_failure_exits_three_before_loading_blender(tmp_path: Path) -> None:
    scene = json.loads(FIXTURE.read_text(encoding="utf-8"))
    scene["schema_version"] = "wrong"
    scene_path = tmp_path / "wrong.json"
    scene_path.write_text(json.dumps(scene), encoding="utf-8")
    result = subprocess.run(
        [
            sys.executable,
            str(PIPELINE_DIR / "render_freeze.py"),
            "--scene",
            str(scene_path),
            "--out",
            str(tmp_path / "out"),
            "--assets",
            str(tmp_path),
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 3
    assert "CONTRACT ERROR" in result.stderr
    assert "freeze_scene.v1" in result.stderr


def test_validator_cli_reports_ok() -> None:
    result = subprocess.run(
        [sys.executable, str(PIPELINE_DIR / "validate_freeze_scene.py"), str(FIXTURE)],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0
    assert result.stdout.startswith("OK:")
