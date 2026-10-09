import pytest
from tools.broadcast_graphics.media.segmenter import SegmentResetRegistry, build_segments, segment_for_frame


def rows():
    return [{"source_frame_index": i, "pts_seconds": i / 30} for i in range(240, 250)]


def test_cut_partition_retains_absolute_index_and_resets_local_index():
    segments = build_segments(rows(), cut_start_frames=[245])
    assert [(s.start_source_frame_index, s.end_source_frame_index) for s in segments] == [(240, 244), (245, 249)]
    assert segment_for_frame(segments, 245).local_frame_index(245) == 0
    assert segments[1].cut_before and not segments[0].cut_before
    with pytest.raises(KeyError):
        segment_for_frame(segments, 250)


def test_reset_hooks_run_once_per_actual_transition_for_each_stateful_consumer():
    registry = SegmentResetRegistry(); called = []
    for name in ("focus", "homography", "mask"):
        registry.register(name, lambda old, new, name=name: called.append((name, old, new)))
    assert not registry.enter("s0") and not registry.enter("s0")
    assert registry.enter("s1") and not registry.enter("s1")
    assert called == [(name, "s0", "s1") for name in ("focus", "homography", "mask")]


@pytest.mark.parametrize("cut", [True, "245", 240, 250])
def test_invalid_cuts_fail_closed(cut):
    with pytest.raises(ValueError):
        build_segments(rows(), cut_start_frames=[cut])


def test_non_monotonic_or_non_numeric_pts_are_rejected():
    for bad in (float("nan"), float("inf"), True, "8.1", 7.0):
        value = rows(); value[1]["pts_seconds"] = bad
        with pytest.raises(ValueError):
            build_segments(value)
