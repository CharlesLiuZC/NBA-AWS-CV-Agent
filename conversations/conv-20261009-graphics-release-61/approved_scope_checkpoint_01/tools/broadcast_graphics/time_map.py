"""Exact source/presentation/effect timestamp mapping.

Source time can pause or move backwards while presentation and effect time keep
advancing.  All internal boundaries use :class:`fractions.Fraction`; floats are
only emitted at I/O boundaries.
"""

from __future__ import annotations

import bisect
import math
from dataclasses import asdict, dataclass
from fractions import Fraction
from typing import Any, Iterable, Mapping, Sequence


MODES = {"play", "freeze", "rewind", "resume"}
AUDIO_POLICIES = {"source", "silence", "approved_cue"}


def as_fraction(value: Any) -> Fraction:
    if isinstance(value, bool):
        raise ValueError("clock/rate values must not be booleans")
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError("clock/rate values must be finite")
    if isinstance(value, Fraction):
        return value
    if isinstance(value, int):
        return Fraction(value, 1)
    if isinstance(value, float):
        return Fraction(str(value))
    if isinstance(value, str):
        value = value.strip()
        return Fraction(value) if "/" in value else Fraction(value)
    raise TypeError(f"cannot convert {type(value).__name__} to Fraction")


@dataclass(frozen=True)
class TimeSegment:
    mode: str
    presentation_start: Fraction
    presentation_end: Fraction
    source_start: Fraction
    source_end: Fraction
    effect_start: Fraction
    effect_end: Fraction
    audio_policy: str
    label: str = ""

    @property
    def duration(self) -> Fraction:
        return self.presentation_end - self.presentation_start

    def _fraction(self, presentation_pts: Fraction) -> Fraction:
        if not self.presentation_start <= presentation_pts <= self.presentation_end:
            raise ValueError("presentation timestamp is outside segment")
        return Fraction(0) if self.duration == 0 else (presentation_pts - self.presentation_start) / self.duration

    def source_at(self, presentation_pts: Fraction) -> Fraction:
        progress = self._fraction(presentation_pts)
        return self.source_start + (self.source_end - self.source_start) * progress

    def effect_at(self, presentation_pts: Fraction) -> Fraction:
        progress = self._fraction(presentation_pts)
        return self.effect_start + (self.effect_end - self.effect_start) * progress

    def to_dict(self) -> dict[str, Any]:
        result = asdict(self)
        for key, value in list(result.items()):
            if isinstance(value, Fraction):
                result[key] = {"fraction": f"{value.numerator}/{value.denominator}", "seconds": float(value)}
        result["duration_seconds"] = float(self.duration)
        return result


@dataclass(frozen=True)
class FrameMapEntry:
    output_frame_index: int
    presentation_pts_seconds: float
    effect_pts_seconds: float
    requested_source_pts_seconds: float
    source_pts_seconds: float
    source_frame_index: int
    mode: str
    audio_policy: str


