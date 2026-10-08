"""Edge contracts for the WorldState -> WindowRace -> ClaimGraph fact path."""

from __future__ import annotations

import copy
import json
import math
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "world_model"))

import state_builder as sb  # noqa: E402
from claims import claim_graph as cg  # noqa: E402
from counterfactual import window_race as wr  # noqa: E402


def _kpts(hip_x=10.0):
    points = [[0.0, 0.0, 0.0] for _ in range(17)]
    points[0] = [hip_x, 4.0, 0.9]
    points[5], points[6] = [hip_x - 1.0, 5.0, 0.9], [hip_x + 1.0, 5.0, 0.9]
    points[11], points[12] = [hip_x - 1.0, 10.0, 0.9], [hip_x + 1.0, 10.0, 0.9]
    points[15], points[16] = [hip_x - 1.0, 20.0, 0.9], [hip_x + 1.0, 20.0, 0.9]
    return points


def _write_builder_inputs(tmp_path, rows, events=None):
    tracks = tmp_path / "tracks.jsonl"
    tracks.write_text("\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf-8")
    event_path = tmp_path / "events.json"
    event_path.write_text(json.dumps({"events": events or []}), encoding="utf-8")
    return tracks, event_path


def _read_jsonl(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines()
            if line.strip()]


def test_state_builder_short_hip_input_and_axis_point_are_safe():
    """Twelve keypoints cannot supply index 12; an x=0/y!=0 point is still visible."""
    assert sb.hip_mid({"kpts17": _kpts()[:12]}) is None
    point = sb.pt([[0.0, 7.0, 0.9]], 0)
    assert point.visible is True
    assert point.xy == pytest.approx((0.0, 7.0))
    assert sb.pt([], 0).visible is False


def test_state_builder_v2_isolates_equal_times_across_segments(tmp_path):
    rows = [
        {"frame": 100, "t": 10.0, "seg_id": 0,
         "players": [{"id": 7, "kpts17": _kpts(10.0)}]},
        {"frame": 200, "t": 10.0, "seg_id": 1,
         "players": [{"id": 8, "kpts17": _kpts(100.0)}]},
        {"frame": 101, "t": 10.12, "seg_id": 0,
         "players": [{"id": 7, "kpts17": _kpts(11.0)}]},
        {"frame": 201, "t": 10.12, "seg_id": 1,
         "players": [{"id": 8, "kpts17": _kpts(101.0)}]},
    ]
    tracks, events = _write_builder_inputs(tmp_path, rows)
    out = tmp_path / "worldstate-v2.jsonl"
    sb.build(tracks_jsonl=tracks, events_json=events, out_path=out,
             schema="v2", run_id="run-segment-contract")

    states = _read_jsonl(out)
    assert len(states) == 4
    by_ref = {(row["state_ref"]["seg_id"], row["state_ref"]["source_t_s"]): row
              for row in states}
    assert set(by_ref) == {(0, 10.0), (1, 10.0), (0, 10.12), (1, 10.12)}
    assert [p["track_id"] for p in by_ref[(0, 10.0)]["players"]] == [7]
    assert [p["track_id"] for p in by_ref[(1, 10.0)]["players"]] == [8]
    assert by_ref[(0, 10.12)]["players"][0]["velocity"] == pytest.approx([1 / 0.12, 0.0])
    assert by_ref[(1, 10.12)]["players"][0]["velocity"] == pytest.approx([1 / 0.12, 0.0])


def test_state_builder_v1_rejects_unrepresentable_cross_segment_collision(tmp_path):
    rows = [
        {"frame": 100, "t": 10.0, "seg_id": 0,
         "players": [{"id": 7, "kpts17": _kpts()}]},
        {"frame": 200, "t": 10.0, "seg_id": 1,
         "players": [{"id": 8, "kpts17": _kpts()}]},
    ]
    tracks, events = _write_builder_inputs(tmp_path, rows)
    with pytest.raises(ValueError, match="schema='v2'"):
        sb.build(tracks_jsonl=tracks, events_json=events,
                 out_path=tmp_path / "worldstate-v1.jsonl", schema="v1")


