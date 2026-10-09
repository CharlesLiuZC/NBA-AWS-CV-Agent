"""PTS-aware local MP4 export for the native broadcast compositor."""

from __future__ import annotations

import hashlib
import json
import math
import subprocess
from collections import OrderedDict
from dataclasses import asdict, dataclass
from fractions import Fraction
from pathlib import Path
from typing import Any, Callable, Mapping

import cv2
import numpy as np

from .compositor import render_frame
from .contracts import validate_graphics_spec
from .time_map import FrameMapEntry, TimeMap, as_fraction


@dataclass(frozen=True)
class MediaProbe:
    path: str
    source_sha256: str
    width: int
    height: int
    average_frame_rate: str
    duration_seconds: float
    video_codec: str
    audio_codec: str | None
    audio_sample_rate: int | None


def _run(args: list[str], *, stdin: bytes | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(args, input=stdin, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False, timeout=120)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def probe_media(path: str | Path) -> MediaProbe:
    source = Path(path).resolve()
    if not source.is_file():
        raise FileNotFoundError(source)
    result = _run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(source)])
    if result.returncode:
        raise RuntimeError(result.stderr.decode("utf-8", errors="replace"))
    payload = json.loads(result.stdout.decode("utf-8"))
    video = next(stream for stream in payload["streams"] if stream.get("codec_type") == "video")
    audio = next((stream for stream in payload["streams"] if stream.get("codec_type") == "audio"), None)
    duration = float(video.get("duration") or payload.get("format", {}).get("duration") or 0.0)
    return MediaProbe(
        path=str(source),
        source_sha256=_sha256_file(source),
        width=int(video["width"]),
        height=int(video["height"]),
        average_frame_rate=str(video.get("avg_frame_rate") or video.get("r_frame_rate") or "0/1"),
        duration_seconds=duration,
        video_codec=str(video.get("codec_name", "unknown")),
        audio_codec=None if audio is None else str(audio.get("codec_name", "unknown")),
        audio_sample_rate=None if audio is None else int(audio.get("sample_rate") or 0),
    )


def probe_frame_pts(path: str | Path) -> list[float]:
    source = Path(path).resolve()
    result = _run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_frames",
            "-show_entries",
            "frame=best_effort_timestamp_time,pkt_pts_time",
            "-of",
            "json",
            str(source),
        ]
    )
    if result.returncode:
        raise RuntimeError(result.stderr.decode("utf-8", errors="replace"))
    frames = json.loads(result.stdout.decode("utf-8")).get("frames", [])
    values: list[float] = []
    for frame in frames:
        raw = frame.get("best_effort_timestamp_time", frame.get("pkt_pts_time"))
        if raw is None:
            continue
        value = float(raw)
        if not math.isfinite(value) or value < 0 or (values and value <= values[-1]):
            raise ValueError("decoded video frame timestamps must be finite, non-negative and strictly increasing")
        values.append(value)
    if not values:
        raise ValueError("ffprobe returned no video frame timestamps")
    return values


class _FrameReader:
    def __init__(self, path: str | Path):
        self.capture = cv2.VideoCapture(str(Path(path).resolve()))
        if not self.capture.isOpened():
            raise RuntimeError(f"cannot open source video: {path}")
        self.index = -1
        self.frame: np.ndarray | None = None

    def read(self, index: int) -> np.ndarray:
        index = int(index)
        if index == self.index and self.frame is not None:
            return self.frame.copy()
        if index != self.index + 1:
            self.capture.set(cv2.CAP_PROP_POS_FRAMES, index)
        ok, frame = self.capture.read()
        if not ok or frame is None:
            raise RuntimeError(f"failed to decode source frame {index}")
        self.index = index
        self.frame = frame
        return frame.copy()

    def close(self) -> None:
        self.capture.release()


def _atempo_chain(rate: float) -> str:
    if rate <= 0 or not math.isfinite(rate):
        raise ValueError("audio tempo must be positive and finite")
    pieces: list[float] = []
    while rate > 2.0:
        pieces.append(2.0)
        rate /= 2.0
    while rate < 0.5:
        pieces.append(0.5)
        rate /= 0.5
    pieces.append(rate)
    return ",".join(f"atempo={value:.12g}" for value in pieces)