class TimeMap:
    def __init__(self, segments: Sequence[TimeSegment]):
        self.segments = tuple(segments)
        self._validate()

    def _validate(self) -> None:
        if not self.segments:
            raise ValueError("TimeMap requires at least one segment")
        for index, segment in enumerate(self.segments):
            if segment.mode not in MODES:
                raise ValueError(f"unsupported TimeMap mode: {segment.mode}")
            if segment.duration <= 0:
                raise ValueError("presentation segment duration must be positive")
            if min(segment.presentation_start, segment.source_start, segment.source_end, segment.effect_start) < 0:
                raise ValueError("source, presentation, and effect timestamps must be non-negative")
            if segment.effect_end < segment.effect_start:
                raise ValueError("effect time must not move backwards")
            if segment.audio_policy not in AUDIO_POLICIES:
                raise ValueError(f"unsupported audio policy: {segment.audio_policy}")
            if segment.mode in {"freeze", "rewind"} and segment.audio_policy == "source":
                raise ValueError(f"{segment.mode} cannot advance source audio")
            if segment.mode == "freeze" and segment.source_start != segment.source_end:
                raise ValueError("freeze must repeat one source PTS")
            if segment.mode in {"play", "resume"} and segment.source_end <= segment.source_start:
                raise ValueError("play/resume source time must move forward at a positive rate")
            if segment.mode == "rewind" and segment.source_end >= segment.source_start:
                raise ValueError("rewind source time must move backwards at a positive rate")
            if index:
                previous = self.segments[index - 1]
                if segment.presentation_start != previous.presentation_end:
                    raise ValueError("presentation segments must be contiguous")
                if segment.effect_start != previous.effect_end:
                    raise ValueError("effect segments must be contiguous")
                if segment.mode == "resume" and segment.source_start != previous.source_end:
                    raise ValueError("resume must start at the immediately preceding source PTS")

    @property
    def duration(self) -> Fraction:
        return self.segments[-1].presentation_end - self.segments[0].presentation_start

    def segment_at(self, presentation_pts: Fraction | float | str) -> TimeSegment:
        pts = as_fraction(presentation_pts)
        for index, segment in enumerate(self.segments):
            if segment.presentation_start <= pts < segment.presentation_end:
                return segment
            if index == len(self.segments) - 1 and pts == segment.presentation_end:
                return segment
        raise ValueError("presentation PTS is outside TimeMap")

    def map_pts(self, presentation_pts: Fraction | float | str) -> tuple[Fraction, Fraction, TimeSegment]:
        pts = as_fraction(presentation_pts)
        segment = self.segment_at(pts)
        return segment.source_at(pts), segment.effect_at(pts), segment

    def frame_schedule(
        self,
        source_frame_pts_seconds: Iterable[float],
        output_fps: Fraction | float | str,
    ) -> list[FrameMapEntry]:
        pts_values = [as_fraction(value) for value in source_frame_pts_seconds]
        if not pts_values:
            raise ValueError("source frame PTS list is empty")
        if pts_values[0] < 0:
            raise ValueError("source frame PTS must be non-negative")
        if any(right <= left for left, right in zip(pts_values, pts_values[1:])):
            raise ValueError("source frame PTS must be strictly increasing")
        fps = as_fraction(output_fps)
        if fps <= 0:
            raise ValueError("output_fps must be positive")
        start = self.segments[0].presentation_start
        frame_count = int(self.duration * fps)
        if frame_count <= 0:
            raise ValueError("TimeMap is shorter than one output frame")
        result: list[FrameMapEntry] = []
        for output_index in range(frame_count):
            presentation = start + Fraction(output_index, 1) / fps
            requested, effect, segment = self.map_pts(presentation)
            if requested < pts_values[0] or requested > pts_values[-1]:
                raise ValueError("requested source PTS is outside decoded source timestamps")
            insertion = bisect.bisect_left(pts_values, requested)
            candidates = [max(0, insertion - 1), min(len(pts_values) - 1, insertion)]
            selected = min(candidates, key=lambda index: (abs(pts_values[index] - requested), index))
            result.append(
                FrameMapEntry(
                    output_frame_index=output_index,
                    presentation_pts_seconds=float(presentation),
                    effect_pts_seconds=float(effect),
                    requested_source_pts_seconds=float(requested),
                    source_pts_seconds=float(pts_values[selected]),
                    source_frame_index=selected,
                    mode=segment.mode,
                    audio_policy=segment.audio_policy,
                )
            )
        return result

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": "broadcast_graphics_time_map/v1",
            "duration_seconds": float(self.duration),
            "segments": [segment.to_dict() for segment in self.segments],
        }


def build_time_map(operations: Sequence[Mapping[str, Any]], *, presentation_start: Any = 0, effect_start: Any = 0) -> TimeMap:
    """Build an explicit piecewise map from auditable operation dictionaries."""
    presentation_cursor = as_fraction(presentation_start)
    effect_cursor = as_fraction(effect_start)
    if presentation_cursor < 0 or effect_cursor < 0:
        raise ValueError("presentation_start and effect_start must be non-negative")
    segments: list[TimeSegment] = []
    for index, operation in enumerate(operations):
        mode = str(operation.get("mode", "")).lower()
        if mode not in MODES:
            raise ValueError(f"operation {index} has unsupported mode {mode!r}")
        duration = as_fraction(operation["duration_seconds"])
        if duration <= 0:
            raise ValueError("operation duration_seconds must be positive")
        source_start = as_fraction(operation["source_start_seconds"])
        if source_start < 0:
            raise ValueError("operation source_start_seconds must be non-negative")
        if "source_end_seconds" in operation:
            source_end = as_fraction(operation["source_end_seconds"])
        elif mode == "freeze":
            source_end = source_start
        elif mode == "rewind":
            source_end = source_start - duration
        else:
            source_end = source_start + duration
        effect_rate = as_fraction(operation.get("effect_rate", 1))
        if effect_rate <= 0:
            raise ValueError("operation effect_rate must be positive")
        audio_policy = str(operation.get("audio_policy", "silence" if mode in {"freeze", "rewind"} else "source"))
        if audio_policy not in AUDIO_POLICIES:
            raise ValueError(f"unsupported audio policy: {audio_policy}")
        if mode == "freeze" and audio_policy == "source":
            raise ValueError("freeze cannot advance source audio; choose silence or approved_cue")
        segment = TimeSegment(
            mode=mode,
            presentation_start=presentation_cursor,
            presentation_end=presentation_cursor + duration,
            source_start=source_start,
            source_end=source_end,
            effect_start=effect_cursor,
            effect_end=effect_cursor + duration * effect_rate,
            audio_policy=audio_policy,
            label=str(operation.get("label", "")),
        )
        segments.append(segment)
        presentation_cursor = segment.presentation_end
        effect_cursor = segment.effect_end
    return TimeMap(segments)