@pytest.mark.parametrize(
    "kwargs, message",
    [
        ({"asof_window_s": -0.01}, "asof_window_s"),
        ({"t0": math.nan}, "t0/t1"),
        ({"t0": 3.0, "t1": 2.0}, "t0"),
    ],
)
def test_state_builder_rejects_invalid_time_bounds(tmp_path, kwargs, message):
    tracks, events = _write_builder_inputs(tmp_path, [])
    with pytest.raises(ValueError, match=message):
        sb.build(tracks_jsonl=tracks, events_json=events,
                 out_path=tmp_path / "worldstate.jsonl", **kwargs)


def test_state_builder_run_directory_uses_metadata_team_map_and_bounds(tmp_path):
    run_dir = tmp_path / "run-from-directory"
    run_dir.mkdir()
    rows = [
        {"frame": 10, "t": 1.0, "seg_id": 4,
         "players": [{"id": 7, "kpts17": _kpts(8.0)}]},
        {"frame": 20, "t": 2.0, "seg_id": 4,
         "players": [{"id": -1, "kpts17": _kpts()},
                     {"id": 7, "kpts17": _kpts(10.0)}]},
        {"frame": 30, "t": 3.0, "seg_id": 4,
         "players": [{"id": 7, "kpts17": _kpts(12.0)}]},
    ]
    (run_dir / "tracks.jsonl").write_text(
        "\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf-8")
    (run_dir / "events.json").write_text(json.dumps({
        "events": [{"id": "turnover-1", "type": "turnover", "t": [1.5],
                    "actors": [], "conf": 0.8}],
    }), encoding="utf-8")
    (run_dir / "team_map.json").write_text(json.dumps({
        "tracks": {"7": {"team": "HOU"}},
    }), encoding="utf-8")
    (run_dir / "meta.json").write_text(
        json.dumps({"run_id": "run-from-meta"}), encoding="utf-8")

    output = sb.build(run_dir, t0=2.0, t1=2.0, schema="v2")

    states = _read_jsonl(output)
    assert len(states) == 1
    assert states[0]["state_ref"]["run_id"] == "run-from-meta"
    assert states[0]["state_ref"]["source_frame_index"] == 20
    assert states[0]["phase_hint"] == "game_transition"
    assert [(p["track_id"], p["team"]) for p in states[0]["players"]] == [(7, "HOU")]


@pytest.mark.parametrize(
    "rows, message",
    [
        ([{"frame": 1, "t": 1.0, "seg_id": [], "players": []}], "seg_id"),
        ([{"frame": 1, "t": 1.0, "seg_id": 2, "players": []},
          {"frame": 2, "t": 1.0, "seg_id": 2, "players": []}], "元数据"),
    ],
)
def test_state_builder_rejects_unstable_or_conflicting_frame_keys(tmp_path, rows, message):
    tracks, events = _write_builder_inputs(tmp_path, rows)
    with pytest.raises(ValueError, match=message):
        sb.build(tracks_jsonl=tracks, events_json=events,
                 out_path=tmp_path / "worldstate.jsonl", schema="v2")


def _player(player_id, team, px, court=None):
    x, y = px
    return {
        "player_id": player_id,
        "team": team,
        "court_xy": court,
        "pose": {
            "ankle_l": {"xy": [x - 1.0, y], "visible": True},
            "ankle_r": {"xy": [x + 1.0, y], "visible": True},
        },
    }


