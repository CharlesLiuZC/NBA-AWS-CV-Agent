"""The single native runtime backend for broadcast graphics."""

from __future__ import annotations

import hashlib
import json
import subprocess
import threading
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Mapping

import cv2
import numpy as np

from .compositor import render_frame
from .contracts import canonical_sha256, validate_graphics_spec
from .mask.sidecar import load_approved_masks as load_sidecar_masks
from .video_export import export_clip as export_video_clip
from .video_export import probe_frame_pts, probe_media


@dataclass
class _Session:
    session_id: str
    source_path: Path
    source_sha256: str
    width: int
    height: int
    frame_pts: tuple[float, ...]
    verified_artifacts: dict[str, tuple[str, np.ndarray]] = field(default_factory=dict)
    open: bool = True


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


class NativeBackend:
    """OpenCV/FFmpeg renderer with no SDK selection or fallback path."""

    backend_name = "native_opencv_ffmpeg"

    def __init__(self) -> None:
        self._sessions: dict[str, _Session] = {}
        self._lock = threading.RLock()

    def probe(self, source_path: str | Path) -> dict:
        return asdict(probe_media(source_path))

    def begin_session(self, source_path: str | Path) -> str:
        probe = probe_media(source_path)
        session_id = f"native-{uuid.uuid4().hex}"
        with self._lock:
            self._sessions[session_id] = _Session(
                session_id=session_id,
                source_path=Path(probe.path),
                source_sha256=probe.source_sha256,
                width=probe.width,
                height=probe.height,
                frame_pts=tuple(probe_frame_pts(source_path)),
            )
        return session_id

    def _session(self, session_id: str) -> _Session:
        with self._lock:
            session = self._sessions.get(session_id)
            if session is None or not session.open:
                raise KeyError(f"native session is not open: {session_id}")
            return session

    def validate_source_binding(self, session_id: str, graphics_spec: Mapping[str, Any]) -> None:
        session = self._session(session_id)
        validate_graphics_spec(graphics_spec)
        frame = graphics_spec["frame"]
        if graphics_spec["source_ref"]["source_sha256"] != session.source_sha256:
            raise ValueError("graphics spec source SHA-256 does not bind the active native session")
        if (int(frame["width_px"]), int(frame["height_px"])) != (session.width, session.height):
            raise ValueError("graphics spec dimensions do not bind the native session")
        index = int(frame["source_frame_index"])
        if index >= len(session.frame_pts) or abs(session.frame_pts[index] - float(frame["source_pts_seconds"])) > 1e-6:
            raise ValueError("graphics spec frame/PTS does not bind decoded source timestamps")

    def verify_source_artifact(
        self, session_id: str, graphics_spec: Mapping[str, Any], source_frame_path: str | Path
    ) -> tuple[np.ndarray, dict]:
        """Prove an image artifact is the same exact source frame via FFmpeg.

        PNG can preserve 16-bit source samples while OpenCV video decode uses
        BGR8. Comparing with the same PNG decoder avoids weakening the check
        into a pixel tolerance. The checked artifact is cached by byte hash.
        """
        self.validate_source_binding(session_id, graphics_spec)
        session = self._session(session_id)
        path = Path(source_frame_path).resolve()
        digest = _sha256_file(path)
        index = int(graphics_spec["frame"]["source_frame_index"])
        key = f"{index}:{path}"
        cached = session.verified_artifacts.get(key)
        if cached is None or cached[0] != digest:
            result = subprocess.run(
                ["ffmpeg", "-v", "error", "-i", str(session.source_path), "-map", "0:v:0",
                 "-vf", f"select=eq(n\\,{index})", "-vsync", "0", "-frames:v", "1",
                 "-f", "image2pipe", "-c:v", "png", "-"],
                capture_output=True, timeout=90, check=False,
            )
            if result.returncode:
                raise RuntimeError(result.stderr.decode("utf-8", errors="replace"))
            exact = cv2.imdecode(np.frombuffer(result.stdout, np.uint8), cv2.IMREAD_UNCHANGED)
            artifact = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
            if exact is None or artifact is None or exact.shape != artifact.shape or exact.dtype != artifact.dtype or not np.array_equal(exact, artifact):
                raise ValueError("source frame artifact does not exactly match FFmpeg source frame decode")
            session.verified_artifacts[key] = (digest, artifact)
        artifact = session.verified_artifacts[key][1]
        return artifact.copy(), {"path": str(path), "sha256": digest, "source_frame_index": index,
                                 "source_pts_seconds": session.frame_pts[index], "verification": "exact_ffmpeg_png_raster"}

    @staticmethod
    def _manifest_source(manifest: Mapping[str, Any]) -> Mapping[str, Any]:
        source = manifest.get("source")
        return source if isinstance(source, Mapping) else manifest

    def load_approved_masks(
        self,
        session_id: str,
        graphics_spec: Mapping[str, Any],
        manifest_path: str | Path,
        *,
        artifact_root: str | Path,
        source_frame_path: str | Path,
    ) -> tuple[dict[str, dict], dict]:
        """Load only exact, approved, full-frame alpha sidecars."""
        session = self._session(session_id)
        self.validate_source_binding(session_id, graphics_spec)
        path = Path(manifest_path).resolve()
        frame = graphics_spec["frame"]
        source_ref = graphics_spec["source_ref"]
        frame_path = Path(source_frame_path).resolve()
        if not frame_path.is_file():
            raise FileNotFoundError(frame_path)
        expected_frame_sha = _sha256_file(frame_path)
        self.verify_source_artifact(session_id, graphics_spec, frame_path)
        raw = json.loads(path.read_text(encoding="utf-8"))
        try:
            manifest_pts = float(raw.get("source_pts_seconds"))
        except (TypeError, ValueError) as exc:
            raise ValueError("mask manifest source_pts_seconds is not finite") from exc
        if not np.isfinite(manifest_pts):
            raise ValueError("mask manifest source_pts_seconds is not finite")
        for item in raw.get("masks", []):
            try:
                entry_pts = float(item.get("source_pts_seconds"))
            except (AttributeError, TypeError, ValueError) as exc:
                raise ValueError("mask entry source_pts_seconds is not finite") from exc
            if not np.isfinite(entry_pts):
                raise ValueError("mask entry source_pts_seconds is not finite")
        sidecar, arrays = load_sidecar_masks(
            path,
            Path(artifact_root).resolve(),
            expected_source_media_sha256=session.source_sha256,
            expected_source_frame_sha256=expected_frame_sha,
            expected_source_frame_index=int(frame["source_frame_index"]),
            expected_source_pts_seconds=float(frame["source_pts_seconds"]),
            expected_frame_size=(session.width, session.height),
        )
        if source_ref["source_sha256"] != session.source_sha256:
            raise ValueError("graphics spec source SHA-256 does not bind the mask sidecar")
        declared_bindings = {
            (str(item.get("subject_ref")), str(item.get("sha256")))
            for item in graphics_spec.get("bindings", {}).get("mask_refs", [])
        }
        masks: dict[str, dict] = {}
        audit: list[dict] = []
        for item, alpha in zip(sidecar["masks"], arrays, strict=True):
            subject_ref = str(item["subject_ref"])
            binding = (subject_ref, str(item["sha256"]))
            if binding not in declared_bindings:
                raise ValueError(f"approved mask is absent from GraphicsSpec bindings: {subject_ref}")
            masks[subject_ref] = {
                "alpha": alpha,
                "review": {"status": "approved"},
                "sha256": item["sha256"],
                "source_frame_index": int(frame["source_frame_index"]),
                "source_pts_seconds": float(frame["source_pts_seconds"]),
                "width_px": session.width,
                "height_px": session.height,
            }
            audit.append({"subject_ref": subject_ref, "status": "loaded", "sha256": item["sha256"], "coverage_ratio": float(np.mean(alpha > 0))})
        return masks, {"manifest_path": str(path), "manifest_sha256": _sha256_file(path), "mask_audit": audit}

    def render_rgba(
        self,
        session_id: str,
        frame_bgr: np.ndarray,
        graphics_spec: Mapping[str, Any],
        *,
        mask_manifest_path: str | Path | None = None,
        mask_artifact_root: str | Path | None = None,
        source_frame_path: str | Path | None = None,
    ) -> tuple[np.ndarray, dict]:
        session = self._session(session_id)
        self.validate_source_binding(session_id, graphics_spec)
        if frame_bgr.shape[:2] != (session.height, session.width):
            raise ValueError("decoded frame raster does not bind the native session")
        masks = None
        manifest_audit = None
        source_audit = None
        if source_frame_path is not None:
            frame_file, source_audit = self.verify_source_artifact(session_id, graphics_spec, source_frame_path)
            if frame_file.shape != frame_bgr.shape or frame_file.dtype != frame_bgr.dtype or not np.array_equal(frame_file, frame_bgr):
                raise ValueError("frame_bgr does not exactly match the source frame artifact")
        else:
            capture = cv2.VideoCapture(str(session.source_path))
            try:
                capture.set(cv2.CAP_PROP_POS_FRAMES, int(graphics_spec["frame"]["source_frame_index"]))
                ok, decoded = capture.read()
            finally:
                capture.release()
            if not ok or decoded is None or not np.array_equal(decoded, frame_bgr):
                raise ValueError("frame_bgr does not exactly match the active source frame decode")
        if mask_manifest_path is not None:
            if mask_artifact_root is None or source_frame_path is None:
                raise ValueError("mask rendering requires explicit artifact root and source frame path")
            masks, manifest_audit = self.load_approved_masks(
                session_id,
                graphics_spec,
                mask_manifest_path,
                artifact_root=mask_artifact_root,
                source_frame_path=source_frame_path,
            )
        rendered, ledger = render_frame(frame_bgr, graphics_spec, masks)
        ledger["source_frame_artifact"] = source_audit
        ledger["mask_manifest"] = manifest_audit
        unsigned = dict(ledger)
        unsigned.pop("ledger_sha256")
        ledger["ledger_sha256"] = canonical_sha256(unsigned)
        alpha = np.full(rendered.shape[:2] + (1,), 255, dtype=np.uint8)
        return np.concatenate((rendered, alpha), axis=2), ledger

    def export_clip(self, session_id: str, *args: Any, **kwargs: Any) -> dict:
        session = self._session(session_id)
        source = args[0] if args else kwargs.get("source_path")
        if source is None or Path(source).resolve() != session.source_path:
            raise ValueError("export source does not match native session")
        kwargs["native_backend"] = self
        kwargs["native_session_id"] = session_id
        return export_video_clip(*args, **kwargs)

    def close_session(self, session_id: str) -> None:
        with self._lock:
            session = self._sessions.get(session_id)
            if session is None:
                return
            session.open = False
            session.verified_artifacts.clear()

