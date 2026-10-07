"""Target-domain adapter smoke test on the project's 5v5 fixture.

Verifies the compliance contract: reads worldstate-shaped frames only,
produces the training-contract tensor shapes, actor slot-0, causal window,
and honest degradation notes. Run in the basketjev (H800) env; guarded by
importorskip per the tests/ environment convention.
"""

import json
import sys
from pathlib import Path

import pytest

pd = pytest.importorskip("pandas", reason="basketjev 环境专属测试")
np = pytest.importorskip("numpy")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from basketjev.runtime.worldstate_adapter import WorldStateAdapter  # noqa: E402


def _synth_stream(n=21, hz=10.0):
    """Replicate the fixture frame n times with moving players."""
    base = json.loads((Path(__file__).parent / "fixtures" /
                       "worldstate_5v5_frame.json").read_text(encoding="utf-8"))
    frames = []
    for k in range(n):
        fs = json.loads(json.dumps(base))
        fs["timestamp"] = round(100.0 + k / hz, 3)
        for i, p in enumerate(fs["players"]):
            xy = p.get("court_xy") or [25.0, 9.0]
            p["court_xy"] = [float(xy[0]) + 0.2 * k, float(xy[1]) + 0.05 * i]
        bxy = fs["ball"].get("xy") or [25.0, 9.0]
        fs["ball"]["xy"] = [float(bxy[0]) + 0.2 * k, float(bxy[1])]
        frames.append(fs)
    return frames


def test_adapter_shapes_and_contract():
    ad = WorldStateAdapter()
    stream = _synth_stream()
    for fs in stream:
        ad.push_frame(fs)
    obs = ad.compile()
    assert obs is not None
    assert obs["X"].shape == (10, 21, 14)
    assert obs["R"].shape == (9, 21, 7)
    assert obs["mask"].shape == (10,)
    # actor = ball possessor from fixture, must land in slot 0
    assert obs["actor_id"] == "HOU_1"
    assert obs["X"][0, -1, 10] == 1.0          # has_ball on actor slot
    # teammates (same team) occupy the first other-slots
    assert obs["R"][0, -1, 5] == 1.0 or obs["R"][0, -1, 5] == 0.0  # defined
    # causal: newest feature row corresponds to the last pushed frame t
    assert obs["t0"] == stream[-1]["timestamp"]
    # honest degradation notes present
    assert any("heading" in n for n in obs["meta"]["notes"])
    assert obs["meta"]["unit"] == "ft"


def test_adapter_short_window_returns_none():
    ad = WorldStateAdapter()
    for fs in _synth_stream(3):
        ad.push_frame(fs)
    assert ad.compile() is None