def export_audio_timeline(source_path: str | Path, time_map: TimeMap, output_path: str | Path) -> dict:
    """Render source audio for play/resume and explicit silence elsewhere."""
    output = Path(output_path).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    filters: list[str] = []
    labels: list[str] = []
    audit: list[dict] = []
    for index, segment in enumerate(time_map.segments):
        label = f"a{index}"
        duration = float(segment.duration)
        if segment.audio_policy == "source":
            if segment.mode not in {"play", "resume"}:
                raise ValueError("source audio is only valid for play/resume")
            source_start = float(segment.source_start)
            source_end = float(segment.source_end)
            source_duration = source_end - source_start
            if source_duration <= 0:
                raise ValueError("source-audio segment must advance source time")
            tempo = source_duration / duration
            filters.append(
                f"[0:a:0]atrim=start={source_start:.12g}:end={source_end:.12g},"
                f"asetpts=PTS-STARTPTS,{_atempo_chain(tempo)},"
                f"atrim=duration={duration:.12g},aresample=48000[{label}]"
            )
            audit.append({"mode": segment.mode, "policy": "source", "source_range_seconds": [source_start, source_end], "duration_seconds": duration})
        elif segment.audio_policy == "silence":
            filters.append(f"anullsrc=r=48000:cl=stereo,atrim=duration={duration:.12g},asetpts=PTS-STARTPTS[{label}]")
            audit.append({"mode": segment.mode, "policy": "silence", "duration_seconds": duration})
        else:
            raise ValueError("approved_cue requires an explicitly supplied reviewed cue and is not implicit")
        labels.append(f"[{label}]")
    filters.append(f"{''.join(labels)}concat=n={len(labels)}:v=0:a=1[aout]")
    result = _run(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-i",
            str(Path(source_path).resolve()),
            "-filter_complex",
            ";".join(filters),
            "-map",
            "[aout]",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            str(output),
        ]
    )
    if result.returncode:
        raise RuntimeError(result.stderr.decode("utf-8", errors="replace"))
    return {"path": str(output), "sha256": _sha256_file(output), "segments": audit, "tts_status": "NOT_AVAILABLE"}


def _pcm_sample(path: Path, start: float, duration: float, *, rate: float = 1.0) -> np.ndarray:
    filters = [f"atrim=start={start:.12g}:end={start + duration * rate:.12g}", "asetpts=PTS-STARTPTS"]
    if abs(rate - 1.0) > 1e-12:
        filters.append(_atempo_chain(rate))
    filters.extend(["aresample=48000", f"atrim=duration={duration:.12g}"])
    decoded = _run(["ffmpeg", "-v", "error", "-i", str(path), "-map", "0:a:0", "-af", ",".join(filters),
                    "-ac", "1", "-ar", "48000", "-f", "f32le", "-"])
    if decoded.returncode:
        raise RuntimeError(decoded.stderr.decode("utf-8", errors="replace"))
    samples = np.frombuffer(decoded.stdout, dtype="<f4").copy()
    if not samples.size or not np.isfinite(samples).all():
        raise ValueError("actual exported audio sample is empty or non-finite")
    return samples