def _frame(*, timestamp=2.0, confidence=0.9, shot_clock=None, state_ref=None):
    frame = {
        "frame_id": 200,
        "timestamp": timestamp,
        "ball": {"possessor": "HOU_1", "confidence": confidence},
        "game": {"shot_clock": shot_clock},
        "players": [
            _player("HOU_1", "HOU", (100.0, 100.0)),
            _player("HOU_2", "HOU", (700.0, 100.0)),
            _player("DAL_1", "DAL", (500.0, 460.0)),
        ],
    }
    if state_ref is not None:
        frame["state_ref"] = state_ref
    return frame


def test_window_race_never_selects_epsilon_future_frame():
    past = _frame(timestamp=1.9)
    future = _frame(timestamp=2.0 + 5e-10)
    assert wr.frame_at_or_before([future, past], 2.0) is past


def test_window_race_preserves_state_ref_and_rejects_run_mismatch(tmp_path):
    state_ref = {
        "run_id": "run-a",
        "seg_id": 7,
        "source_frame_index": 321,
        "source_t_s": 2.0,
        "pts": 180000,
        "builder_version": "state-builder-v9",
    }
    frame = _frame(state_ref=state_ref)
    request = wr.build_request([frame], 2.0, wr.default_config(), run_id="run-a",
                               worldstate_path=tmp_path / "worldstate.jsonl")
    assert request["as_of"] == state_ref
    assert request["as_of"] is not state_ref

    mismatch = wr.envelope_from_frames([frame], 2.0, wr.default_config(), run_id="run-b")
    assert mismatch["verdict"] == "insufficient"
    assert any(reason.startswith("run_id_mismatch") for reason in mismatch["missing_reasons"])


def test_window_race_requires_segment_selector_for_equal_time_state_refs():
    frames = []
    for segment in (1, 2):
        frame = _frame(state_ref={
            "run_id": "run-a", "seg_id": segment, "source_frame_index": 200 + segment,
            "source_t_s": 2.0, "pts": None, "builder_version": "builder",
        })
        frame["frame_id"] = 200 + segment
        frames.append(frame)

    ambiguous = wr.envelope_from_frames(frames, 2.0, wr.default_config(), run_id="run-a")
    assert ambiguous["verdict"] == "insufficient"
    assert ambiguous["missing_reasons"] == [
        "state_ref_ambiguous_at_t0(multiple frames share nearest source_t; provide seg_id)"
    ]

    selected = wr.build_request(
        frames, 2.0, wr.default_config(), run_id="run-a", seg_id=2)
    assert selected["as_of"]["seg_id"] == 2
    assert selected["prefix_frame_ids"] == [202]


def test_window_race_legacy_frame_id_is_not_source_frame_index():
    request = wr.build_request([_frame()], 2.0, wr.default_config(), run_id="legacy-run")
    assert request["as_of"]["source_frame_index"] is None
    assert "frame_id" in request["as_of"]["note"]


def test_window_race_metric_candidate_selection_never_uses_pixel_feet(monkeypatch):
    metric_spec = copy.deepcopy(wr.ASSUMPTION_SPECS[wr.DEFAULT_SPEC_ID])
    metric_spec.update({
        "spec_id": "metric-contract-v1",
        "unit": "m",
        "geometry_basis": "court_m_contract",
        "catch_zone_radius_m": 0.4,
        "corridor_half_width_m": 0.4,
    })
    metric_spec.pop("catch_zone_radius_px")
    metric_spec.pop("corridor_half_width_px")
    monkeypatch.setitem(wr.ASSUMPTION_SPECS, "metric-contract-v1", metric_spec)
    frame = _frame(state_ref={
        "run_id": "run-m", "seg_id": 3, "source_frame_index": 9,
        "source_t_s": 2.0, "pts": None, "builder_version": "builder",
    })
    frame["players"][0]["court_xy"] = [0.0, 0.0]
    frame["players"][1]["court_xy"] = [3.0, 0.0]
    frame["players"][2]["court_xy"] = [2.0, 1.0]

    request = wr.build_request([frame], 2.0, wr.default_config("metric-contract-v1"),
                               run_id="run-m")
    assert request["geometry"]["holder_xy"] == [0.0, 0.0]
    assert request["target"]["xy"] == [3.0, 0.0]
    assert request["defenders"] == [{"track_id": "DAL_1", "team": "DAL", "xy": [2.0, 1.0]}]
    assert request["notes"][0].endswith("3.0m)")


