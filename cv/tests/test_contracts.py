# -*- coding: utf-8 -*-
"""帧记录契约单测：JSON 往返、默认徽章、schema 校验。"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
ROOT = Path(__file__).resolve().parents[2]

from rtchain.contracts import FrameRecord, PlayerState, RunMeta


def test_frame_record_json_roundtrip():
    rec = FrameRecord(frame=3, t=0.1, seg_id=0, wall_ms=1.0,
                      players=[PlayerState(id=1, bbox=[1, 2, 3, 4], conf=0.9,
                                           kpts17=[[1, 2, 0.9]] * 17,
                                           state_age_ms=12, stale=False)],
                      queue_dropped=0, cut=False)
    d = json.loads(rec.to_json())
    assert d["frame"] == 3 and d["players"][0]["id"] == 1
    assert {"frame", "t", "seg_id", "wall_ms", "players",
            "queue_dropped", "cut"} <= set(d.keys())


def test_run_meta_defaults():
    m = RunMeta(run_id="r1", video_id="v1", video_path="x")
    assert m.badge == "REHEARSAL"          # 一等徽章默认值
    assert m.online_first_pass is True     # NFR-7
    assert m.schema_version == "0.1"


def test_schema_validation():
    try:
        import jsonschema
    except ImportError:
        return  # 未装 jsonschema 时跳过
    schema = json.loads((ROOT / "schemas" / "frame_record.schema.json")
                        .read_text(encoding="utf-8"))
    rec = FrameRecord(frame=0, t=0.0, seg_id=0, wall_ms=0.0,
                      players=[PlayerState(id=1, bbox=[1, 2, 3, 4], conf=0.9)])
    jsonschema.validate(json.loads(rec.to_json()), schema)


if __name__ == "__main__":
    test_frame_record_json_roundtrip()
    test_run_meta_defaults()
    test_schema_validation()
    print("test_contracts: ALL PASSED")
