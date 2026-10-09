import json
import hashlib
import subprocess
import time
from pathlib import Path

import cv2
import numpy as np
import pytest

from tools.broadcast_graphics.ledger import validate_render_ledger
from tools.broadcast_graphics.contracts import graphics_spec_sha256
from tools.broadcast_graphics.render_worker import RenderWorker
from tools.broadcast_graphics.video_export import probe_frame_pts


ROOT = Path(__file__).resolve().parents[2]


def test_reviewed_frame435_artifact_has_real_occlusion_and_valid_ledger() -> None:
    artifact = ROOT / "artifacts/broadcast_graphics_engine_20261009"
    inputs = ROOT / "artifacts/broadcast_graphics_inputs_20261009"
    if not (artifact / "source14p5_after_compiled_masked.png").is_file():
        pytest.skip("local reviewed GOLD display artifacts are unavailable")
    before = cv2.imread(str(artifact / "source14p5_before.png"), cv2.IMREAD_COLOR)
    after = cv2.imread(str(artifact / "source14p5_after_compiled_masked.png"), cv2.IMREAD_COLOR)
    alpha = cv2.imread(str(inputs / "manual_corrected/masks/frame000435_track_21.png"), cv2.IMREAD_GRAYSCALE)
    spec = json.loads((artifact / "source14p5_graphics_spec_stage3.json").read_text(encoding="utf-8"))
    ledger = json.loads((artifact / "source14p5_render_ledger.json").read_text(encoding="utf-8"))
    assert before.shape == after.shape == (1440, 2560, 3)
    assert np.mean(np.abs(after.astype(np.int16) - before.astype(np.int16))) > 0.1
    interior = alpha == 255
    assert interior.any()
    assert np.array_equal(after[interior], before[interior])
    assert ledger["occlusion"]["combined_coverage_ratio"] > 0.03
    assert ledger["status"] == "READY"
    validate_render_ledger(ledger, spec)


def _caption_spec(source_sha: str, mode: str, onset: float) -> dict:
    ref = {"run_id": "synthetic-export", "revision": "r1", "seg_id": "s", "source_frame_index": 6,
           "source_pts_seconds": 0.5, "builder_version": "synthetic-fixture"}
    spec = {
        "schema_version": "nba_graphics_spec/v2", "run_id": ref["run_id"], "revision": "r1", "state_ref": ref,
        "source_ref": {"media_id": "synthetic-fixture", "source_sha256": source_sha, "seg_id": "s", "source_frame_index": 6, "source_pts_seconds": 0.5},
        "timeline": {"occurrence_id": f"fixture-{mode}", "presentation_mode": mode, "presentation_pts_seconds": onset,
                     "source_pts_seconds": 0.5, "source_pts_range": [0.5, 0.5], "reveal_stage": 3},
        "camera": {"schema_version": "camera_mapping/v1", "run_id": ref["run_id"], "revision": "r1", "state_ref": ref,
                   "status": "invalid", "cut_id": None, "source_frame_index": 6, "source_pts_seconds": 0.5,
                   "frame": {"width_px": 160, "height_px": 96}, "valid_from_source_pts_seconds": 0.5,
                   "valid_until_source_pts_seconds": 0.5, "source_unit": "court_ft", "target_unit": "image_px",
                   "provenance_mode": "synthetic_fixture", "temporal_mode": "exact_frame", "content_sha256": "2" * 64},
        "frame": {"width_px": 160, "height_px": 96, "source_frame_index": 6, "source_pts_seconds": 0.5},
        "layers": [{"layer_id": "caption", "kind": "caption", "semantic_type": "caption", "claim_id": "fixture-caption",
                    "coordinate_space": "image_px", "unit": "px", "resolved_geometry": {"safe_zone": "top_center", "text": "测试", "text_source": "claim.allowed_phrases"},
                    "style": {"preset": "clean_broadcast_v2", "role": "observed"},
                    "lifecycle": {"active": True, "withdrawal_reason": None, "source_pts_range": [0.5, 0.5]},
                    "evidence_refs": [{"ref_id": "synthetic", "source_kind": "test_fixture"}]}],
        "skipped": [], "bindings": {"identity": {"status": "NOT_AVAILABLE", "content_sha256": None}, "mask_refs": []},
        "render_config": {"style_preset": "clean_broadcast_v2"}, "publication_status": "LOCAL_VALIDATION",
        "hashes": {"visual_spec_sha256": "3" * 64, "claim_graph_sha256": "4" * 64, "frame_state_sha256": "5" * 64, "camera_mapping_sha256": "2" * 64},
    }
    spec["hashes"]["graphics_spec_sha256"] = graphics_spec_sha256(spec)
    return spec


def _wait(worker: RenderWorker, job: dict) -> dict:
    accepted = worker.submit(job)
    deadline = time.monotonic() + 40
    while time.monotonic() < deadline:
        report = worker.get_report(accepted["job_id"])
        if report["status"] in {"COMPLETED", "FAILED"}:
            return report
        time.sleep(0.03)
    pytest.fail("bounded native async export did not finish")