def test_window_race_invalid_measurements_withdraw_instead_of_propagating_nan():
    assert wr.position_of({"court_xy": [math.nan, 1.0]}, "m") is None
    bad_confidence = wr.envelope_from_frames(
        [_frame(confidence=math.nan)], 2.0, wr.default_config())
    assert bad_confidence["verdict"] == "insufficient"
    assert "possessor_conf_invalid" in bad_confidence["missing_reasons"]

    bad_clock = wr.envelope_from_frames(
        [_frame(shot_clock=-1.0)], 2.0, wr.default_config())
    assert bad_clock["verdict"] == "insufficient"
    assert "shot_clock_invalid" in bad_clock["missing_reasons"]


@pytest.mark.parametrize(
    "args",
    [
        (wr.DEFAULT_SPEC_ID, -0.1, 3),
        (wr.DEFAULT_SPEC_ID, 0.05, 0),
        ("missing-spec", 0.05, 3),
    ],
)
def test_window_race_rejects_invalid_config_bounds(args):
    with pytest.raises(ValueError):
        wr.default_config(*args)


def test_window_race_rejects_reversed_assumption_range():
    spec = copy.deepcopy(wr.ASSUMPTION_SPECS[wr.DEFAULT_SPEC_ID])
    spec["scenario_ranges"]["release_delay_s"] = [0.6, 0.2]
    with pytest.raises(ValueError, match="low<=high"):
        wr.sample_joint_scenarios(spec, 3)


def test_window_race_loads_sorted_frames_and_selects_auditable_switches(tmp_path):
    frames = []
    for timestamp, possessor, confidence in (
        (0.0, "HOU_1", 0.9),
        (0.5, "HOU_2", 0.9),
        (1.0, "HOU_1", 0.9),
        (1.5, "REF_1", 0.9),
        (2.5, "DAL_1", 0.9),
    ):
        frame = _frame(timestamp=timestamp, confidence=confidence)
        frame["ball"]["possessor"] = possessor
        if possessor == "REF_1":
            frame["players"].append(_player("REF_1", "REF", (300.0, 300.0)))
        frames.append(frame)
    worldstate = tmp_path / "worldstate.jsonl"
    worldstate.write_text(
        "\n" + "\n".join(json.dumps(frame) for frame in reversed(frames)) + "\n",
        encoding="utf-8")

    loaded = wr.load_frames(worldstate)
    switches = wr.possession_switch_t0s(loaded, (0.75, 2.0))

    assert [frame["timestamp"] for frame in loaded] == sorted(f["timestamp"] for f in frames)
    assert [(row["t0"], row["holder"], row["eligible"]) for row in switches] == [
        (1.0, "HOU_1", True),
        (1.5, "REF_1", False),
    ]
    ranked = wr.select_episode_t0s([
        {"eligible": True, "holder_prefix_frames": 2, "t0": 2.0},
        {"eligible": False, "holder_prefix_frames": 99, "t0": 0.5},
        {"eligible": True, "holder_prefix_frames": 3, "t0": 3.0},
        {"eligible": True, "holder_prefix_frames": 3, "t0": 1.0},
    ], max_n=2)
    assert [row["t0"] for row in ranked] == [1.0, 3.0]


