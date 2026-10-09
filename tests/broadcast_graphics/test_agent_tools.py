from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import time
from pathlib import Path

import pytest

from agent.commentator.tools import TOOLS
from agent.commentator.tools.broadcast_graphics import (
    inspect_render_report as wrapped_inspect,
    list_visualizable_claims as wrapped_list,
    plan_overlay as wrapped_plan,
    preview_overlay as wrapped_preview,
    render_approved_episode as wrapped_render,
)
from tools.broadcast_graphics.agent_tools import configure_runtime


def _update_local_test_release(root: Path, documents: dict[str, bytes]) -> None:
    """Only writes the isolated test mirror, never the repository pointer."""
    release_dir = root / "releases/run-a/rev-1"
    release_path = release_dir / "release.json"
    release = json.loads(release_path.read_text(encoding="utf-8"))
    objects = {row["name"]: row for row in release["objects"]}
    for name, body in documents.items():
        path = release_dir / name
        path.write_bytes(body)
        objects[name] = {"name": name, "key": f"releases/run-a/rev-1/{name}", "sha256": hashlib.sha256(body).hexdigest(), "bytes": len(body)}
    release["objects"] = list(objects.values())
    release_path.write_bytes(_bytes(release))


def _native_test_mirror(root: Path) -> dict[str, Path]:
    paths = build_published_bundle(root)
    release_dir = root / "releases/run-a/rev-1"
    source = release_dir / "test-source.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=navy:s=200x120:r=30:d=2", "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=2", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-t", "2", str(source)], check=True, capture_output=True)
    # Fresh FrameState is created by the sole writer via its mandated entry.
    from world_model.pipeline_entry import build_worldstate
    observation_dir = root / "test-observations"
    observation_dir.mkdir()
    tracks, events, state = (observation_dir / name for name in ("tracks.jsonl", "events.json", "worldstate.jsonl"))
    tracks.write_text(json.dumps({"t": 1.5, "seg_id": 1, "frame": 45, "players": []}) + "\n", encoding="utf-8")
    events.write_text('{"events": []}', encoding="utf-8")
    build_worldstate(tracks, events, None, state, schema="v2", run_id="run-a")
    native_state = json.loads(state.read_text(encoding="utf-8"))
    assert "revision" not in native_state["state_ref"]
    before = _bytes(native_state)
    inputs = json.loads(paths["graphics_inputs.json"].read_text(encoding="utf-8"))
    inputs["frames"][0]["frame_state"] = native_state
    inputs["frames"][0]["source_ref"]["seg_id"] = "1"
    inputs["frames"][0]["camera_mapping"]["state_ref"]["seg_id"] = "1"
    inputs["frames"][0]["source_ref"]["source_sha256"] = hashlib.sha256(source.read_bytes()).hexdigest()
    source_sha = inputs["frames"][0]["source_ref"]["source_sha256"]
    proof = {"schema_version": "nba_media_probe_evidence/v1", "source_media_sha256": source_sha,
        "time_base": "1/30", "frames": [{"source_frame_index": 45, "pts": 45, "pts_seconds": 1.5}]}
    proof_bytes = _bytes(proof)
    inputs["frames"][0]["source_ref"]["timestamp_bridge"] = {
        "method": "ffprobe_exact_frame", "source_frame_index": 45, "original_source_t_s": 1.5,
        "exact_source_pts_seconds": 1.5, "error_seconds": 0.0, "source_media_sha256": source_sha,
        "evidence_ref": "media_probe.json#/frames/source_frame_index=45",
        "evidence_sha256": hashlib.sha256(proof_bytes).hexdigest(),
    }
    recipe = {
        "schema_version": "broadcast_graphics_render_recipe/v1", "run_id": "run-a", "revision": "rev-1",
        "validation_mode": "TEST_LOCAL", "source_media_object": source.name,
        "occurrences": [{"occurrence_id": "occ-1", "operations": [{"mode": "freeze", "source_start_seconds": 1.5, "duration_seconds": 0.2}],
            "spec_schedule": [{"source_frame_index": 45, "presentation_range_seconds": [start, end]}
                for start, end in ((0.0, 0.05), (0.05, 0.1), (0.1, 0.15), (0.15, 0.2))], "output_fps": "30/1"}],
    }
    graph = json.loads(paths["claim_graph.json"].read_text(encoding="utf-8"))
    graph["claims"][0]["as_of"]["seg_id"] = "1"
    _update_local_test_release(root, {"claim_graph.json": _bytes(graph), "graphics_inputs.json": _bytes(inputs), "render_recipe.json": _bytes(recipe), "media_probe.json": proof_bytes, source.name: source.read_bytes()})
    assert _bytes(inputs["frames"][0]["frame_state"]) == before
    return paths


