"""Probe immutable media identity and the decoder's source-frame PTS table.

The table keeps the container timestamp integer and rational time base.  Callers
must use ``source_frame_index`` from this table; deriving it with ``int(t*fps)``
is deliberately outside this module's contract.
"""

from __future__ import annotations

from fractions import Fraction
import hashlib
import json
import math
from pathlib import Path
import subprocess
from typing import Any, Iterable


class MediaProbeError(ValueError):
    """Raised when ffprobe output cannot establish a safe source identity."""


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(8 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _fraction(text: str, field: str) -> Fraction:
    try:
        value = Fraction(text)
    except (ValueError, ZeroDivisionError) as exc:
        raise MediaProbeError(f"invalid {field}: {text!r}") from exc
    if value <= 0:
        raise MediaProbeError(f"{field} must be positive: {text!r}")
    return value


def _float_or_none(value: Any) -> float | None:
    if value in (None, "", "N/A"):
        return None
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise MediaProbeError("invalid ffprobe numeric value") from exc
    if isinstance(value, bool) or not math.isfinite(result):
        raise MediaProbeError("nonfinite ffprobe numeric value")
    return result


def _int_or_none(value: Any) -> int | None:
    if value in (None, "", "N/A"):
        return None
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        raise MediaProbeError("invalid ffprobe integer value")
    try:
        return int(value)
    except ValueError as exc:
        raise MediaProbeError("invalid ffprobe integer value") from exc


def _run_ffprobe(media_path: Path, ffprobe_bin: str) -> dict[str, Any]:
    metadata_command = [
        ffprobe_bin,
        "-v",
        "error",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        "-show_entries",
        (
            "format=duration,bit_rate,format_name:"
            "stream=index,codec_type,codec_name,width,height,time_base,start_pts,"
            "start_time,duration_ts,duration,avg_frame_rate,r_frame_rate,nb_frames,"
            "sample_rate,channels"
        ),
        str(media_path),
    ]
    frames_command = [
        ffprobe_bin,
        "-v",
        "error",
        "-print_format",
        "json",
        "-select_streams",
        "v:0",
        "-show_frames",
        "-show_entries",
        (
            "frame=stream_index,key_frame,pts,pts_time,best_effort_timestamp,"
            "best_effort_timestamp_time,pkt_dts,pkt_dts_time,pkt_duration,"
            "pkt_duration_time,pict_type"
        ),
        str(media_path),
    ]
    try:
        metadata_result = subprocess.run(
            metadata_command,
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="strict",
            timeout=120,
        )
        frames_result = subprocess.run(
            frames_command,
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="strict",
            timeout=120,
        )
    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        detail = getattr(exc, "stderr", "") or str(exc)
        raise MediaProbeError(f"ffprobe failed for {media_path}: {detail.strip()}") from exc
    try:
        metadata = json.loads(metadata_result.stdout)
        frames = json.loads(frames_result.stdout)
        metadata["frames"] = frames.get("frames") or []
        return metadata
    except json.JSONDecodeError as exc:
        raise MediaProbeError("ffprobe returned invalid JSON") from exc


def _frame_rows(frames: Iterable[dict[str, Any]], time_base: Fraction) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    previous_pts: int | None = None
    for source_frame_index, frame in enumerate(frames):
        pts = _int_or_none(frame.get("pts"))
        if pts is None:
            pts = _int_or_none(frame.get("best_effort_timestamp"))
        if pts is None:
            raise MediaProbeError(f"video frame {source_frame_index} has no PTS")
        pts_seconds = float(Fraction(pts) * time_base)
        reported_seconds = _float_or_none(
            frame.get("pts_time", frame.get("best_effort_timestamp_time"))
        )
        if reported_seconds is not None and abs(reported_seconds - pts_seconds) > 1e-6:
            raise MediaProbeError(
                f"frame {source_frame_index} PTS/time_base mismatch: "
                f"{reported_seconds} vs {pts_seconds}"
            )
        monotonic = previous_pts is None or pts > previous_pts
        rows.append(
            {
                "source_frame_index": source_frame_index,
                "pts": pts,
                "pts_seconds": pts_seconds,
                "pkt_dts": _int_or_none(frame.get("pkt_dts")),
                "pkt_duration": _int_or_none(frame.get("pkt_duration")),
                "pkt_duration_seconds": _float_or_none(frame.get("pkt_duration_time")),
                "key_frame": bool(int(frame.get("key_frame", 0))),
                "pict_type": frame.get("pict_type"),
                "strictly_monotonic_from_previous": monotonic,
            }
        )
        previous_pts = pts
    if not rows:
        raise MediaProbeError("ffprobe returned no video frames")
    return rows


def probe_media(media_path: str | Path, *, ffprobe_bin: str = "ffprobe") -> dict[str, Any]:
    """Return a source manifest plus the exact decoded video-frame PTS table."""

    path = Path(media_path).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(path)
    raw = _run_ffprobe(path, ffprobe_bin)
    streams = raw.get("streams") or []
    videos = [stream for stream in streams if stream.get("codec_type") == "video"]
    audios = [stream for stream in streams if stream.get("codec_type") == "audio"]
    if len(videos) != 1:
        raise MediaProbeError("expected exactly one video stream")
    video = videos[0]
    time_base = _fraction(video.get("time_base", ""), "time_base")
    avg_frame_rate = _fraction(video.get("avg_frame_rate", ""), "avg_frame_rate")
    r_frame_rate = _fraction(video.get("r_frame_rate", ""), "r_frame_rate")
    frame_table = _frame_rows(raw.get("frames") or [], time_base)
    non_monotonic = [
        row["source_frame_index"]
        for row in frame_table
        if not row["strictly_monotonic_from_previous"]
    ]
    if non_monotonic:
        raise MediaProbeError(f"non-monotonic video PTS at frames {non_monotonic[:8]}")
    declared_frames = _int_or_none(video.get("nb_frames"))
    if declared_frames is not None and declared_frames != len(frame_table):
        raise MediaProbeError(
            f"decoded frame count {len(frame_table)} != stream nb_frames {declared_frames}"
        )
    manifest = {
        "schema_version": "nba_source_manifest/v1",
        "source_path": str(path),
        "source_media_sha256": _sha256(path),
        "source_bytes": path.stat().st_size,
        "format": {
            "name": raw.get("format", {}).get("format_name"),
            "duration_seconds": _float_or_none(raw.get("format", {}).get("duration")),
            "bit_rate": _int_or_none(raw.get("format", {}).get("bit_rate")),
        },
        "video": {
            "stream_index": int(video["index"]),
            "codec": video.get("codec_name"),
            "width": int(video["width"]),
            "height": int(video["height"]),
            "time_base": f"{time_base.numerator}/{time_base.denominator}",
            "avg_frame_rate": f"{avg_frame_rate.numerator}/{avg_frame_rate.denominator}",
            "r_frame_rate": f"{r_frame_rate.numerator}/{r_frame_rate.denominator}",
            "start_pts": _int_or_none(video.get("start_pts")),
            "start_time_seconds": _float_or_none(video.get("start_time")),
            "duration_ts": _int_or_none(video.get("duration_ts")),
            "duration_seconds": _float_or_none(video.get("duration")),
            "decoded_frame_count": len(frame_table),
        },
        "audio_streams": [
            {
                "stream_index": int(audio["index"]),
                "codec": audio.get("codec_name"),
                "time_base": audio.get("time_base"),
                "start_pts": _int_or_none(audio.get("start_pts")),
                "start_time_seconds": _float_or_none(audio.get("start_time")),
                "duration_ts": _int_or_none(audio.get("duration_ts")),
                "duration_seconds": _float_or_none(audio.get("duration")),
                "sample_rate_hz": _int_or_none(audio.get("sample_rate")),
                "channels": _int_or_none(audio.get("channels")),
            }
            for audio in audios
        ],
        "pts_validation": {
            "strictly_monotonic": True,
            "non_monotonic_source_frame_indices": [],
            "first_pts": frame_table[0]["pts"],
            "last_pts": frame_table[-1]["pts"],
            "first_pts_seconds": frame_table[0]["pts_seconds"],
            "last_pts_seconds": frame_table[-1]["pts_seconds"],
        },
        "source_frame_table_schema": "nba_source_frame_pts/v1",
    }
    return {"manifest": manifest, "frames": frame_table}


def write_probe_bundle(
    media_path: str | Path,
    output_dir: str | Path,
    *,
    ffprobe_bin: str = "ffprobe",
) -> dict[str, Path]:
    """Write deterministic manifest JSON and frame-table JSONL files."""

    bundle = probe_media(media_path, ffprobe_bin=ffprobe_bin)
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    manifest_path = out / "source_manifest.json"
    frames_path = out / "source_frame_pts.jsonl"
    manifest_path.write_text(
        json.dumps(bundle["manifest"], ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    with frames_path.open("w", encoding="utf-8", newline="\n") as stream:
        for row in bundle["frames"]:
            stream.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
    return {"manifest": manifest_path, "frames": frames_path}