def test_window_race_request_failures_are_explicit_and_preserve_evidence(tmp_path):
    config = wr.default_config()
    missing_frame = wr.build_request([], 2.0, config)
    assert missing_frame["missing_reasons"][0].startswith("t0_frame_missing")

    stale = wr.build_request([_frame(timestamp=1.0)], 2.0, config)
    assert stale["missing_reasons"][0].startswith("t0_frame_missing")

    invalid_ref_frame = _frame(state_ref="bad-ref")
    invalid_ref = wr.build_request([invalid_ref_frame], 2.0, config)
    assert "state_ref_invalid(expected object)" in invalid_ref["missing_reasons"]

    invalid_time_frame = _frame(state_ref={
        "run_id": "run-a", "seg_id": 1, "source_frame_index": 2,
        "source_t_s": "bad", "pts": None, "builder_version": "builder",
    })
    invalid_time = wr.build_request([invalid_time_frame], 2.0, config, run_id="run-a")
    assert "state_ref_source_t_invalid" in invalid_time["missing_reasons"]

    mismatch_time_frame = _frame(state_ref={
        "run_id": "run-a", "seg_id": 1, "source_frame_index": 2,
        "source_t_s": 1.9, "pts": None, "builder_version": "builder",
    })
    mismatch_time = wr.build_request([mismatch_time_frame], 2.0, config, run_id="run-a")
    assert "state_ref_source_t_mismatch" in mismatch_time["missing_reasons"]

    holder_missing_frame = _frame()
    holder_missing_frame["ball"]["possessor"] = "HOU_99"
    holder_missing = wr.build_request([holder_missing_frame], 2.0, config)
    assert "holder_not_in_frame" in holder_missing["missing_reasons"]

    unit_mismatch_frame = _frame()
    unit_mismatch_frame["players"][0]["court_xy"] = [0.0, 0.0]
    unit_mismatch = wr.build_request([unit_mismatch_frame], 2.0, config)
    assert "assumption_unit_mismatch(geometry=m, spec=px)" in unit_mismatch["missing_reasons"]

    no_target_frame = _frame()
    no_target = wr.build_request([no_target_frame], 2.0, config, target_ref="HOU_99")
    assert "target_not_in_frame(HOU_99)" in no_target["missing_reasons"]

    wrong_team = wr.build_request([_frame()], 2.0, config, target_ref="DAL_1")
    assert "target_team_mismatch(DAL)" in wrong_team["missing_reasons"]

    no_defense_frame = _frame()
    no_defense_frame["players"] = [
        player for player in no_defense_frame["players"] if player["team"] == "HOU"
    ]
    no_defense = wr.build_request([no_defense_frame], 2.0, config)
    assert "defender_set_empty(intercept evidence unavailable)" in no_defense["missing_reasons"]

    zero_corridor_frame = _frame(shot_clock="8.5")
    zero_corridor_frame["players"][1] = _player("HOU_2", "HOU", (100.0, 100.0))
    worldstate_path = tmp_path / "worldstate.jsonl"
    zero_corridor = wr.build_request(
        [zero_corridor_frame], 2.0, config, target_ref="HOU_2",
        worldstate_path=worldstate_path, worldstate_sha="a" * 64)
    assert "corridor_degenerate(length<=catch_zone_diameter)" in zero_corridor["missing_reasons"]
    assert "corridor_length_zero" in zero_corridor["missing_reasons"]
    assert zero_corridor["shot_clock_remaining_s"] == 8.5
    assert zero_corridor["evidence_refs"] == [{
        "type": "worldstate", "path": str(worldstate_path), "t0_frame_id": 200,
        "prefix_frame_ids": [200], "sha256": "a" * 64,
    }]