def audit_exported_audio(source_path: Path, output_path: Path, time_map: TimeMap, output_fps: Fraction) -> dict:
    """Decode actual output PCM and check freeze silence and source resume.

    AAC boundaries are excluded by sampling at least 80ms inside each segment.
    Source segments use waveform correlation and measured sample lag; duration
    equality alone cannot pass this check.
    """
    rows: list[dict] = []
    for segment in time_map.segments:
        segment_duration = float(segment.duration)
        margin = min(0.12, segment_duration / 4)
        duration = min(0.4, segment_duration - 2 * margin)
        relative = margin
        start = float(segment.presentation_start) + relative
        actual = _pcm_sample(output_path, start, duration)
        peak = float(np.max(np.abs(actual)))
        row = {"mode": segment.mode, "policy": segment.audio_policy,
               "sample_presentation_range_seconds": [start, start + duration], "sample_count": int(actual.size),
               "sample_rate_hz": 48000, "actual_pcm_sha256": hashlib.sha256(actual.tobytes()).hexdigest(),
               "actual_peak": peak, "actual_rms": float(np.sqrt(np.mean(actual.astype(np.float64) ** 2)))}
        if segment.audio_policy == "silence":
            row["status"] = "PASS" if peak <= 0.001 else "FAIL"
            row["criterion"] = "actual PCM peak <= 0.001 inside silent segment"
        elif segment.audio_policy == "source":
            rate = float((segment.source_end - segment.source_start) / segment.duration)
            source_start = float(segment.source_start) + relative * rate
            expected = _pcm_sample(source_path, source_start, duration, rate=rate)
            count = min(actual.size, expected.size)
            a = actual[:count].astype(np.float64)
            b = expected[:count].astype(np.float64)
            a -= np.mean(a)
            b -= np.mean(b)
            energy = float(np.linalg.norm(a) * np.linalg.norm(b))
            row["sample_source_range_seconds"] = [source_start, source_start + duration * rate]
            row["expected_pcm_sha256"] = hashlib.sha256(expected.tobytes()).hexdigest()
            if energy < 1e-8:
                row.update({"status": "UNVERIFIED", "reason": "source_sample_has_insufficient_audio_energy"})
            else:
                nfft = 1 << ((2 * count - 1).bit_length())
                correlation = np.fft.irfft(np.fft.rfft(a, nfft) * np.conj(np.fft.rfft(b, nfft)), nfft)
                max_lag = min(9600, count // 2)
                lags = np.arange(-max_lag, max_lag + 1)
                values = correlation[lags % nfft] / energy
                best = int(np.argmax(values))
                lag = int(lags[best])
                corr = float(values[best])
                row.update({"normalized_correlation": corr, "measured_lag_samples": lag,
                            "measured_lag_seconds": lag / 48000.0,
                            "status": "PASS" if corr >= 0.90 and abs(lag) / 48000.0 <= 1 / float(output_fps) else "FAIL",
                            "criterion": "correlation >=0.90 and actual sample lag <= one output frame"})
        else:
            row.update({"status": "UNVERIFIED", "reason": "approved cue audio is not implemented"})
        rows.append(row)
    statuses = {row["status"] for row in rows}
    status = "FAIL" if "FAIL" in statuses else ("UNVERIFIED" if "UNVERIFIED" in statuses else "PASS")
    return {"status": status, "method": "actual_output_pcm_waveform_and_silence_samples", "segments": rows}


def write_spec_svg(graphics_spec: Mapping[str, Any], path: str | Path) -> Path:
    """Write an inspectable geometry sidecar; the PNG remains authoritative."""
    output = Path(path).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    frame = graphics_spec["frame"]
    width, height = int(frame["width_px"]), int(frame["height_px"])
    rows = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<g fill="none" stroke="#ff3344" stroke-width="4" opacity="0.85">',
    ]
    for layer in graphics_spec.get("layers", []):
        geometry = layer.get("resolved_geometry", {})
        kind = layer.get("kind")
        points = geometry.get("ground_polygon_px") or geometry.get("polygon_px") or geometry.get("points_px")
        if points:
            values = " ".join(f"{float(x):.2f},{float(y):.2f}" for x, y in points)
            element = "polygon" if kind in {"halo", "zone_stripes"} else "polyline"
            rows.append(f'<{element} points="{values}" data-layer-id="{layer.get("layer_id")}"/>')
        if kind == "follow_label":
            x, y = geometry["anchor_px"]
            text = str(geometry.get("text", "")).replace("&", "&amp;").replace("<", "&lt;")
            rows.append(f'<text x="{x}" y="{y}" fill="#fff" stroke="none" font-size="24">{text}</text>')
    rows.extend(["</g>", "</svg>"])
    output.write_text("\n".join(rows), encoding="utf-8")
    return output


