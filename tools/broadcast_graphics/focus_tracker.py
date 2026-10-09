"""Fail-closed short-term focus tracking for broadcast overlays.

Local optical flow/CSRT supplies motion continuity only.  A detector candidate
may correct or reacquire a focus track only when its identity evidence is
compatible with the target.  Proximity alone never changes the displayed
subject.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal, Protocol, Sequence

import numpy as np

try:  # OpenCV is optional for contract-only consumers.
    import cv2  # type: ignore
except ImportError:  # pragma: no cover - exercised in minimal deployments.
    cv2 = None


IdentityState = Literal["confirmed", "unconfirmed", "conflict", "unknown"]
TrackHealth = Literal[
    "tracked",
    "occluded",
    "identity_conflict",
    "lost",
    "stale",
    "cut_reset",
    "uninitialized",
]


def _bbox_valid(box: Sequence[float]) -> bool:
    return (
        isinstance(box, (list, tuple)) and len(box) == 4
        and all(_finite_number(value) for value in box)
        and float(box[2]) > float(box[0])
        and float(box[3]) > float(box[1])
    )


def _finite_number(value: Any) -> bool:
    return not isinstance(value, bool) and isinstance(value, (int, float)) and bool(np.isfinite(value))


def _validate_source(seg_id: str, frame: int, pts: float) -> None:
    if not isinstance(seg_id, str) or not seg_id:
        raise ValueError("seg_id must be a non-empty string")
    if isinstance(frame, bool) or not isinstance(frame, int) or frame < 0:
        raise ValueError("source_frame_index must be a nonnegative integer")
    if not _finite_number(pts) or pts < 0:
        raise ValueError("source_pts_seconds must be a nonnegative finite JSON number")


def bbox_iou(a: Sequence[float], b: Sequence[float]) -> float:
    if not _bbox_valid(a) or not _bbox_valid(b):
        return 0.0
    x1 = max(float(a[0]), float(b[0]))
    y1 = max(float(a[1]), float(b[1]))
    x2 = min(float(a[2]), float(b[2]))
    y2 = min(float(a[3]), float(b[3]))
    intersection = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    area_a = (float(a[2]) - float(a[0])) * (float(a[3]) - float(a[1]))
    area_b = (float(b[2]) - float(b[0])) * (float(b[3]) - float(b[1]))
    union = area_a + area_b - intersection
    return 0.0 if union <= 0.0 else intersection / union


@dataclass(frozen=True)
class FocusTarget:
    subject_ref: str
    identity_state: IdentityState
    display_label: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.subject_ref, str) or not self.subject_ref:
            raise ValueError("subject_ref cannot be empty")
        if self.identity_state not in {"confirmed", "unconfirmed", "conflict", "unknown"}:
            raise ValueError("invalid identity_state")
        if self.identity_state != "confirmed" and self.display_label is not None:
            raise ValueError("unconfirmed targets cannot carry a display label")


@dataclass(frozen=True)
class Detection:
    bbox_xyxy: tuple[float, float, float, float]
    confidence: float
    track_id: int | str | None
    subject_ref: str | None = None
    identity_state: IdentityState = "unknown"
    evidence_refs: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not _bbox_valid(self.bbox_xyxy):
            raise ValueError(f"invalid bbox: {self.bbox_xyxy}")
        if not _finite_number(self.confidence) or not 0.0 <= self.confidence <= 1.0:
            raise ValueError("confidence must be within [0,1]")
        if self.identity_state not in {"confirmed", "unconfirmed", "conflict", "unknown"}:
            raise ValueError("invalid identity_state")
        if self.identity_state == "confirmed" and not self.subject_ref:
            raise ValueError("confirmed detection requires subject_ref")


@dataclass(frozen=True)
class FocusObservation:
    seg_id: str
    source_frame_index: int
    source_pts_seconds: float
    subject_ref: str | None
    identity_state: IdentityState
    display_label: str | None
    track_id: int | str | None
    bbox_xyxy: tuple[float, float, float, float] | None
    confidence: float
    health: TrackHealth
    visible: bool
    reacquired: bool = False
    detector_id_switch: bool = False
    reason_codes: tuple[str, ...] = ()
    evidence_refs: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class FocusTrackerConfig:
    minimum_detection_confidence: float = 0.35
    minimum_iou: float = 0.25
    ambiguity_iou_delta: float = 0.05
    max_occluded_frames: int = 3
    max_stale_seconds: float = 0.25

    def __post_init__(self) -> None:
        for key in ("minimum_detection_confidence", "minimum_iou", "ambiguity_iou_delta"):
            value = getattr(self, key)
            if not _finite_number(value) or not 0 <= value <= 1:
                raise ValueError(f"{key} must be a finite number within [0,1]")
        if isinstance(self.max_occluded_frames, bool) or not isinstance(self.max_occluded_frames, int) or self.max_occluded_frames < 0:
            raise ValueError("max_occluded_frames must be a nonnegative integer")
        if not _finite_number(self.max_stale_seconds) or self.max_stale_seconds <= 0:
            raise ValueError("max_stale_seconds must be positive and finite")


class LocalBoxBackend(Protocol):
    name: str

    def initialize(self, frame_bgr: np.ndarray, bbox_xyxy: Sequence[float]) -> bool: ...

    def update(self, frame_bgr: np.ndarray) -> tuple[float, float, float, float] | None: ...

    def reset(self) -> None: ...


class KLTBoxBackend:
    """Small OpenCV KLT translation tracker used between detector updates."""

    name = "opencv_klt"

    def __init__(self, *, max_corners: int = 80, min_points: int = 4) -> None:
        if cv2 is None:
            raise RuntimeError("OpenCV is not available")
        self.max_corners = max_corners
        self.min_points = min_points
        self._gray: np.ndarray | None = None
        self._points: np.ndarray | None = None
        self._bbox: tuple[float, float, float, float] | None = None

    @staticmethod
    def _gray_image(frame_bgr: np.ndarray) -> np.ndarray:
        if frame_bgr.ndim != 3 or frame_bgr.shape[2] != 3:
            raise ValueError("frame_bgr must have shape HxWx3")
        return cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)

    def initialize(self, frame_bgr: np.ndarray, bbox_xyxy: Sequence[float]) -> bool:
        self.reset()
        if not _bbox_valid(bbox_xyxy):
            return False
        gray = self._gray_image(frame_bgr)
        height, width = gray.shape
        x1, y1, x2, y2 = [float(value) for value in bbox_xyxy]
        mask = np.zeros_like(gray)
        left = max(0, min(width - 1, int(np.floor(x1))))
        top = max(0, min(height - 1, int(np.floor(y1))))
        right = max(left + 1, min(width, int(np.ceil(x2))))
        bottom = max(top + 1, min(height, int(np.ceil(y2))))
        mask[top:bottom, left:right] = 255
        points = cv2.goodFeaturesToTrack(
            gray,
            mask=mask,
            maxCorners=self.max_corners,
            qualityLevel=0.01,
            minDistance=4,
            blockSize=5,
        )
        if points is None or len(points) < self.min_points:
            return False
        self._gray = gray
        self._points = points
        self._bbox = (x1, y1, x2, y2)
        return True

    def update(self, frame_bgr: np.ndarray) -> tuple[float, float, float, float] | None:
        if self._gray is None or self._points is None or self._bbox is None:
            return None
        next_gray = self._gray_image(frame_bgr)
        next_points, status, _ = cv2.calcOpticalFlowPyrLK(
            self._gray,
            next_gray,
            self._points,
            None,
            winSize=(21, 21),
            maxLevel=3,
            criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 20, 0.03),
        )
        if next_points is None or status is None:
            self.reset()
            return None
        valid = status.reshape(-1).astype(bool)
        old = self._points.reshape(-1, 2)[valid]
        new = next_points.reshape(-1, 2)[valid]
        if len(new) < self.min_points:
            self.reset()
            return None
        displacement = np.median(new - old, axis=0)
        if not np.all(np.isfinite(displacement)):
            self.reset()
            return None
        dx, dy = float(displacement[0]), float(displacement[1])
        x1, y1, x2, y2 = self._bbox
        height, width = next_gray.shape
        moved = (
            max(0.0, min(width - 1.0, x1 + dx)),
            max(0.0, min(height - 1.0, y1 + dy)),
            max(1.0, min(float(width), x2 + dx)),
            max(1.0, min(float(height), y2 + dy)),
        )
        if not _bbox_valid(moved):
            self.reset()
            return None
        self._gray = next_gray
        self._points = new.reshape(-1, 1, 2).astype(np.float32)
        self._bbox = moved
        return moved

    def reset(self) -> None:
        self._gray = None
        self._points = None
        self._bbox = None


class CSRTBoxBackend:
    """OpenCV-contrib CSRT wrapper when that backend is installed."""

    name = "opencv_csrt"

    def __init__(self) -> None:
        if cv2 is None:
            raise RuntimeError("OpenCV is not available")
        self._tracker: Any | None = None

    @staticmethod
    def available() -> bool:
        if cv2 is None:
            return False
        return hasattr(cv2, "TrackerCSRT_create") or (
            hasattr(cv2, "legacy") and hasattr(cv2.legacy, "TrackerCSRT_create")
        )

    def initialize(self, frame_bgr: np.ndarray, bbox_xyxy: Sequence[float]) -> bool:
        self.reset()
        if not self.available() or not _bbox_valid(bbox_xyxy):
            return False
        creator = getattr(cv2, "TrackerCSRT_create", None)
        if creator is None:
            creator = cv2.legacy.TrackerCSRT_create
        self._tracker = creator()
        x1, y1, x2, y2 = [float(value) for value in bbox_xyxy]
        result = self._tracker.init(frame_bgr, (x1, y1, x2 - x1, y2 - y1))
        return True if result is None else bool(result)

    def update(self, frame_bgr: np.ndarray) -> tuple[float, float, float, float] | None:
        if self._tracker is None:
            return None
        ok, box = self._tracker.update(frame_bgr)
        if not ok:
            return None
        x, y, width, height = [float(value) for value in box]
        result = (x, y, x + width, y + height)
        return result if _bbox_valid(result) else None

    def reset(self) -> None:
        self._tracker = None


def create_local_backend(preference: Sequence[str] = ("csrt", "klt")) -> LocalBoxBackend:
    """Create the first actually available backend and report it through ``name``."""

    for choice in preference:
        normalized = choice.lower()
        if normalized == "csrt" and CSRTBoxBackend.available():
            return CSRTBoxBackend()
        if normalized == "klt" and cv2 is not None:
            return KLTBoxBackend()
    raise RuntimeError(f"no requested OpenCV focus backend is available: {tuple(preference)}")


class FocusTracker:
    def __init__(
        self,
        config: FocusTrackerConfig | None = None,
        *,
        local_backend: LocalBoxBackend | None = None,
    ) -> None:
        self.config = config or FocusTrackerConfig()
        self.local_backend = local_backend
        self.reset()

    def reset(self) -> None:
        if getattr(self, "local_backend", None) is not None:
            self.local_backend.reset()
        self.target: FocusTarget | None = None
        self.seg_id: str | None = None
        self.track_id: int | str | None = None
        self.bbox: tuple[float, float, float, float] | None = None
        self.last_match_frame: int | None = None
        self.last_match_pts: float | None = None
        self.last_update_frame: int | None = None
        self.last_update_pts: float | None = None
        self.missed_frames = 0

    def start(
        self,
        target: FocusTarget,
        detection: Detection,
        *,
        seg_id: str,
        source_frame_index: int,
        source_pts_seconds: float,
        frame_bgr: np.ndarray | None = None,
    ) -> FocusObservation:
        _validate_source(seg_id, source_frame_index, source_pts_seconds)
        if detection.confidence < self.config.minimum_detection_confidence:
            raise ValueError("cannot initialize from low-confidence detection")
        self.reset()
        if target.identity_state == "confirmed":
            if detection.identity_state != "confirmed" or detection.subject_ref != target.subject_ref:
                raise ValueError("confirmed target requires a matching confirmed detection")
        elif detection.identity_state == "conflict":
            raise ValueError("cannot initialize from conflicting identity evidence")
        self.target = target
        self.seg_id = seg_id
        self.track_id = detection.track_id
        self.bbox = detection.bbox_xyxy
        self.last_match_frame = source_frame_index
        self.last_match_pts = source_pts_seconds
        self.last_update_frame = source_frame_index
        self.last_update_pts = source_pts_seconds
        if self.local_backend is not None and frame_bgr is not None:
            self.local_backend.initialize(frame_bgr, self.bbox)
        return self._observation(
            source_frame_index,
            source_pts_seconds,
            health="tracked",
            visible=True,
            confidence=detection.confidence,
            evidence_refs=detection.evidence_refs,
        )

    def _compatible(self, detection: Detection) -> bool:
        assert self.target is not None
        if detection.identity_state == "conflict":
            return False
        if self.target.identity_state == "confirmed":
            return (
                detection.identity_state == "confirmed"
                and detection.subject_ref == self.target.subject_ref
            )
        return detection.track_id == self.track_id

    def _observation(
        self,
        source_frame_index: int,
        source_pts_seconds: float,
        *,
        health: TrackHealth,
        visible: bool,
        confidence: float = 0.0,
        reacquired: bool = False,
        detector_id_switch: bool = False,
        reason_codes: tuple[str, ...] = (),
        evidence_refs: tuple[str, ...] = (),
    ) -> FocusObservation:
        identity_state: IdentityState = "unknown"
        subject_ref: str | None = None
        display_label: str | None = None
        if self.target is not None:
            identity_state = self.target.identity_state
            subject_ref = self.target.subject_ref
            if identity_state == "confirmed":
                display_label = self.target.display_label
        return FocusObservation(
            seg_id=self.seg_id or "unknown",
            source_frame_index=source_frame_index,
            source_pts_seconds=source_pts_seconds,
            subject_ref=subject_ref,
            identity_state=identity_state,
            display_label=display_label,
            track_id=self.track_id,
            bbox_xyxy=self.bbox,
            confidence=confidence,
            health=health,
            visible=visible,
            reacquired=reacquired,
            detector_id_switch=detector_id_switch,
            reason_codes=reason_codes,
            evidence_refs=evidence_refs,
        )

    def update(
        self,
        *,
        seg_id: str,
        source_frame_index: int,
        source_pts_seconds: float,
        detections: Sequence[Detection],
        frame_bgr: np.ndarray | None = None,
    ) -> FocusObservation:
        _validate_source(seg_id, source_frame_index, source_pts_seconds)
        if self.target is None or self.seg_id is None or self.bbox is None:
            return self._observation(
                source_frame_index,
                source_pts_seconds,
                health="uninitialized",
                visible=False,
                reason_codes=("NO_FOCUS_TARGET",),
            )
        if seg_id != self.seg_id:
            previous_target = self.target
            self.reset()
            self.target = previous_target
            self.seg_id = seg_id
            return self._observation(
                source_frame_index,
                source_pts_seconds,
                health="cut_reset",
                visible=False,
                reason_codes=("SEGMENT_CUT_RESET",),
            )
        if (
            self.last_update_frame is not None and source_frame_index <= self.last_update_frame
            or self.last_update_pts is not None and source_pts_seconds <= self.last_update_pts
        ):
            if self.local_backend is not None:
                self.local_backend.reset()
            self.bbox = None
            return self._observation(source_frame_index, source_pts_seconds, health="stale", visible=False, reason_codes=("SOURCE_ORDER_NOT_INCREASING",))
        if self.last_update_pts is not None and source_pts_seconds - self.last_update_pts > self.config.max_stale_seconds:
            if self.local_backend is not None:
                self.local_backend.reset()
            self.bbox = None
            return self._observation(source_frame_index, source_pts_seconds, health="stale", visible=False, reason_codes=("SOURCE_GAP_REQUIRES_REINITIALIZATION",))
        self.last_update_frame = source_frame_index
        self.last_update_pts = source_pts_seconds

        local_bbox = None
        if self.local_backend is not None and frame_bgr is not None:
            local_bbox = self.local_backend.update(frame_bgr)
        reference = local_bbox or self.bbox
        eligible = [
            detection
            for detection in detections
            if detection.confidence >= self.config.minimum_detection_confidence
        ]
        compatible = [detection for detection in eligible if self._compatible(detection)]
        scored = sorted(
            ((bbox_iou(reference, detection.bbox_xyxy), detection) for detection in compatible),
            key=lambda item: item[0],
            reverse=True,
        )
        overlapping_conflicts = [
            detection
            for detection in eligible
            if not self._compatible(detection)
            and bbox_iou(reference, detection.bbox_xyxy) >= self.config.minimum_iou
        ]
        if overlapping_conflicts and not scored:
            self.missed_frames += 1
            return self._observation(
                source_frame_index,
                source_pts_seconds,
                health="identity_conflict",
                visible=False,
                reason_codes=("NEARBY_DETECTION_HAS_INCOMPATIBLE_IDENTITY",),
            )
        if scored and scored[0][0] >= self.config.minimum_iou:
            if (
                len(scored) > 1
                and scored[1][0] >= self.config.minimum_iou
                and scored[0][0] - scored[1][0] < self.config.ambiguity_iou_delta
            ):
                self.missed_frames += 1
                return self._observation(
                    source_frame_index,
                    source_pts_seconds,
                    health="identity_conflict",
                    visible=False,
                    reason_codes=("AMBIGUOUS_COMPATIBLE_DETECTIONS",),
                )
            _, chosen = scored[0]
            previous_track_id = self.track_id
            reacquired = self.missed_frames > 0
            self.track_id = chosen.track_id
            self.bbox = chosen.bbox_xyxy
            self.last_match_frame = source_frame_index
            self.last_match_pts = source_pts_seconds
            self.missed_frames = 0
            if self.local_backend is not None and frame_bgr is not None:
                self.local_backend.initialize(frame_bgr, self.bbox)
            return self._observation(
                source_frame_index,
                source_pts_seconds,
                health="tracked",
                visible=True,
                confidence=chosen.confidence,
                reacquired=reacquired,
                detector_id_switch=previous_track_id != chosen.track_id,
                evidence_refs=chosen.evidence_refs,
            )

        self.missed_frames = source_frame_index - self.last_match_frame if self.last_match_frame is not None else self.missed_frames + 1
        if local_bbox is not None:
            self.bbox = local_bbox
        stale_seconds = (
            float("inf")
            if self.last_match_pts is None
            else source_pts_seconds - self.last_match_pts
        )
        if stale_seconds < 0:
            return self._observation(
                source_frame_index,
                source_pts_seconds,
                health="stale",
                visible=False,
                reason_codes=("SOURCE_PTS_WENT_BACKWARD",),
            )
        if stale_seconds > self.config.max_stale_seconds:
            return self._observation(
                source_frame_index,
                source_pts_seconds,
                health="stale",
                visible=False,
                reason_codes=("DETECTOR_EVIDENCE_STALE",),
            )
        if self.missed_frames <= self.config.max_occluded_frames:
            return self._observation(
                source_frame_index,
                source_pts_seconds,
                health="occluded",
                visible=False,
                reason_codes=("TEMPORARY_OCCLUSION_NO_IDENTITY_REASSIGNMENT",),
            )
        return self._observation(
            source_frame_index,
            source_pts_seconds,
            health="lost",
            visible=False,
            reason_codes=("FOCUS_TRACK_LOST",),
        )