def test_window_race_all_late_and_mixed_feasibility_are_classified(monkeypatch):
    base = copy.deepcopy(wr.ASSUMPTION_SPECS[wr.DEFAULT_SPEC_ID])
    all_late = copy.deepcopy(base)
    all_late["spec_id"] = "all-late-contract-v1"
    all_late["scenario_ranges"]["receiver_move_time_s"] = [10.0, 10.0]
    monkeypatch.setitem(wr.ASSUMPTION_SPECS, all_late["spec_id"], all_late)
    late_env = wr.envelope_from_frames(
        [_frame(shot_clock=10.0)], 2.0,
        wr.default_config(all_late["spec_id"], grid_n=1))
    assert late_env["verdict"] == "robust_closed"
    assert late_env["scenario_counts"] == {"total": 1, "feasible": 0, "receiver_late": 1}
    assert any(reason.startswith("margins_null:") for reason in late_env["missing_reasons"])

    mixed = copy.deepcopy(base)
    mixed["spec_id"] = "mixed-feasibility-contract-v1"
    mixed["scenario_ranges"]["receiver_move_time_s"] = [0.0, 10.0]
    monkeypatch.setitem(wr.ASSUMPTION_SPECS, mixed["spec_id"], mixed)
    mixed_env = wr.envelope_from_frames(
        [_frame()], 2.0, wr.default_config(mixed["spec_id"], grid_n=2))
    assert mixed_env["verdict"] == "indeterminate"
    assert 0 < mixed_env["scenario_counts"]["feasible"] < mixed_env["scenario_counts"]["total"]
    assert any("mixed_feasibility" in note for note in mixed_env["notes"])


def test_window_race_build_episode_bundle_uses_selected_past_switch(tmp_path, monkeypatch):
    monkeypatch.setattr(wr, "ROOT", tmp_path)
    run_dir = tmp_path / "runs" / "run-episode"
    run_dir.mkdir(parents=True)
    first = _frame(timestamp=0.0)
    first["ball"]["possessor"] = "HOU_1"
    second = _frame(timestamp=0.5)
    second["ball"]["possessor"] = "HOU_2"
    worldstate = run_dir / "worldstate.jsonl"
    worldstate.write_text(
        json.dumps(second) + "\n\n" + json.dumps(first) + "\n", encoding="utf-8")
    manifest_path = tmp_path / "gold" / "manifest.json"
    manifest_path.parent.mkdir()
    manifest_path.write_text(json.dumps({
        "episode_id": "episode-contract",
        "linked_run": {"run_dir": "runs/run-episode"},
        "source_video": {"sha256": "b" * 64},
        "primary_episode": {
            "source_window": [0.0, 1.0],
            "t0_possession_change": 0.5,
            "seg_span": [1, 1],
        },
    }), encoding="utf-8")

    bundle = wr.build_episode_bundle(
        worldstate, manifest_path, wr.default_config(grid_n=1), max_t0=1)

    assert bundle["episode_ref"]["run_id"] == "run-episode"
    assert bundle["t0_selection"]["selected_t0s"] == [0.5]
    assert bundle["summary"]["envelope_count"] == 1
    assert sum(bundle["summary"]["verdict_counts"].values()) == 1
    assert bundle["envelopes"][0]["as_of"]["source_t_s"] == 0.5
    assert bundle["envelopes"][0]["evidence_refs"][0]["sha256"] == bundle["worldstate_source"]["sha256"]


@pytest.mark.parametrize(
    "feasible,total,necessary,expected",
    [
        (0, 9, {"corridor": None}, "robust_closed"),
        (4, 9, {"corridor": [-1.0, 1.0]}, "indeterminate"),
        (9, 9, {"corridor": [-0.3, -0.2]}, "robust_closed"),
        (9, 9, {"corridor": [0.2, 0.3]}, "robust_open"),
        (9, 9, {"corridor": [-0.1, 0.1]}, "indeterminate"),
    ],
)
def test_window_race_verdict_contract(feasible, total, necessary, expected):
    verdict, notes, missing = wr._classify_verdict(feasible, total, necessary, 0.05)
    assert verdict == expected
    if feasible == 0:
        assert notes and missing