def export_clip(
    source_path: str | Path,
    output_path: str | Path,
    time_map: TimeMap,
    spec_provider: Callable[[FrameMapEntry], Mapping[str, Any] | None],
    *,
    mask_binding_provider: Callable[[FrameMapEntry], Mapping[str, Any] | None] | None = None,
    native_backend: Any | None = None,
    native_session_id: str | None = None,
    output_fps: Fraction | float | str = Fraction(30, 1),
    ledger_path: str | Path | None = None,
    crf: int = 18,
) -> dict:
    """Export a rendered clip using ffprobe frame PTS rather than CFR guesses."""
    source = Path(source_path).resolve()
    output = Path(output_path).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    probe = probe_media(source)
    pts = probe_frame_pts(source)
    fps = as_fraction(output_fps)
    if fps <= 0 or fps > 60:
        raise ValueError("output_fps must be positive and <= 60")
    if time_map.segments[0].presentation_start != 0 or float(time_map.duration) > 120:
        raise ValueError("export TimeMap must start at zero and last at most 120 seconds")
    if isinstance(crf, bool) or not isinstance(crf, int) or not 0 <= crf <= 51:
        raise ValueError("crf must be an integer from 0 through 51")
    schedule = time_map.frame_schedule(pts, fps)
    if len(schedule) > 7200:
        raise ValueError("export schedule exceeds 7200 frames")
    selected = []
    for entry in schedule:
        spec = spec_provider(entry)
        binding = mask_binding_provider(entry) if mask_binding_provider is not None else None
        if spec is not None:
            validate_graphics_spec(spec)
            frame = spec["frame"]
            if spec["source_ref"]["source_sha256"] != probe.source_sha256:
                raise ValueError("GraphicsSpec source SHA-256 does not bind export media")
            if (int(frame["width_px"]), int(frame["height_px"])) != (probe.width, probe.height):
                raise ValueError("GraphicsSpec dimensions do not bind export media")
            if int(frame["source_frame_index"]) != entry.source_frame_index or abs(float(frame["source_pts_seconds"]) - entry.source_pts_seconds) > 1e-6:
                raise ValueError("GraphicsSpec frame/PTS does not match TimeMap selection")
            if spec["timeline"]["presentation_mode"] != entry.mode:
                raise ValueError("GraphicsSpec presentation mode does not match TimeMap selection")
            if float(spec["timeline"]["presentation_pts_seconds"]) > entry.presentation_pts_seconds + 1e-6:
                raise ValueError("GraphicsSpec reveal onset is later than the selected presentation frame")
        elif binding is not None:
            raise ValueError("mask binding cannot appear without a compiled spec")
        selected.append((entry, spec, binding))
    video_only = output.with_name(f"{output.stem}.video_only{output.suffix}")
    audio_only = output.with_name(f"{output.stem}.timeline_audio.m4a")
    ledger_output = Path(ledger_path).resolve() if ledger_path else output.with_suffix(".ledger.jsonl")

    command = [
        "ffmpeg",
        "-y",
        "-v",
        "error",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "bgr24",
        "-s",
        f"{probe.width}x{probe.height}",
        "-r",
        f"{fps.numerator}/{fps.denominator}",
        "-i",
        "-",
        "-an",
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        str(int(crf)),
        "-pix_fmt",
        "yuv420p",
        str(video_only),
    ]
    encoder = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    reader = _FrameReader(source)
    rendered_count = 0
    clean_count = 0
    cache: OrderedDict[str, tuple[np.ndarray, dict, dict | None, dict | None]] = OrderedDict()
    withheld_reason_counts: dict[str, int] = {}
    ledger_output.parent.mkdir(parents=True, exist_ok=True)
    try:
        assert encoder.stdin is not None
        with ledger_output.open("w", encoding="utf-8") as ledger_handle:
            for entry, spec, binding in selected:
                frame = reader.read(entry.source_frame_index)
                if spec is None:
                    rendered = frame
                    frame_ledger = {
                        "schema_version": "broadcast_graphics_render_ledger/v2",
                        "renderer": "native_opencv",
                        "mode": "cleanplate",
                        "source_pts_seconds": entry.source_pts_seconds,
                        "publication_status": "LOCAL_VALIDATION",
                        "output_sha256": hashlib.sha256(frame.tobytes()).hexdigest(),
                    }
                    clean_count += 1
                else:
                    cache_key = spec["hashes"]["graphics_spec_sha256"]
                    if cache_key in cache:
                        rendered, frame_ledger, mask_audit, source_audit = cache[cache_key]
                    else:
                        masks = None
                        mask_audit = None
                        source_audit = None
                        if binding is not None:
                            if native_backend is None or native_session_id is None:
                                raise ValueError("mask export requires the active NativeBackend session")
                            frame, source_audit = native_backend.verify_source_artifact(native_session_id, spec, binding["source_frame_path"])
                            masks, mask_audit = native_backend.load_approved_masks(
                                native_session_id,
                                spec,
                                binding["manifest_path"],
                                artifact_root=binding["artifact_root"],
                                source_frame_path=binding["source_frame_path"],
                            )
                        rendered, frame_ledger = render_frame(frame, spec, masks)
                        cache[cache_key] = (rendered, frame_ledger, mask_audit, source_audit)
                        if len(cache) > 8:
                            cache.popitem(last=False)
                    for withheld in frame_ledger["withheld_layers"]:
                        reason = withheld["reason"]
                        withheld_reason_counts[reason] = withheld_reason_counts.get(reason, 0) + 1
                    rendered_count += 1
                row = {"time_map": asdict(entry), "render": frame_ledger,
                       "mask_manifest": None if spec is None else mask_audit,
                       "source_frame_artifact": None if spec is None else source_audit}
                ledger_handle.write(json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n")
                encoder.stdin.write(np.ascontiguousarray(rendered).tobytes())
        encoder.stdin.close()
        stderr = encoder.stderr.read() if encoder.stderr is not None else b""
        return_code = encoder.wait()
        if return_code:
            raise RuntimeError(stderr.decode("utf-8", errors="replace"))
    finally:
        reader.close()
        if encoder.poll() is None:
            if encoder.stdin is not None and not encoder.stdin.closed:
                encoder.stdin.close()
            try:
                encoder.wait(timeout=10)
            except subprocess.TimeoutExpired:
                encoder.kill()
                encoder.wait(timeout=10)

    audio_report = export_audio_timeline(source, time_map, audio_only)
    mux = _run(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-i",
            str(video_only),
            "-i",
            str(audio_only),
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-c:v",
            "copy",
            "-c:a",
            "copy",
            "-t",
            f"{float(time_map.duration):.12g}",
            str(output),
        ]
    )
    if mux.returncode:
        raise RuntimeError(mux.stderr.decode("utf-8", errors="replace"))
    final_probe = probe_media(output)
    output_pts = probe_frame_pts(output)
    expected_duration = len(schedule) / float(fps)
    if len(output_pts) != len(schedule) or abs(final_probe.duration_seconds - expected_duration) > 1 / float(fps) + 1e-6:
        raise ValueError("actual exported video frame count/duration differs from the TimeMap")
    for index, actual_pts in enumerate(output_pts):
        if abs(actual_pts - index / float(fps)) > 1e-5:
            raise ValueError("actual exported video PTS drift exceeds 10 microseconds")
    audio_qa = audit_exported_audio(source, output, time_map, fps)
    qa_path = output.with_suffix(".qa.json")
    qa_path.write_text(json.dumps({"output_sha256": _sha256_file(output), "audio_qa": audio_qa,
                                  "actual_video_frame_count": len(output_pts), "expected_video_frame_count": len(schedule),
                                  "actual_video_duration_seconds": final_probe.duration_seconds},
                                 ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    if audio_qa["status"] == "FAIL":
        raise ValueError(f"actual exported audio failed silence/source waveform alignment QA; evidence: {qa_path}")
    return {
        "schema_version": "broadcast_graphics_export_report/v1",
        "publication_status": "LOCAL_VALIDATION",
        "source": asdict(probe),
        "output": asdict(final_probe),
        "output_sha256": _sha256_file(output),
        "video_only_path": str(video_only),
        "audio": audio_report,
        "audio_qa": audio_qa,
        "qa_path": str(qa_path),
        "ledger_path": str(ledger_output),
        "ledger_sha256": _sha256_file(ledger_output),
        "frame_count": len(schedule),
        "rendered_frame_count": rendered_count,
        "cleanplate_frame_count": clean_count,
        "withheld_reason_counts": withheld_reason_counts,
        "video_qa": {"status": "PASS", "decoded_frame_count": len(output_pts), "pts_monotonic": True,
                     "max_pts_error_seconds": max(abs(value - index / float(fps)) for index, value in enumerate(output_pts))},
        "time_map": time_map.to_dict(),
    }

