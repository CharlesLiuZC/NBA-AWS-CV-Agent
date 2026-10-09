import json
import hashlib
import subprocess
from pathlib import Path

import cv2
import numpy as np

from tools.broadcast_graphics.native_backend import NativeBackend
from tools.broadcast_graphics.graphics_compiler import compile_graphics_spec
from tools.broadcast_graphics.prepare_golden_inputs import _extract_frame
from world_model.pipeline_entry import build_worldstate


def test_compiler_backed_synthetic_clip_is_bit_deterministic(tmp_path: Path) -> None:
    source = tmp_path / "synthetic.mp4"
    subprocess.run([
        "ffmpeg", "-v", "error", "-f", "lavfi", "-i",
        "testsrc2=size=200x120:rate=30:duration=2", "-c:v", "libx264",
        "-pix_fmt", "yuv420p", str(source),
    ], check=True, capture_output=True, timeout=20)
    tracks, events, state_path = (tmp_path / name for name in ("tracks.jsonl", "events.json", "state.jsonl"))
    tracks.write_text(json.dumps({"t": 1.5, "seg_id": 1, "frame": 45, "players": []}) + "\n", encoding="utf-8")
    events.write_text('{"events": []}', encoding="utf-8")
    build_worldstate(tracks, events, None, state_path, schema="v2", run_id="synthetic-determinism")
    state = json.loads(state_path.read_text(encoding="utf-8"))
    before = state_path.read_bytes()
    ref = {**state["state_ref"], "seg_id": "1", "revision": "r1", "source_pts_seconds": 1.5}
    source_ref = {
        "run_id": ref["run_id"], "revision": "r1", "seg_id": "1",
        "media_id": "synthetic", "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "source_frame_index": 45, "source_pts_seconds": 1.5,
        "frame": {"width_px": 200, "height_px": 120}, "publication_status": "LOCAL_VALIDATION",
    }
    camera = {
        "schema_version": "camera_mapping/v1", "run_id": ref["run_id"], "revision": "r1",
        "state_ref": ref, "status": "invalid", "cut_id": ref.get("cut_id"),
        "source_frame_index": 45, "source_pts_seconds": 1.5, "frame": source_ref["frame"],
        "valid_from_source_pts_seconds": 1.5, "valid_until_source_pts_seconds": 1.5,
        "source_unit": "court_ft", "target_unit": "image_px",
        "provenance_mode": "synthetic_fixture", "temporal_mode": "exact_frame",
    }
    graph = {"schema": "claim_graph/v1", "state": "PASS", "run_id": ref["run_id"], "revision": "r1", "claims": [{
        "claim_id": "caption", "kind": "observed", "as_of": ref,
        "evidence_refs": [{"type": "worldstate", "sha256": hashlib.sha256(before).hexdigest()}],
        "dependency_claim_ids": [], "status": "active", "display_policy": "show",
        "allowed_phrases": ["Synthetic fixture"], "forbidden_phrases": [],
    }]}
    visual = {"schema": "visual_spec/v1", "run_id": ref["run_id"], "revision": "r1",
        "layers": [{"type": "caption", "layer_id": "caption", "claim_id": "caption", "text": "Synthetic fixture"}],
        "timeline": {"occurrence_id": "synthetic-freeze", "presentation_mode": "freeze", "presentation_pts_seconds": 0.0, "reveal_stage": 3}}
    spec = compile_graphics_spec(visual, graph, state, camera, source_ref=source_ref)
    assert state_path.read_bytes() == before
    frame_path = tmp_path / "frame45.png"
    _extract_frame(source, frame_path, 45, ffmpeg_bin="ffmpeg")
    frame = cv2.imread(str(frame_path), cv2.IMREAD_UNCHANGED)
    backend = NativeBackend()
    session = backend.begin_session(source)
    kwargs = {"source_frame_path": frame_path}
    try:
        first, first_ledger = backend.render_rgba(session, frame, spec, **kwargs)
        second, second_ledger = backend.render_rgba(session, frame, spec, **kwargs)
    finally:
        backend.close_session(session)
    assert np.array_equal(first, second)
    assert first_ledger == second_ledger
    assert first_ledger["status"] == "READY"
    assert len(first_ledger["rendered_layers"]) == 1
    assert np.any(first[:, :, :3] != frame[:, :, :3])
