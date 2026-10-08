"""Independent boundary contracts added from the first mutation campaign."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]


KPTS = [[float(i), float(i + 1), 0.9] for i in range(17)]


def test_asof_window_includes_event_at_exact_two_second_boundary(tmp_path):
    sys.path.insert(0, str(ROOT / "world_model"))
    import state_builder

    tracks = tmp_path / "tracks.jsonl"
    events = tmp_path / "events.json"
    output = tmp_path / "worldstate.jsonl"
    tracks.write_text(json.dumps({
        "t": 10.0,
        "players": [{"id": 7, "kpts17": KPTS}],
    }) + "\n", encoding="utf-8")
    events.write_text(json.dumps({
        "events": [{
            "id": "ev_lower_closed_boundary",
            "type": "cut",
            "t": [8.0],
            "actors": [["role", "side", 7]],
            "conf": 0.9,
        }]
    }), encoding="utf-8")

    state_builder.build(
        tracks_jsonl=tracks,
        events_json=events,
        out_path=output,
        asof_window_s=2.0,
    )
    row = json.loads(output.read_text(encoding="utf-8").strip())
    assert [event["id"] for event in row["events"]] == ["ev_lower_closed_boundary"]


def _state_builder_inputs(tmp_path, frames, events=None):
    tracks = tmp_path / "tracks.jsonl"
    events_path = tmp_path / "events.json"
    output = tmp_path / "worldstate.jsonl"
    tracks.write_text(
        "\n".join(json.dumps(frame) for frame in frames) + "\n",
        encoding="utf-8",
    )
    events_path.write_text(
        json.dumps({"events": events or []}),
        encoding="utf-8",
    )
    return tracks, events_path, output


def test_explicit_paths_require_all_inputs(tmp_path):
    tracks, events, _output = _state_builder_inputs(
        tmp_path,
        [{"t": 10.0, "players": []}],
    )

    sys.path.insert(0, str(ROOT / "world_model"))
    import state_builder

    with pytest.raises(ValueError, match="run_dir"):
        state_builder.build(tracks_jsonl=tracks, events_json=events)


def test_frame_window_includes_both_endpoints(tmp_path):
    tracks, events, output = _state_builder_inputs(
        tmp_path,
        [
            {"t": 9.0, "players": []},
            {"t": 10.0, "players": []},
            {"t": 11.0, "players": []},
        ],
    )

    sys.path.insert(0, str(ROOT / "world_model"))
    import state_builder

    state_builder.build(
        tracks_jsonl=tracks,
        events_json=events,
        out_path=output,
        t0=10.0,
        t1=10.0,
    )
    rows = [json.loads(line) for line in output.read_text(encoding="utf-8").splitlines()]
    assert [row["timestamp"] for row in rows] == [10.0]


def test_track_zero_and_six_keypoints_are_supported(tmp_path):
    six_keypoints = [[float(i + 1), float(i + 2), 0.9] for i in range(6)]
    tracks, events, output = _state_builder_inputs(
        tmp_path,
        [{"t": 10.0, "players": [{"id": 0, "kpts17": six_keypoints}]}],
    )

    sys.path.insert(0, str(ROOT / "world_model"))
    import state_builder

    state_builder.build(tracks_jsonl=tracks, events_json=events, out_path=output)
    players = json.loads(output.read_text(encoding="utf-8"))["players"]
    assert [player["track_id"] for player in players] == [0]
    assert players[0]["pose"]["shoulder_mid"] == {"xy": None, "visible": False}


def test_absent_velocity_has_no_units_and_event_zone_is_preserved(tmp_path):
    tracks, events, output = _state_builder_inputs(
        tmp_path,
        [{"t": 10.0, "players": [{"id": 7, "kpts17": KPTS}]}],
        [{
            "id": "ev_zone",
            "type": "cut",
            "t": [10.0],
            "actors": [["role", "side", 7]],
            "zone": "paint",
            "conf": 0.9,
        }],
    )

    sys.path.insert(0, str(ROOT / "world_model"))
    import state_builder

    state_builder.build(
        tracks_jsonl=tracks,
        events_json=events,
        out_path=output,
        schema="v2",
        run_id="boundary-test",
    )
    row = json.loads(output.read_text(encoding="utf-8"))
    player = row["players"][0]
    assert player["velocity"] is None
    assert player["velocity_unit"] is None
    assert player["speed_unit"] is None
    assert row["events"][0]["zone"] == "paint"


def _request() -> dict:
    return {
        "t0": 10.0,
        "as_of": {"source_t_s": 10.0, "source_frame_index": 1000},
        "action": "pass",
        "geometry": {"holder_xy": [0.0, 0.0]},
        "holder": {"track_id": "H", "team": "HOU", "xy": [0.0, 0.0]},
        "target": {"track_id": "R", "team": "HOU", "xy": [1000.0, 0.0]},
        "defenders": [{"track_id": "D", "team": "DAL", "xy": [1000.0, 1000.0]}],
        "shot_clock_remaining_s": None,
        "missing_reasons": [],
        "evidence_refs": [],
        "notes": [],
        "unclassified": [],
    }


def _window_race():
    sys.path.insert(0, str(ROOT / "counterfactual"))
    import window_race
    return window_race


def _with_intervals(monkeypatch, corridor, receive):
    wr = _window_race()
    values = iter(([0.1, 0.1], [1.0, 1.0], corridor, receive))
    monkeypatch.setattr(wr, "_interval", lambda _observations: next(values))
    config = wr.default_config(grid_n=1)
    return wr.compute_envelope(_request(), config)


def test_guard_band_equality_is_indeterminate_on_both_sides(monkeypatch):
    wr = _window_race()
    guard = wr.GUARD_BAND_S_DEFAULT
    positive_equal = _with_intervals(
        monkeypatch,
        [guard, guard + 0.1],
        [guard + 0.1, guard + 0.2],
    )
    assert positive_equal["verdict"] == "indeterminate"

    negative_equal = _with_intervals(
        monkeypatch,
        [-guard - 0.1, -guard],
        [guard + 0.1, guard + 0.2],
    )
    assert negative_equal["verdict"] == "indeterminate"


def test_verdict_requires_all_open_but_only_one_closed_margin(monkeypatch):
    wr = _window_race()
    guard = wr.GUARD_BAND_S_DEFAULT
    mixed = _with_intervals(
        monkeypatch,
        [guard + 0.1, guard + 0.2],
        [-guard / 2.0, guard + 0.2],
    )
    assert mixed["verdict"] == "indeterminate"

    one_closed = _with_intervals(
        monkeypatch,
        [-guard - 0.2, -guard - 0.1],
        [guard + 0.1, guard + 0.2],
    )
    assert one_closed["verdict"] == "robust_closed"


def test_assumption_spec_rejects_one_missing_dimension(monkeypatch):
    wr = _window_race()
    keys = [key for key in wr.RANGE_KEYS if key != "receiver_move_time_s"]
    params = tuple(wr.ASSUMPTION_SPECS[wr.DEFAULT_SPEC_ID]["scenario_ranges"][key][0]
                   for key in keys)
    monkeypatch.setattr(
        wr,
        "sample_joint_scenarios",
        lambda _spec, _grid_n: (keys, [params]),
    )

    with pytest.raises(ValueError, match="required|\u5fc5\u9700\u7ef4\u5ea6"):
        wr.compute_envelope(_request(), wr.default_config(grid_n=1))


def test_zero_sync_margin_remains_feasible(monkeypatch):
    wr = _window_race()
    params = (0.25, 640.0, 1.9375, 0.125, 0.25, 640.0)
    monkeypatch.setattr(
        wr,
        "sample_joint_scenarios",
        lambda _spec, _grid_n: (list(wr.RANGE_KEYS), [params]),
    )

    envelope = wr.compute_envelope(_request(), wr.default_config(grid_n=1))
    assert envelope["outputs"]["receiver_sync_margin_s"] == [0.0, 0.0]
    assert envelope["scenario_counts"] == {
        "total": 1,
        "feasible": 1,
        "receiver_late": 0,
    }


def test_missing_shot_clock_reason_is_explicit():
    wr = _window_race()
    envelope = wr.compute_envelope(_request(), wr.default_config(grid_n=1))

    assert "budget_margin_s=null:shot_clock_missing" in envelope["missing_reasons"]
    assert "finish_margin_s=null:P0 pass-only(\u51fa\u624b claim \u4e0d\u542f\u7528)" in envelope["missing_reasons"]
    assert not any(reason.endswith("n/a") for reason in envelope["missing_reasons"])
