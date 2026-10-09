"""Source-frame segment contracts and cut-triggered reset hooks."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import math
from typing import Callable, Iterable, Mapping, Sequence


@dataclass(frozen=True)
class Segment:
    seg_id: str
    start_source_frame_index: int
    end_source_frame_index: int
    start_pts_seconds: float
    end_pts_seconds: float
    local_frame_count: int
    cut_before: bool

    def contains(self, source_frame_index: int) -> bool:
        return self.start_source_frame_index <= source_frame_index <= self.end_source_frame_index

    def local_frame_index(self, source_frame_index: int) -> int:
        if not self.contains(source_frame_index):
            raise ValueError(f"frame {source_frame_index} is outside {self.seg_id}")
        return source_frame_index - self.start_source_frame_index

    def to_dict(self) -> dict:
        return asdict(self)


def build_segments(
    frame_rows: Sequence[Mapping],
    *,
    cut_start_frames: Iterable[int] = (),
    seg_prefix: str = "seg",
) -> list[Segment]:
    """Build gap-free segments while retaining absolute source-frame indices."""

    if not frame_rows:
        raise ValueError("frame_rows cannot be empty")
    if not isinstance(seg_prefix, str) or not seg_prefix:
        raise ValueError("seg_prefix cannot be empty")
    indices = [row["source_frame_index"] for row in frame_rows]
    if any(isinstance(index, bool) or not isinstance(index, int) or index < 0 for index in indices):
        raise ValueError("source frame indices must be nonnegative integers")
    pts = [row["pts_seconds"] for row in frame_rows]
    if any(isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) for value in pts) or any(b <= a for a, b in zip(pts, pts[1:])):
        raise ValueError("source PTS must be finite and strictly increasing")
    if any(b != a + 1 for a, b in zip(indices, indices[1:])):
        raise ValueError("frame_rows must be contiguous and ordered")
    first, last = indices[0], indices[-1]
    raw_cuts = list(cut_start_frames)
    if any(isinstance(value, bool) or not isinstance(value, int) for value in raw_cuts):
        raise ValueError("cut_start_frames must be integer indices")
    cuts = sorted(set(raw_cuts))
    if any(value <= first or value > last for value in cuts):
        raise ValueError("cut_start_frames must start inside the table after its first frame")
    starts = [first, *cuts]
    ends = [value - 1 for value in cuts] + [last]
    by_index = {int(row["source_frame_index"]): row for row in frame_rows}
    segments: list[Segment] = []
    for ordinal, (start, end) in enumerate(zip(starts, ends)):
        segments.append(
            Segment(
                seg_id=f"{seg_prefix}-{ordinal:03d}",
                start_source_frame_index=start,
                end_source_frame_index=end,
                start_pts_seconds=float(by_index[start]["pts_seconds"]),
                end_pts_seconds=float(by_index[end]["pts_seconds"]),
                local_frame_count=end - start + 1,
                cut_before=ordinal > 0,
            )
        )
    return segments


def segment_for_frame(segments: Sequence[Segment], source_frame_index: int) -> Segment:
    matches = [segment for segment in segments if segment.contains(source_frame_index)]
    if len(matches) != 1:
        raise KeyError(f"frame {source_frame_index} maps to {len(matches)} segments")
    return matches[0]


class SegmentResetRegistry:
    """Invoke registered state-reset hooks exactly once on a segment transition."""

    def __init__(self) -> None:
        self._hooks: dict[str, Callable[[str | None, str], None]] = {}
        self._current_seg_id: str | None = None

    @property
    def current_seg_id(self) -> str | None:
        return self._current_seg_id

    def register(self, name: str, hook: Callable[[str | None, str], None]) -> None:
        if not name or name in self._hooks:
            raise ValueError(f"duplicate or empty reset hook name: {name!r}")
        self._hooks[name] = hook

    def enter(self, seg_id: str) -> bool:
        if not seg_id:
            raise ValueError("seg_id cannot be empty")
        if seg_id == self._current_seg_id:
            return False
        previous = self._current_seg_id
        self._current_seg_id = seg_id
        if previous is not None:
            for hook in self._hooks.values():
                hook(previous, seg_id)
        return previous is not None