def _claim_env(*, env_id="wr-contract", verdict="robust_open", candidate=None,
               reasons=None, evidence=True, frame=200):
    holder, receiver = "track_H", "track_R"
    refs = []
    if evidence:
        refs = [
            {"type": "worldstate", "path": "synthetic/worldstate.jsonl", "sha256": "a" * 64},
            {"type": "defender_set", "track_ids": ["track_D"]},
            {"type": "corridor", "holder": holder, "target": receiver,
             "points": [[0.0, 0.0], [1.0, 1.0]]},
        ]
    return {
        "schema": wr.ENVELOPE_SCHEMA,
        "envelope_id": env_id,
        "as_of": {"run_id": "synthetic", "seg_id": 1, "source_frame_index": frame,
                  "source_t_s": 2.0, "pts": None, "builder_version": "contract"},
        "candidate_id": candidate if candidate is not None else "pass@t0=2.0:track_H->track_R",
        "verdict": verdict,
        "assumption_spec_id": wr.DEFAULT_SPEC_ID,
        "outputs": {"corridor_margin_s": [0.2, 0.4]},
        "best_route_declared": False,
        "missing_reasons": list(reasons or []),
        "evidence_refs": refs,
    }


def test_claim_graph_withholds_unobserved_or_low_confidence_possessor_claims():
    bundle_ref = {"type": "window_race_bundle", "path": "synthetic", "sha256": "b" * 64}
    missing = _claim_env(
        verdict="insufficient", candidate="pass@t0=2.0",
        reasons=["possessor_missing"], evidence=True)
    low = _claim_env(
        env_id="wr-low", verdict="insufficient",
        reasons=["possessor_conf_below_min(conf=0.2 < 0.5)"], evidence=True, frame=201)
    no_evidence = _claim_env(env_id="wr-no-evidence", evidence=False, frame=202)

    for envelope in (missing, low, no_evidence):
        claims = cg.claims_from_envelope(envelope, bundle_ref)
        assert not any(c["text_template_id"] == "tpl.obs.possessor.v1" for c in claims)
        assert not any(c["kind"] == "scenario" for c in claims)
        unknowns = [c for c in claims if c["text_template_id"] == "tpl.obs.unknown.v1"]
        assert unknowns and all(c["display_policy"] == "hide" for c in unknowns)
        assert all("None 在 T0" not in phrase for c in claims
                   for phrase in c.get("allowed_phrases", []))


def test_claim_graph_rejects_duplicate_claim_ids_before_ablation_maps_overwrite():
    bundle = {
        "schema": wr.BUNDLE_SCHEMA,
        "episode_ref": {"episode_id": "synthetic-duplicate"},
        "worldstate_source": {},
        "envelopes": [
            _claim_env(env_id="wr-a", frame=200),
            _claim_env(env_id="wr-b", frame=200),
        ],
    }
    with pytest.raises(ValueError, match="claim_id"):
        cg.build_graph(bundle, source_ref={"path": "synthetic", "sha256": "c" * 64})


def test_claim_graph_keeps_multiple_unknown_reasons_unique_and_hidden():
    envelope = _claim_env(
        verdict="insufficient",
        reasons=["run_id_mismatch(request=a, state_ref=b)", "shot_clock_invalid"],
        evidence=True,
    )
    graph = cg.build_graph(
        {"schema": wr.BUNDLE_SCHEMA, "envelopes": [envelope]},
        source_ref={"path": "synthetic", "sha256": "d" * 64},
    )
    unknowns = [c for c in graph["claims"] if c["text_template_id"] == "tpl.obs.unknown.v1"]
    assert len(unknowns) == 2
    assert len({c["claim_id"] for c in unknowns}) == 2
    assert all(c["display_policy"] == "hide" for c in unknowns)