def _bytes(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")


def build_published_bundle(root: Path, *, run_id: str = "run-a", revision: str = "rev-1") -> dict[str, Path]:
    frame_ref = {
        "run_id": run_id,
        "revision": revision,
        "seg_id": "seg-1",
        "source_frame_index": 45,
        "source_pts_seconds": 1.5,
        "builder_version": "state-builder-v0.2",
        "cut_id": "cut-1",
    }
    claim = {
        "claim_id": "claim-1",
        "kind": "observed",
        "as_of": frame_ref,
        "evidence_refs": [{"type": "worldstate", "sha256": "c" * 64}],
        "dependency_claim_ids": [],
        "status": "active",
        "display_policy": "show",
        "allowed_phrases": ["审核字幕"],
        "forbidden_phrases": [],
    }
    graph = {
        "schema": "claim_graph/v1", "state": "PASS", "run_id": run_id,
        "revision": revision, "claims": [claim],
    }
    visual = {
        "schema": "visual_spec/v1", "run_id": run_id, "revision": revision,
        "layers": [{"type": "caption", "layer_id": "caption-1", "claim_id": "claim-1", "text": "审核字幕"}],
        "timeline": {"occurrence_id": "occ-1", "presentation_mode": "freeze", "presentation_pts_seconds": 0.0, "reveal_stage": 3},
    }
    frame_state = {
        "schema_version": "framestate/v2",
        "state_ref": frame_ref,
        "frame": {"width_px": 200, "height_px": 120},
        "players": [],
    }
    camera = {
        "schema_version": "camera_mapping/v1", "run_id": run_id, "revision": revision,
        "state_ref": frame_ref, "status": "valid", "source_frame_index": 45,
        "source_pts_seconds": 1.5, "cut_id": "cut-1",
        "frame": {"width_px": 200, "height_px": 120},
        "valid_from_source_pts_seconds": 1.0, "valid_until_source_pts_seconds": 2.0,
        "source_unit": "court_ft", "target_unit": "image_px",
        "provenance_mode": "automatic", "temporal_mode": "online",
        "H_court_to_image": [[1, 0, 0], [0, 1, 0], [0, 0, 1]],
    }
    source = {
        "run_id": run_id, "revision": revision, "seg_id": "seg-1",
        "source_frame_index": 45, "source_pts_seconds": 1.5,
        "media_id": "media-1", "source_sha256": "a" * 64,
        "frame": {"width_px": 200, "height_px": 120},
    }
    inputs = {
        "schema_version": "broadcast_graphics_inputs/v1",
        "frames": [{
            "source_frame_index": 45,
            "frame_state": frame_state,
            "camera_mapping": camera,
            "source_ref": source,
            "identity_evidence": None,
            "mask_refs": [],
        }],
    }
    documents = {
        "claim_graph.json": _bytes(graph),
        "visual_spec.json": _bytes(visual),
        "graphics_inputs.json": _bytes(inputs),
    }
    prefix = Path("releases") / run_id / revision
    release_dir = root / prefix
    release_dir.mkdir(parents=True)
    paths: dict[str, Path] = {}
    objects = []
    for name, body in documents.items():
        path = release_dir / name
        path.write_bytes(body)
        paths[name] = path
        objects.append({
            "name": name,
            "key": (prefix / name).as_posix(),
            "sha256": hashlib.sha256(body).hexdigest(),
            "bytes": len(body),
        })
    manifest_sha = "f" * 64
    release = {
        "schema": "runbundle_release/v1",
        "run_id": run_id,
        "revision": revision,
        "artifact_prefix": prefix.as_posix(),
        "immutable": True,
        "manifest_sha256": manifest_sha,
        "objects": objects,
        "claim_gate": {"state": "PASS"},
    }
    release_path = release_dir / "release.json"
    release_path.write_bytes(_bytes(release))
    pointer_dir = root / "published"
    pointer_dir.mkdir(parents=True)
    pointer = {
        "schema": "published_pointer/v1",
        "run_id": run_id,
        "revision": revision,
        "artifact_prefix": prefix.as_posix(),
        "manifest_sha256": manifest_sha,
        "published_time": "2026-10-09T00:00:00Z",
    }
    paths["current.json"] = pointer_dir / "current.json"
    paths["current.json"].write_bytes(_bytes(pointer))
    return paths


@pytest.mark.parametrize("alteration", [None, "unreleased_path", "proof_hash", "proof_frame"])
def test_preview_local_rounding_bridge_resolves_only_exact_released_ffprobe_evidence(tmp_path, alteration):
    root = tmp_path / "TEST_LOCAL-rounding-mirror"
    paths = build_published_bundle(root)
    inputs = json.loads(paths["graphics_inputs.json"].read_text(encoding="utf-8"))
    record = inputs["frames"][0]
    exact = 46 / 30
    state_ref = record["frame_state"]["state_ref"]
    state_ref.pop("source_pts_seconds")
    state_ref["source_t_s"] = 1.533
    state_ref["pts"] = None
    record["source_ref"].update({"source_pts_seconds": exact, "publication_status": "LOCAL_VALIDATION"})
    record["camera_mapping"]["source_pts_seconds"] = exact
    record["camera_mapping"]["state_ref"]["source_pts_seconds"] = exact
    graph = json.loads(paths["claim_graph.json"].read_text(encoding="utf-8"))
    graph["claims"][0]["as_of"]["source_pts_seconds"] = exact
    proof = {"schema_version": "nba_media_probe_evidence/v1", "source_media_sha256": "a" * 64,
        "time_base": "1/30", "frames": [{"source_frame_index": 45, "pts": 46, "pts_seconds": exact}]}
    if alteration == "proof_frame":
        proof["frames"][0]["source_frame_index"] = 46
    proof_bytes = _bytes(proof)
    evidence_path = paths["graphics_inputs.json"].parent / "media_probe.json"
    record["source_ref"]["timestamp_bridge"] = {
        "method": "ffprobe_exact_frame", "source_frame_index": 45, "original_source_t_s": 1.533,
        "exact_source_pts_seconds": exact, "error_seconds": exact - 1.533, "source_media_sha256": "a" * 64,
        "evidence_ref": evidence_path.as_posix() + "#/frames/source_frame_index=45",
        "evidence_sha256": hashlib.sha256(proof_bytes).hexdigest(),
    }
    if alteration == "unreleased_path":
        record["source_ref"]["timestamp_bridge"]["evidence_ref"] = (tmp_path / "unreleased.json").as_posix() + "#/frames/source_frame_index=45"
    elif alteration == "proof_hash":
        record["source_ref"]["timestamp_bridge"]["evidence_sha256"] = "f" * 64
    _update_local_test_release(root, {"claim_graph.json": _bytes(graph), "graphics_inputs.json": _bytes(inputs), "media_probe.json": proof_bytes})
    runtime = configure_runtime(published_root=root)
    plan = runtime.plan_overlay("run-a", "rev-1", "occ-1")
    preview = runtime.preview_overlay("run-a", "rev-1", plan["plan_id"], 45)
    if alteration is None:
        assert preview["status"] == "READY"
        assert preview["publication_status"] == "LOCAL_VALIDATION"
    elif alteration == "unreleased_path":
        assert preview["reason_code"] == "UNSAFE_RELEASE_PATH"
    elif alteration == "proof_hash":
        assert preview["reason_code"] == "OBJECT_HASH_MISMATCH"
    else:
        assert preview["reason_code"] == "GRAPHICS_INPUT_SCHEMA"


def _hash_tree(root: Path) -> dict[str, str]:
    return {
        path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in root.rglob("*") if path.is_file()
    }


class FakeRenderWorker:
    def submit(self, request):
        return {
            "status": "QUEUED", "run_id": request["run_id"], "revision": request["revision"],
            "job_id": "job-1", "reason_code": None, "report_sha256": None, "evidence_refs": [],
        }

    def inspect(self, request):
        return {
            "status": "READY", "run_id": request["run_id"], "revision": request["revision"],
            "job_id": request["job_id"], "reason_code": None, "report_sha256": "9" * 64,
            "evidence_refs": ["render-ledger:9"],
        }


def test_five_tools_are_in_real_registry_and_missing_root_is_explicit(monkeypatch):
    monkeypatch.delenv("NBAWS_PUBLISHED_ROOT", raising=False)
    configure_runtime(published_root=None)
    names = [getattr(item, "__name__", "") for item in TOOLS]
    assert names[-5:] == [
        "list_visualizable_claims", "plan_overlay", "preview_overlay",
        "render_approved_episode", "inspect_render_report",
    ]
    value = json.loads(wrapped_list("run-a", "rev-1"))
    assert value["status"] == "NOT_AVAILABLE"
    assert value["reason_code"] == "PUBLISHED_ROOT_NOT_CONFIGURED"


def test_list_plan_preview_are_hash_bound_and_do_not_mutate_release(tmp_path):
    root = tmp_path / "published-mirror"
    build_published_bundle(root)
    configure_runtime(published_root=root)
    before = _hash_tree(root)

    listed = json.loads(wrapped_list("run-a", "rev-1", "occ-1"))
    assert listed["status"] == "READY"
    assert [row["claim_id"] for row in listed["claims"]] == ["claim-1"]

    planned = json.loads(wrapped_plan("run-a", "rev-1", "occ-1", "evidence_first"))
    assert planned["status"] == "READY"
    assert planned["claim_ids"] == ["claim-1"]
    assert "coordinates" not in json.dumps(planned).lower()

    preview = json.loads(wrapped_preview("run-a", "rev-1", planned["plan_id"], 45, "metadata"))
    assert preview["status"] == "READY"
    assert preview["visible_layer_count"] == 1
    assert preview["publication_status"] == "UNPUBLISHED_COMPILED"
    assert _hash_tree(root) == before


def test_stale_revision_and_object_tamper_never_fall_back(tmp_path):
    root = tmp_path / "published-mirror"
    paths = build_published_bundle(root)
    configure_runtime(published_root=root)
    stale = json.loads(wrapped_list("run-a", "rev-stale"))
    assert stale["status"] == "NOT_AVAILABLE"
    assert stale["reason_code"] == "POINTER_VERSION_MISMATCH"

    paths["visual_spec.json"].write_bytes(paths["visual_spec.json"].read_bytes() + b" ")
    tampered = json.loads(wrapped_list("run-a", "rev-1"))
    assert tampered["status"] == "BLOCKED"
    assert tampered["reason_code"] == "OBJECT_HASH_MISMATCH"


def test_async_render_worker_reports_real_states_and_no_worker_is_not_available(tmp_path):
    root = tmp_path / "published-mirror"
    build_published_bundle(root)
    configure_runtime(published_root=root)
    planned = json.loads(wrapped_plan("run-a", "rev-1", "occ-1"))
    missing = json.loads(wrapped_render("run-a", "rev-1", planned["plan_id"], "broadcast_clean"))
    assert missing["status"] == "NOT_AVAILABLE"
    assert missing["reason_code"] == "RENDER_WORKER_NOT_CONFIGURED"

    configure_runtime(published_root=root, render_worker=FakeRenderWorker())
    planned = json.loads(wrapped_plan("run-a", "rev-1", "occ-1"))
    queued = json.loads(wrapped_render("run-a", "rev-1", planned["plan_id"], "broadcast_clean"))
    assert queued["status"] == "QUEUED" and queued["job_id"] == "job-1"
    report = json.loads(wrapped_inspect("run-a", "rev-1", "job-1"))
    assert report["status"] == "READY"
    assert report["report_sha256"] == "9" * 64


def test_request_cannot_supply_paths_coordinates_text_or_arbitrary_presets(tmp_path):
    root = tmp_path / "published-mirror"
    build_published_bundle(root)
    configure_runtime(published_root=root)
    invalid_ref = json.loads(wrapped_list("../release", "rev-1"))
    assert invalid_ref["status"] == "NOT_AVAILABLE"
    assert invalid_ref["reason_code"] == "INVALID_REFERENCE"
    invalid_enum = json.loads(wrapped_plan("run-a", "rev-1", "occ-1", "C:/custom-style.js"))
    assert invalid_enum["status"] == "INVALID_REQUEST"
    # Callable schemas themselves expose only trusted refs, a frame index, and enums.
    assert "path" not in wrapped_preview.__annotations__
    assert "coordinates" not in wrapped_plan.__annotations__
    assert "text" not in wrapped_plan.__annotations__


@pytest.mark.skipif(shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None, reason="native export requires installed FFmpeg")
def test_reference_only_tools_complete_real_native_async_render(tmp_path):
    from tools.broadcast_graphics.render_worker import RenderWorker
    mirror, outputs = tmp_path / "TEST_LOCAL-mirror", tmp_path / "native-outputs"
    _native_test_mirror(mirror)
    before = _hash_tree(mirror)
    worker = RenderWorker(max_workers=1, report_root=tmp_path / "native-reports")
    runtime = configure_runtime(published_root=mirror, native_worker=worker, render_artifact_root=outputs)
    listed = json.loads(wrapped_list("run-a", "rev-1", "occ-1"))
    assert listed["status"] == "READY"
    planned = json.loads(wrapped_plan("run-a", "rev-1", "occ-1"))
    preview = json.loads(wrapped_preview("run-a", "rev-1", planned["plan_id"], 45))
    assert preview["status"] == "READY"
    queued = json.loads(wrapped_render("run-a", "rev-1", planned["plan_id"]))
    assert queued["status"] == "QUEUED", queued
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        report = json.loads(wrapped_inspect("run-a", "rev-1", queued["job_id"]))
        if report["status"] != "QUEUED":
            break
        time.sleep(0.05)
    assert report["status"] == "READY", report
    native = worker.get_report(queued["job_id"])
    assert native["status"] == "COMPLETED"
    assert native["result"]["rendered_frame_count"] == 6
    assert native["result"]["cleanplate_frame_count"] == 0
    assert len(native["job"]["spec_schedule"]) == 4
    artifact_paths = [item["path"] for item in native["job"]["input_artifacts"]]
    assert len(artifact_paths) == len(set(artifact_paths)) == 6
    assert sum(path.endswith("media_probe.json") for path in artifact_paths) == 1
    assert report["output_sha256"] == native["result"]["output_sha256"]
    assert report["ledger_sha256"] == native["result"]["ledger_sha256"]
    assert report["request_sha256"] == queued["request_sha256"]
    assert report["schedule_sha256"] == queued["schedule_sha256"]
    assert _hash_tree(mirror) == before
    assert native["job"]["source_media_path"] == str((mirror / "releases/run-a/rev-1/test-source.mp4").resolve())
    assert "path" not in queued
    assert runtime.jobs[queued["job_id"]]["release_sha256"] == listed["release_sha256"]
    # Retain explicit call evidence next to actual test artifacts.
    (tmp_path / "tool-native-integration.json").write_text(json.dumps({"validation_mode": "TEST_LOCAL", "listed": listed, "planned": planned, "preview": preview, "queued": queued, "inspected": report, "native_report": native}, ensure_ascii=False, indent=2), encoding="utf-8")
    # A completed task cannot be inspected through a different identity.
    wrong = json.loads(wrapped_inspect("run-other", "rev-1", queued["job_id"]))
    assert wrong["status"] == "BLOCKED" and wrong["reason_code"] == "JOB_VERSION_MISMATCH"
    # A pointer edit at the same version is still stale, even after completion.
    pointer = mirror / "published/current.json"
    pointer.write_bytes(pointer.read_bytes() + b" ")
    stale = json.loads(wrapped_inspect("run-a", "rev-1", queued["job_id"]))
    assert stale["status"] == "BLOCKED" and stale["reason_code"] == "POINTER_CHANGED"


def test_native_dispatcher_missing_recipe_and_unsafe_object_path_fail_closed(tmp_path):
    class MustNotSubmit:
        def submit(self, request):
            raise AssertionError("invalid bundle must never submit native job")
    mirror = tmp_path / "TEST_LOCAL-mirror"
    build_published_bundle(mirror)
    configure_runtime(published_root=mirror, native_worker=MustNotSubmit(), render_artifact_root=tmp_path / "jobs")
    plan = json.loads(wrapped_plan("run-a", "rev-1", "occ-1"))
    missing = json.loads(wrapped_render("run-a", "rev-1", plan["plan_id"]))
    assert missing["status"] == "NOT_AVAILABLE" and missing["reason_code"] == "OBJECT_NOT_AVAILABLE"
    release = mirror / "releases/run-a/rev-1/release.json"
    value = json.loads(release.read_text(encoding="utf-8"))
    value["objects"][0]["key"] = "releases/run-a/rev-1/file:alternate-stream"
    release.write_bytes(_bytes(value))
    unsafe = json.loads(wrapped_list("run-a", "rev-1"))
    assert unsafe["status"] == "BLOCKED" and unsafe["reason_code"] == "UNSAFE_RELEASE_PATH"


@pytest.mark.skipif(shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None, reason="native export requires installed FFmpeg")
def test_native_dispatcher_frame_mismatch_reports_actual_worker_failure(tmp_path):
    from tools.broadcast_graphics.render_worker import RenderWorker
    mirror = tmp_path / "TEST_LOCAL-mirror"
    _native_test_mirror(mirror)
    recipe_path = mirror / "releases/run-a/rev-1/render_recipe.json"
    recipe = json.loads(recipe_path.read_text(encoding="utf-8"))
    # Approved spec is frame45/1.5s; TimeMap now asks frame0/0s.  A native
    # mismatch is a real FAILED task, never silently rendered as cleanplate.
    recipe["occurrences"][0]["operations"][0]["source_start_seconds"] = 0.0
    _update_local_test_release(mirror, {"render_recipe.json": _bytes(recipe)})
    worker = RenderWorker(max_workers=1, report_root=tmp_path / "native-reports")
    configure_runtime(published_root=mirror, native_worker=worker, render_artifact_root=tmp_path / "outputs")
    plan = json.loads(wrapped_plan("run-a", "rev-1", "occ-1"))
    queued = json.loads(wrapped_render("run-a", "rev-1", plan["plan_id"]))
    assert queued["status"] == "QUEUED", queued
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        report = json.loads(wrapped_inspect("run-a", "rev-1", queued["job_id"]))
        if report["status"] != "QUEUED":
            break
        time.sleep(0.05)
    assert report["status"] == "FAILED", report
    assert report["reason_code"] == "NATIVE_RENDER_FAILED"
    assert "frame" in report["native_error"]["message"].lower()
    assert report["output_sha256"] is None


def test_catalog_rejects_outcome_source_kind_and_nonfinite_json(tmp_path):
    mirror = tmp_path / "TEST_LOCAL-mirror"
    paths = build_published_bundle(mirror)
    graph = json.loads(paths["claim_graph.json"].read_text(encoding="utf-8"))
    graph["claims"][0]["evidence_refs"] = [{"source_kind": "outcome"}]
    _update_local_test_release(mirror, {"claim_graph.json": _bytes(graph)})
    configure_runtime(published_root=mirror)
    assert json.loads(wrapped_list("run-a", "rev-1"))["claims"] == []
    body = b'{"schema": "claim_graph/v1", "state": "PASS", "claims": [], "invalid": NaN}'
    _update_local_test_release(mirror, {"claim_graph.json": body})
    value = json.loads(wrapped_list("run-a", "rev-1"))
    assert value["reason_code"] == "OBJECT_MALFORMED"


def test_inspect_rejects_worker_job_swap_and_unknown_job(tmp_path):
    class SwappedReportWorker(FakeRenderWorker):
        def inspect(self, request):
            return {**super().inspect(request), "job_id": "job-other"}
    mirror = tmp_path / "TEST_LOCAL-mirror"
    build_published_bundle(mirror)
    configure_runtime(published_root=mirror, render_worker=SwappedReportWorker())
    plan = json.loads(wrapped_plan("run-a", "rev-1", "occ-1"))
    queued = json.loads(wrapped_render("run-a", "rev-1", plan["plan_id"]))
    swapped = json.loads(wrapped_inspect("run-a", "rev-1", queued["job_id"]))
    assert swapped["status"] == "BLOCKED" and swapped["reason_code"] == "JOB_BINDING_MISMATCH"
    unknown = json.loads(wrapped_inspect("run-a", "rev-1", "not-a-real-job"))
    assert unknown["status"] == "NOT_AVAILABLE" and unknown["reason_code"] == "JOB_NOT_AVAILABLE"
