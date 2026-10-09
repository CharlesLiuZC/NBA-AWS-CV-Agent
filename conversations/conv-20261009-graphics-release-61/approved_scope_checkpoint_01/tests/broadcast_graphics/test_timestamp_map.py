from fractions import Fraction

import pytest

from tools.broadcast_graphics.time_map import build_time_map


def test_freeze_advances_effect_time_and_resume_uses_same_source_pts() -> None:
    mapping = build_time_map([
        {"mode": "play", "source_start_seconds": 8.0, "duration_seconds": 6.5},
        {"mode": "freeze", "source_start_seconds": 14.5, "duration_seconds": 3.0, "audio_policy": "silence"},
        {"mode": "resume", "source_start_seconds": 14.5, "duration_seconds": 1.2},
    ])
    source_a, effect_a, segment_a = mapping.map_pts(7.0)
    source_b, effect_b, _ = mapping.map_pts(8.5)
    assert segment_a.mode == "freeze"
    assert source_a == source_b == Fraction(29, 2)
    assert effect_b > effect_a
    resume_source, _, resume = mapping.map_pts(9.5)
    assert resume.mode == "resume"
    assert resume_source == Fraction(29, 2)


def test_schedule_handles_an_explicit_source_jump_without_cursor_leak() -> None:
    mapping = build_time_map([
        {"mode": "play", "source_start_seconds": 8, "duration_seconds": 2},
        {"mode": "play", "source_start_seconds": 3, "duration_seconds": 1},
    ])
    schedule = mapping.frame_schedule([float(Fraction(i, 10)) for i in range(121)], 10)
    assert schedule[20].source_pts_seconds == pytest.approx(3.0)


@pytest.mark.parametrize(
    "operation, message",
    [
        ({"mode": "play", "source_start_seconds": 1, "duration_seconds": -1}, "positive"),
        ({"mode": "play", "source_start_seconds": -1, "duration_seconds": 1}, "non-negative"),
        ({"mode": "freeze", "source_start_seconds": 1, "duration_seconds": 1, "audio_policy": "source"}, "cannot advance"),
        ({"mode": "play", "source_start_seconds": 1, "duration_seconds": 1, "effect_rate": 0}, "positive"),
        ({"mode": "play", "source_start_seconds": 1, "duration_seconds": 1, "audio_policy": "invented"}, "unsupported"),
        ({"mode": "play", "source_start_seconds": float("nan"), "duration_seconds": 1}, "finite"),
        ({"mode": "play", "source_start_seconds": 1, "duration_seconds": float("inf")}, "finite"),
        ({"mode": "play", "source_start_seconds": 1, "source_end_seconds": 1, "duration_seconds": 1}, "positive rate"),
        ({"mode": "rewind", "source_start_seconds": 1, "source_end_seconds": 2, "duration_seconds": 1}, "backwards"),
        ({"mode": "play", "source_start_seconds": True, "duration_seconds": 1}, "booleans"),
    ],
)
def test_invalid_time_operations_are_rejected(operation: dict, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        build_time_map([operation])


def test_vfr_source_pts_are_selected_from_actual_timestamps() -> None:
    mapping = build_time_map([{"mode": "play", "source_start_seconds": 0, "duration_seconds": 0.15}])
    schedule = mapping.frame_schedule([0, 0.033, 0.09, 0.143], 20)
    assert [row.source_pts_seconds for row in schedule] == [0, 0.033, 0.09]
    with pytest.raises(ValueError, match="outside decoded"):
        build_time_map([{"mode": "freeze", "source_start_seconds": 1, "duration_seconds": 1}]).frame_schedule([0, 0.09], 20)

