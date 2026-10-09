import numpy as np
import pytest

from tools.broadcast_graphics.focus_tracker import Detection, FocusTarget, FocusTracker, FocusTrackerConfig, KLTBoxBackend


def det(subject="hero", track=7, box=(20.0, 20.0, 80.0, 100.0), identity="confirmed"):
    return Detection(box, 0.9, track, subject, identity, ("source:frame",))


def tracker(config=None):
    result = FocusTracker(config)
    result.start(FocusTarget("hero", "confirmed", "#21"), det(), seg_id="s1", source_frame_index=100, source_pts_seconds=10.0)
    return result


def update(value, frame=101, pts=10.033, detections=(), seg="s1"):
    return value.update(seg_id=seg, source_frame_index=frame, source_pts_seconds=pts, detections=detections)


def test_nearest_opponent_never_reassigns_focus_identity():
    t = tracker()
    result = update(t, detections=[det(subject="other", track=8)])
    assert result.health == "identity_conflict"
    assert not result.visible and result.subject_ref == "hero" and result.track_id == 7


def test_reacquire_requires_same_confirmed_subject_and_reports_detector_id_change():
    t = tracker()
    assert update(t).health == "occluded"
    result = update(t, frame=102, pts=10.067, detections=[det(track=19)])
    assert result.visible and result.reacquired and result.detector_id_switch
    assert result.subject_ref == "hero"


def test_ambiguous_compatible_detections_are_hidden():
    result = update(tracker(), detections=[det(track=7), det(track=8)])
    assert result.reason_codes == ("AMBIGUOUS_COMPATIBLE_DETECTIONS",)
    assert not result.visible


def test_anonymous_focus_can_only_continue_same_track_without_display_identity():
    t = FocusTracker()
    t.start(FocusTarget("anonymous-7", "unknown"), det(subject=None, identity="unknown"), seg_id="s1", source_frame_index=100, source_pts_seconds=10.0)
    result = update(t, detections=[det(subject=None, identity="unknown")])
    assert result.visible and result.display_label is None
    assert not update(t, frame=102, pts=10.067, detections=[det(subject=None, track=9, identity="unknown")]).visible


def test_occlusion_limit_counts_source_frames_not_number_of_calls():
    result = update(tracker(FocusTrackerConfig(max_occluded_frames=3)), frame=104, pts=10.133)
    assert result.health == "lost" and not result.visible


@pytest.mark.parametrize("frame,pts", [(100, 10.033), (101, 9.99), (101, 10.0), (120, 10.7)])
def test_stale_or_backward_source_cannot_be_promoted_by_a_matching_detection(frame, pts):
    t = tracker()
    result = update(t, frame=frame, pts=pts, detections=[det()])
    assert result.health == "stale" and not result.visible and result.bbox_xyxy is None


def test_cut_resets_motion_and_requires_explicit_initialization():
    t = tracker()
    result = update(t, seg="s2", detections=[det()])
    assert result.health == "cut_reset" and not result.visible and result.bbox_xyxy is None
    assert update(t, frame=102, pts=10.067, seg="s2", detections=[det()]).health == "uninitialized"


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), "0.9", True])
def test_detector_numeric_contract_rejects_non_json_numbers(bad):
    with pytest.raises(ValueError):
        Detection((20.0, 20.0, 80.0, 100.0), bad, 7)
    with pytest.raises(ValueError):
        Detection((bad, 20.0, 80.0, 100.0), 0.9, 7)
    with pytest.raises(ValueError):
        update(tracker(), pts=bad)


def test_klt_backend_tracks_actual_translated_pixels_and_reset_drops_box():
    pytest.importorskip("cv2")
    import cv2
    frame = np.zeros((140, 160, 3), dtype=np.uint8)
    rng = np.random.default_rng(31)
    frame[30:110, 30:100] = rng.integers(0, 256, (80, 70, 3), dtype=np.uint8)
    moved = cv2.warpAffine(frame, np.float32([[1, 0, 3], [0, 1, 2]]), (160, 140))
    backend = KLTBoxBackend()
    assert backend.initialize(frame, (30.0, 30.0, 100.0, 110.0))
    assert backend.update(moved) == pytest.approx((33, 32, 103, 112), abs=0.3)
    backend.reset()
    assert backend.update(moved) is None
