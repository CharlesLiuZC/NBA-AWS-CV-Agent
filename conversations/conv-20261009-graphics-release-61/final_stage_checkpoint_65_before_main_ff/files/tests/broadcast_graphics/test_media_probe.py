from fractions import Fraction
import json
import os
from pathlib import Path
import shutil
import pytest

from tools.broadcast_graphics.media.probe import MediaProbeError, _frame_rows, probe_media
from tools.broadcast_graphics.prepare_golden_inputs import GoldenInputError, _extract_frame, _parser, _build_automatic_worldstate, _manual_timestamp_bridge, _manual_observations
from tools.broadcast_graphics.mask.sidecar import sha256_file


ROOT = Path(__file__).resolve().parents[2]
SOURCE = Path(os.environ.get("NBAWS_BROADCAST_LOCAL_MEDIA", ""))


def test_pts_integer_and_rational_timebase_are_preserved_without_fps_rounding():
    rows = _frame_rows([{"pts": 1001, "pts_time": "0.033367"}, {"pts": 2002, "pts_time": "0.066733"}], Fraction(1, 30000))
    assert rows[0]["pts"] == 1001 and rows[0]["pts_seconds"] == float(Fraction(1001, 30000))
    assert rows[1]["source_frame_index"] == 1
    with pytest.raises(MediaProbeError, match="mismatch"):
        _frame_rows([{"pts": 1001, "pts_time": "0.5"}], Fraction(1, 30000))


@pytest.mark.parametrize("bad", ["NaN", "Infinity", True])
def test_nonfinite_ffprobe_seconds_cannot_pass_rational_comparison(bad):
    with pytest.raises(MediaProbeError):
        _frame_rows([{"pts": 1001, "pts_time": bad}], Fraction(1, 30000))


def test_nonmonotonic_source_pts_are_exposed_for_manifest_rejection():
    rows = _frame_rows([{"pts": 10}, {"pts": 10}, {"pts": 9}], Fraction(1, 30))
    assert [row["strictly_monotonic_from_previous"] for row in rows] == [True, False, False]


def test_generic_cli_has_no_hidden_golden_frame_or_filename_defaults():
    args = _parser().parse_args(["--source-video", "different.mov", "--legacy-root", "different_evidence", "--mask-config", "different_mask.json", "--output-root", "different_out", "--run-id", "other", "--revision", "r3", "--seg-id", "s7", "--detector-seg-id", "cut7", "--source-frame-index", "180", "--focus-source-frame-indices", "180", "183", "--withdrawal-source-frame-index", "186", "--window-start", "5", "--window-end", "7", "--cut-start-frames", "160"])
    assert args.source_frame_index == 180 and args.focus_source_frame_indices == [180, 183] and args.withdrawal_source_frame_index == 186


def test_automatic_builder_rejects_wrong_pts_before_any_state_can_be_generated(tmp_path):
    raw = tmp_path / "raw.jsonl"; raw.write_text(json.dumps({"frame": 435, "t": 15.0, "seg_id": "cut0", "players": []}) + "\n")
    with pytest.raises(GoldenInputError, match="timestamp disagrees"):
        _build_automatic_worldstate(raw, tmp_path, run_id="r", detector_seg_id="cut0", frame_rows=[{"source_frame_index": 435, "pts_seconds": 14.5}], width=320, height=240)


def test_real_mov_probe_and_exact_decoder_frame_hash(tmp_path):
    if not SOURCE.is_file() or not shutil.which("ffprobe") or not shutil.which("ffmpeg"):
        pytest.skip("actual local video/ffprobe unavailable")
    bundle = probe_media(SOURCE)
    manifest = bundle["manifest"]; row = bundle["frames"][435]
    assert (manifest["video"]["width"], manifest["video"]["height"]) == (2560, 1440)
    assert manifest["video"]["avg_frame_rate"] == "30/1" and manifest["video"]["codec"] == "hevc"
    assert manifest["audio_streams"][0]["codec"] == "aac"
    assert row["source_frame_index"] == 435 and Fraction(row["pts"]) * Fraction(manifest["video"]["time_base"]) == Fraction(29, 2)
    assert manifest["source_media_sha256"] == sha256_file(SOURCE)
    frame = tmp_path / "frame435.png"
    _extract_frame(SOURCE, frame, 435, ffmpeg_bin="ffmpeg")
    sidecar = json.loads((ROOT / "artifacts/broadcast_graphics_inputs_20261009/manual_corrected/mask_sidecar_frame435.json").read_text(encoding="utf-8"))
    assert sha256_file(frame) == sidecar["source_frame_sha256"]


def test_legacy_round3_time_can_only_bind_to_explicit_frame_probe_proof(tmp_path):
    path = tmp_path / "probe.json"; path.write_text(json.dumps({"schema_version": "nba_media_probe_evidence/v1", "source_media_sha256": "a" * 64, "time_base": "1/30", "frames": [{"source_frame_index": 436, "pts": 436, "pts_seconds": 436 / 30}]}))
    state = {"schema_version": "framestate/v2", "state_ref": {"run_id": "r", "seg_id": 3, "source_frame_index": 436, "source_t_s": 14.533, "pts": None, "builder_version": "state-builder-v0.2"}}
    row = {"source_frame_index": 436, "pts_seconds": 436 / 30}
    kwargs = {"run_id": "r", "seg_id": "3", "media_sha": "a" * 64, "proof_path": path}
    bridge = _manual_timestamp_bridge(state, row, **kwargs)
    assert bridge["original_source_t_s"] == 14.533 and bridge["exact_source_pts_seconds"] == 436 / 30
    for bad in (float("nan"), float("inf"), "14.533", True, 14.532):
        state["state_ref"]["source_t_s"] = bad
        with pytest.raises(GoldenInputError):
            _manual_timestamp_bridge(state, row, **kwargs)
    state["state_ref"]["source_t_s"] = 14.533
    state["state_ref"]["source_frame_index"] = 435
    with pytest.raises(GoldenInputError):
        _manual_timestamp_bridge(state, row, **kwargs)
    state["state_ref"]["source_frame_index"] = 436
    path.write_text("{}")
    with pytest.raises(GoldenInputError, match="proof"):
        _manual_timestamp_bridge(state, row, **kwargs)


def test_existing_manual_bbox_rows_cannot_reuse_another_frame_or_segment(tmp_path):
    path = tmp_path / "tracks.jsonl"
    frames = {436: {"pts_seconds": 436 / 30}}
    for row in ({"frame": 435, "t": 14.5, "seg_id": 3}, {"frame": 436, "t": 14.5, "seg_id": 3}, {"frame": 436, "t": 14.533333, "seg_id": 4}):
        path.write_text(json.dumps(row) + "\n")
        with pytest.raises(GoldenInputError):
            _manual_observations(path, [436], frames, "3")
    path.write_text(json.dumps({"frame": 436, "t": 14.533333, "seg_id": 3}) + "\n")
    assert set(_manual_observations(path, [436], frames, "3")) == {436}