def test_claim_graph_requires_both_observed_dependencies_for_scenario():
    bundle_ref = {"type": "window_race_bundle", "path": "synthetic", "sha256": "e" * 64}
    missing_defense = _claim_env(env_id="wr-no-defense")
    missing_defense["evidence_refs"] = [
        ref for ref in missing_defense["evidence_refs"] if ref["type"] == "worldstate"
    ]
    claims = cg.claims_from_envelope(missing_defense, bundle_ref)
    assert any(c["text_template_id"] == "tpl.obs.possessor.v1" for c in claims)
    assert not any(c["kind"] == "scenario" for c in claims)
    assert any((c.get("detail") or {}).get("missing_reason") == "defender_evidence_missing"
               for c in claims)

    missing_holder = _claim_env(env_id="wr-no-holder", candidate="pass@t0=2.0")
    holder_claims = cg.claims_from_envelope(missing_holder, bundle_ref)
    assert not any(c["text_template_id"] == "tpl.obs.possessor.v1" for c in holder_claims)
    assert any((c.get("detail") or {}).get("missing_reason") == "possessor_missing"
               for c in holder_claims)

    unsupported = _claim_env(env_id="wr-unsupported", verdict="unsupported_action")
    unsupported_claims = cg.claims_from_envelope(unsupported, bundle_ref)
    assert {c["kind"] for c in unsupported_claims} == {"observed"}


def test_claim_graph_default_source_and_cut_preserve_prior_geometry():
    empty = cg.build_graph({"schema": wr.BUNDLE_SCHEMA, "envelopes": []})
    assert empty["claims"] == []
    assert empty["source_bundle"]["path"]

    early = _claim_env(env_id="wr-early", frame=100)
    early["as_of"]["source_t_s"] = 1.0
    late = _claim_env(env_id="wr-late", frame=300)
    late["as_of"]["source_t_s"] = 3.0
    graph = cg.build_graph(
        {"schema": wr.BUNDLE_SCHEMA, "envelopes": [early, late]},
        source_ref={"path": "synthetic", "sha256": "f" * 64},
    )

    cut_graph, cut_entry = cg.run_ablation(
        graph, {"type": "geometry_invalidation", "cut_at_s": 2.0})
    scenarios = {c["source_envelope_id"]: c for c in cut_graph["claims"]
                 if c["kind"] == "scenario"}
    assert scenarios["wr-early"]["status"] == "active"
    assert scenarios["wr-late"]["status"] == "withdrawn"
    assert cut_entry["result"] == "PASS"

    corridor_graph, corridor_entry = cg.run_ablation(
        graph, {"type": "corridor_evidence_removal"})
    assert corridor_entry["result"] == "PASS"
    assert any(c["status"] == "withdrawn" for c in corridor_graph["claims"])


def test_claim_graph_ablation_guards_reject_or_preserve_uncertain_dependencies():
    graph = cg.build_graph(
        {"schema": wr.BUNDLE_SCHEMA, "envelopes": [_claim_env(env_id="wr-guards")]},
        source_ref={"path": "synthetic", "sha256": "1" * 64},
    )
    with pytest.raises(ValueError, match="mask_track_ids"):
        cg.withdraw(graph, {"type": "identity_masking", "mask_track_ids": []})

    unmatched = cg.withdraw(graph, {
        "type": "assumption_perturbation",
        "spec_id": "different-spec",
        "scenario_ranges": {},
    })
    assert cg.canonical_json(unmatched) == cg.canonical_json(graph)

    ambiguous = copy.deepcopy(graph)
    ambiguous["claims"].append({
        "claim_id": "claim-official-without-join",
        "kind": "official",
        "status": "active",
        "display_policy": "show",
        "evidence_refs": [],
    })
    withdrawn = cg.withdraw(ambiguous, {
        "type": "official_join_ambiguity",
        "packet_ids": ["pkt-a", "pkt-b"],
        "join_key": "occ-ambiguous",
    })
    official = next(c for c in withdrawn["claims"]
                    if c["claim_id"] == "claim-official-without-join")
    assert official["status"] == "withdrawn"
    assert withdrawn["official_layer"]["state"] == "quarantined"
    assert withdrawn["quarantine"][0]["related_claim_ids"] == [official["claim_id"]]
