"""Bounded asynchronous worker for native still and clip jobs."""

from __future__ import annotations

import json
import hashlib
import math
import threading
import traceback
import uuid
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from typing import Any, Mapping

import cv2

from .native_backend import NativeBackend
from .contracts import canonical_sha256, validate_graphics_spec
from .time_map import build_time_map
from .video_export import export_clip, write_spec_svg


class RenderWorker:
    def __init__(self, *, max_workers: int = 2, report_root: str | Path = "artifacts/broadcast_graphics_engine_20261009/jobs") -> None:
        if isinstance(max_workers, bool) or not 1 <= max_workers <= 4:
            raise ValueError("max_workers must be between 1 and 4")
        self._pool = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="broadcast-native")
        self._root = Path(report_root).resolve()
        self._root.mkdir(parents=True, exist_ok=True)
        self._reports: dict[str, dict[str, Any]] = {}
        self._futures: dict[str, Future] = {}
        self._lock = threading.RLock()

    def _write(self, job_id: str) -> None:
        (self._root / f"{job_id}.json").write_text(
            json.dumps(self._reports[job_id], ensure_ascii=False, indent=2), encoding="utf-8"
        )

    def submit(self, render_job: Mapping[str, Any]) -> dict[str, str]:
        job = json.loads(json.dumps(dict(render_job), allow_nan=False))
        if job.get("kind") not in {"probe", "still", "clip"}:
            raise ValueError("job.kind must be probe, still, or clip")
        if not job.get("source_media_path"):
            raise ValueError("source_media_path is required")
        if job["kind"] != "probe" and not job.get("output_path"):
            raise ValueError("output_path is required")
        job_id = f"render-{uuid.uuid4().hex}"
        with self._lock:
            if sum(report["status"] in {"QUEUED", "RUNNING"} for report in self._reports.values()) >= 8:
                raise RuntimeError("native render queue is full")
            self._reports[job_id] = {"job_id": job_id, "status": "QUEUED", "job": job}
            self._write(job_id)
            self._futures[job_id] = self._pool.submit(self._execute, job_id, job)
        return {"job_id": job_id, "status": "QUEUED"}

    def _execute(self, job_id: str, job: dict[str, Any]) -> None:
        with self._lock:
            self._reports[job_id]["status"] = "RUNNING"
            self._write(job_id)
        try:
            self._verify_inputs(job)
            kind = job.get("kind")
            if kind == "probe":
                result = NativeBackend().probe(job["source_media_path"])
            elif kind == "still":
                result = self._render_still(job)
            elif kind == "clip":
                result = self._render_clip(job)
            else:
                raise ValueError("job.kind must be probe, still, or clip")
            with self._lock:
                self._reports[job_id].update({"status": "COMPLETED", "result": result})
                self._write(job_id)
        except Exception as exc:  # worker boundary records, rather than hides, failures
            with self._lock:
                self._reports[job_id].update(
                    {"status": "FAILED", "error": {"type": type(exc).__name__, "message": str(exc),
                                                     "traceback": traceback.format_exc()}}
                )
                self._write(job_id)

    @staticmethod
    def _verify_inputs(job: Mapping[str, Any]) -> None:
        artifacts = job.get("input_artifacts", [])
        declared: set[Path] = set()
        for item in artifacts:
            if set(item) != {"path", "sha256", "bytes"}:
                raise ValueError("input_artifacts requires path, sha256 and bytes")
            path = Path(item["path"]).resolve()
            if path in declared:
                raise ValueError("input_artifacts contains a duplicate path")
            declared.add(path)
            digest = hashlib.sha256()
            with path.open("rb") as handle:
                for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                    digest.update(chunk)
            if path.stat().st_size != item["bytes"] or digest.hexdigest() != item["sha256"]:
                raise ValueError(f"immutable input artifact changed before execution: {path}")
        binding = job.get("request_binding")
        if binding is not None:
            if not isinstance(binding, Mapping) or not artifacts:
                raise ValueError("bound native requests require immutable input_artifacts")
            unsigned = json.loads(json.dumps(dict(job)))
            expected = unsigned["request_binding"].pop("native_job_sha256", None)
            if expected != canonical_sha256(unsigned):
                raise ValueError("native_job_sha256 does not bind the submitted job")
            required = {Path(job["source_media_path"]).resolve()}
            for key in ("source_frame_path", "graphics_spec_path", "mask_manifest_path"):
                if job.get(key):
                    required.add(Path(job[key]).resolve())
            for item in job.get("spec_schedule", []):
                required.add(Path(item["graphics_spec_path"]).resolve())
                if item.get("mask_binding"):
                    required.update(Path(item["mask_binding"][key]).resolve() for key in ("manifest_path", "source_frame_path"))
            if not required <= declared:
                raise ValueError("immutable artifact list does not cover the native input paths")
        if job.get("output_path"):
            output = Path(job["output_path"]).resolve()
            if output == Path(job["source_media_path"]).resolve() or output in declared:
                raise ValueError("output_path must not overwrite any input artifact")

    def _render_still(self, job: Mapping[str, Any]) -> dict[str, Any]:
        backend = NativeBackend()
        session = backend.begin_session(job["source_media_path"])
        try:
            frame_path = Path(job["source_frame_path"]).resolve()
            frame = cv2.imread(str(frame_path), cv2.IMREAD_UNCHANGED)
            if frame is None:
                raise RuntimeError(f"cannot decode {frame_path}")
            spec = json.loads(Path(job["graphics_spec_path"]).read_text(encoding="utf-8"))
            kwargs: dict[str, Any] = {"source_frame_path": frame_path}
            if job.get("mask_manifest_path"):
                kwargs = {
                    "mask_manifest_path": job["mask_manifest_path"],
                    "mask_artifact_root": job["mask_artifact_root"],
                    "source_frame_path": frame_path,
                }
            rgba, ledger = backend.render_rgba(session, frame, spec, **kwargs)
            output = Path(job["output_path"]).resolve()
            output.parent.mkdir(parents=True, exist_ok=True)
            if not cv2.imwrite(str(output), rgba[:, :, :3]):
                raise RuntimeError(f"cannot write {output}")
            ledger_path = output.with_suffix(".ledger.json")
            ledger_path.write_text(json.dumps(ledger, ensure_ascii=False, indent=2), encoding="utf-8")
            svg_path = write_spec_svg(spec, output.with_suffix(".svg"))
            return {"output_path": str(output), "output_sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
                    "ledger_path": str(ledger_path), "ledger_sha256": hashlib.sha256(ledger_path.read_bytes()).hexdigest(),
                    "svg_path": str(svg_path), "ledger": ledger}
        finally:
            backend.close_session(session)

    def _render_clip(self, job: Mapping[str, Any]) -> dict[str, Any]:
        backend = NativeBackend()
        session = backend.begin_session(job["source_media_path"])
        specs = []

        def select(entry: Any) -> dict | None:
            for item in specs:
                start, end = item["presentation_range_seconds"]
                if start <= entry.presentation_pts_seconds < end:
                    return item["spec"]
            return None

        def select_mask(entry: Any) -> dict | None:
            for item in specs:
                start, end = item["presentation_range_seconds"]
                if start <= entry.presentation_pts_seconds < end:
                    return item["mask_binding"]
            return None

        try:
            mapping = build_time_map(job["operations"])
            if mapping.segments[0].presentation_start != 0 or float(mapping.duration) > 120:
                raise ValueError("native clip duration must start at zero and be at most 120 seconds")
            if len(job.get("spec_schedule", [])) > 7200:
                raise ValueError("native spec schedule exceeds 7200 entries")
            for item in job.get("spec_schedule", []):
                interval = item["presentation_range_seconds"]
                if len(interval) != 2 or any(isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) for value in interval):
                    raise ValueError("spec presentation range must contain two finite numbers")
                start, end = map(float, interval)
                if not 0 <= start < end <= float(mapping.duration) + 1e-9:
                    raise ValueError("spec presentation range must be positive and inside the clip")
                if specs and start < specs[-1]["presentation_range_seconds"][1] - 1e-9:
                    raise ValueError("spec schedule must be ordered and non-overlapping")
                spec = json.loads(Path(item["graphics_spec_path"]).read_text(encoding="utf-8"))
                validate_graphics_spec(spec)
                backend.validate_source_binding(session, spec)
                if item.get("source_frame_index", spec["frame"]["source_frame_index"]) != spec["frame"]["source_frame_index"]:
                    raise ValueError("schedule source_frame_index differs from compiled spec")
                specs.append({"presentation_range_seconds": [start, end], "spec": spec,
                              "mask_binding": item.get("mask_binding")})
            return export_clip(
                job["source_media_path"],
                job["output_path"],
                mapping,
                select,
                mask_binding_provider=select_mask,
                native_backend=backend,
                native_session_id=session,
                output_fps=job.get("output_fps", "30/1"),
                ledger_path=job.get("ledger_path"),
                crf=job.get("crf", 18),
            )
        finally:
            backend.close_session(session)

    def get_report(self, job_id: str) -> dict[str, Any]:
        with self._lock:
            if job_id not in self._reports:
                raise KeyError(job_id)
            return json.loads(json.dumps(self._reports[job_id]))


_DEFAULT_WORKER: RenderWorker | None = None
_DEFAULT_LOCK = threading.Lock()


def _default() -> RenderWorker:
    global _DEFAULT_WORKER
    with _DEFAULT_LOCK:
        if _DEFAULT_WORKER is None:
            _DEFAULT_WORKER = RenderWorker()
        return _DEFAULT_WORKER


def submit(render_job: Mapping[str, Any]) -> dict[str, str]:
    return _default().submit(render_job)


def get_report(job_id: str) -> dict[str, Any]:
    return _default().get_report(job_id)


__all__ = ["RenderWorker", "get_report", "submit"]