def test_async_export_decodes_real_video_and_checks_freeze_resume_audio(tmp_path: Path) -> None:
    source = tmp_path / "source.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=160x96:rate=12:duration=2",
                    "-f", "lavfi", "-i", "aevalsrc=0.25*sin(2*PI*(220*t+180*t*t)):s=48000:d=2",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-t", "2", str(source)],
                   check=True, capture_output=True, timeout=20)
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    freeze, resume = _caption_spec(digest, "freeze", 0.5), _caption_spec(digest, "resume", 1.0)
    freeze_path, resume_path = tmp_path / "freeze.json", tmp_path / "resume.json"
    freeze_path.write_text(json.dumps(freeze), encoding="utf-8")
    resume_path.write_text(json.dumps(resume), encoding="utf-8")
    job = {"kind": "clip", "source_media_path": str(source), "output_path": str(tmp_path / "export.mp4"), "output_fps": "12/1",
           "operations": [{"mode": "play", "source_start_seconds": 0, "duration_seconds": 0.5},
                          {"mode": "freeze", "source_start_seconds": 0.5, "duration_seconds": 0.5},
                          {"mode": "resume", "source_start_seconds": 0.5, "duration_seconds": 1}],
           "spec_schedule": [{"presentation_range_seconds": [0.5, 1], "source_frame_index": 6, "graphics_spec_path": str(freeze_path)},
                             {"presentation_range_seconds": [1, 1 + 1 / 12], "source_frame_index": 6, "graphics_spec_path": str(resume_path)}]}
    worker = RenderWorker(max_workers=1, report_root=tmp_path / "jobs")
    report = _wait(worker, job)
    assert report["status"] == "COMPLETED", report.get("error")
    result = report["result"]
    assert result["frame_count"] == 24 and result["rendered_frame_count"] == 7
    assert result["video_qa"]["status"] == result["audio_qa"]["status"] == "PASS"
    freeze_audio = result["audio_qa"]["segments"][1]
    assert freeze_audio["actual_peak"] <= 0.001 and freeze_audio["sample_count"] > 1000
    assert result["audio_qa"]["segments"][2]["normalized_correlation"] >= 0.9
    rows = [json.loads(line) for line in Path(result["ledger_path"]).read_text(encoding="utf-8").splitlines()]
    assert {row["time_map"]["source_frame_index"] for row in rows[6:12]} == {6}
    assert rows[12]["time_map"]["source_frame_index"] == 6
    assert rows[11]["time_map"]["effect_pts_seconds"] > rows[6]["time_map"]["effect_pts_seconds"]
    for row in rows[6:12]:
        validate_render_ledger(row["render"], freeze)
    assert len(probe_frame_pts(result["output"]["path"])) == 24
    capture = cv2.VideoCapture(result["output"]["path"])
    decoded = []
    while True:
        ok, frame = capture.read()
        if not ok:
            break
        decoded.append(frame)
    capture.release()
    assert len(decoded) == 24 and all(frame.shape == (96, 160, 3) for frame in decoded)
    assert np.mean(np.abs(decoded[6].astype(np.int16) - decoded[11].astype(np.int16))) < 1.0

    # A trusted spec from a different source frame must fail before encoding.
    wrong = dict(job)
    wrong["output_path"] = str(tmp_path / "wrong-source.mp4")
    wrong["spec_schedule"] = [{"presentation_range_seconds": [1.2, 1.3], "graphics_spec_path": str(resume_path)}]
    failed = _wait(worker, wrong)
    assert failed["status"] == "FAILED"
    assert "TimeMap selection" in failed["error"]["message"]
    assert not Path(wrong["output_path"]).is_file()


def test_worker_rejects_changed_immutable_input_before_execution(tmp_path: Path) -> None:
    source = tmp_path / "changed.bin"
    source.write_bytes(b"changed input")
    worker = RenderWorker(max_workers=1, report_root=tmp_path / "jobs")
    report = _wait(worker, {"kind": "probe", "source_media_path": str(source),
                            "input_artifacts": [{"path": str(source), "bytes": source.stat().st_size, "sha256": "0" * 64}]})
    assert report["status"] == "FAILED"
    assert "changed before execution" in report["error"]["message"]


def test_real_gold_clip_retains_exact_frame_mapping_and_ground_withdrawal() -> None:
    root = ROOT / "artifacts/broadcast_graphics_engine_20261009"
    path = root / "gold_native_dense_cli_report.json"
    if not path.is_file():
        pytest.skip("local 13.7-second GOLD export is unavailable")
    report = json.loads(path.read_text(encoding="utf-8-sig"))
    assert report["status"] == "COMPLETED", report.get("error")
    result = report["result"]
    assert result["frame_count"] == 411 and result["video_qa"]["decoded_frame_count"] == 411
    assert result["audio_qa"]["status"] == "PASS"
    rows = [json.loads(line) for line in Path(result["ledger_path"]).read_text(encoding="utf-8").splitlines()]
    freeze = [row for row in rows if 6.5 <= row["time_map"]["presentation_pts_seconds"] < 10.5]
    assert len(freeze) == 120 and {row["time_map"]["source_frame_index"] for row in freeze} == {435}
    assert {row["time_map"]["source_pts_seconds"] for row in freeze} == {14.5}
    airborne = [row for row in rows if 11.0 <= row["time_map"]["presentation_pts_seconds"] < 12.0]
    assert len(airborne) == 30 and {row["time_map"]["source_frame_index"] for row in airborne} == {450}
    assert all(all(layer["kind"] not in {"halo", "spotlight", "connector", "zone_stripes", "trail"}
                   for layer in row["render"]["rendered_layers"]) for row in airborne)
    moving = rows[315:330]
    assert [row["time_map"]["source_frame_index"] for row in moving] == list(range(435, 450))
    assert all(any(layer["kind"] == "follow_label" for layer in row["render"]["rendered_layers"]) for row in moving)
    assert all(all(layer["kind"] not in {"halo", "spotlight", "connector", "zone_stripes", "trail"}
                   for layer in row["render"]["rendered_layers"]) for row in moving)
    assert len(probe_frame_pts(result["output"]["path"])) == 411

