"""BasketJEV pipeline unit tests (synthetic game; CPU-fast).

Covers: sample shapes, causal window bound, visibility masking effect on
model output, future-isolation invariance (T0+eps rows must not change X).
Run: python -m pytest tests/test_basketjev_pipeline.py -q

环境约定(commit 0f6a023e8 事故修复):本测试为 basketjev 训练线环境(H800 venv,
pandas 可用)而写。共享 tests/ 目录同时服务本地 Python312 基线与 CI runner——
环境专属依赖必须走 importorskip 守卫:缺失环境跳过,而不是收集期 ImportError。
"""

import sys
from pathlib import Path

import numpy as np
import pytest

pd = pytest.importorskip(
    "pandas", reason="basketjev 环境专属测试:本环境无 pandas(H800 训练线 venv 有)")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from basketjev.data.canonicalize import canonicalize_game
from basketjev.data.decision_samples import (build_decision_samples,
                                             causal_integrity_check)
from basketjev.data.labels import detect_events
from basketjev.data.sportvu import CANONICAL_COLUMNS, parse_game_json  # noqa


def make_synthetic_raw(n_moments: int = 1200, seed: int = 0) -> pd.DataFrame:
    """Mimic a parsed SportVU long table at 25Hz: 10 players + ball."""
    rng = np.random.default_rng(seed)
    home_team, away_team = 1610612737, 1610612738
    rows = []
    t_grid = np.arange(n_moments) / 25.0
    ball_x = 70 + 6 * np.sin(t_grid * 1.2)
    ball_y = 25 + 4 * np.cos(t_grid * 0.9)
    ball_z = 2 + 1.5 * np.abs(np.sin(t_grid * 3))
    players = []
    for k in range(10):
        team = home_team if k < 5 else away_team
        pid = 200000 + k
        cx = 88 - k * 2.2 + rng.normal(0, 0.3, n_moments)
        cy = 25 + (k - 4.5) * 3 + rng.normal(0, 0.3, n_moments)
        players.append((team, pid, np.clip(cx, 1, 93), np.clip(cy, 1, 49)))
    for m in range(n_moments):
        for team, pid, xs, ys in players:
            rows.append((
                "TESTGAME", 1, m, t_grid[m], 720 - t_grid[m],
                max(0.0, 24 - t_grid[m] % 24), 1000 + m,
                int(pid), int(team), int(team == home_team),
                float(xs[m]), float(ys[m]),
                float(ball_x[m]), float(ball_y[m]), float(ball_z[m])))
    return pd.DataFrame(rows, columns=CANONICAL_COLUMNS)


@pytest.fixture(scope="module")
def canonical():
    return canonicalize_game(make_synthetic_raw())


def test_canonical_columns(canonical):
    for c in ("vx", "vy", "speed", "has_ball", "rim_dist", "attack_x_flip"):
        assert c in canonical.columns
    assert (canonical["speed"] >= 0).all()
    assert canonical["has_ball"].isin([0, 1]).all()


def test_decision_samples_shapes(canonical):
    b = build_decision_samples(canonical, mode="decision",
                               hold_per_game=5, rng=np.random.default_rng(1))
    if b is None:  # synthetic motion may yield no events; run pretrain mode
        b = build_decision_samples(canonical, mode="pretrain")
    assert b is not None and len(b.meta) > 0
    assert b.X.shape[1:] == (10, 21, 14)
    assert b.R.shape[1:] == (9, 21, 7)
    assert b.y_traj.shape[1:] == (10, 10, 2)
    assert b.vis.shape[1] == 9


def test_future_isolation(canonical):
    """Mutating rows strictly after T0 must not change any feature tensor."""
    b = build_decision_samples(canonical, mode="pretrain")
    assert b is not None
    t0s = [m["t0"] for m in b.meta]
    g2 = canonical.copy()
    fut = g2[g2["t"] > min(t0s) + 1e-9]
    g2.loc[fut.index, "x"] = 0.0   # poison everything after earliest T0
    b2 = build_decision_samples(g2, mode="pretrain")
    assert b2 is not None
    n = min(len(b.meta), len(b2.meta))
    # samples whose entire future was poisoned must still match on features
    same = []
    for i in range(n):
        if b.meta[i]["t0"] <= min(t0s) + 1e-9:
            same.append(np.allclose(b.X[i], b2.X[i], equal_nan=True))
    assert same and all(same)


def test_model_forward_and_visibility():
    torch = pytest.importorskip(
        "torch", reason="basketjev model test requires the training-line PyTorch runtime"
    )
    from basketjev.model import BasketJEV, BasketJEVConfig
    torch.manual_seed(0)
    B, S, T = 2, 10, 21
    X = torch.randn(B, S, T, 14) * 0.3 + 0.1
    R = torch.randn(B, S - 1, T, 7) * 0.2
    mask = torch.ones(B, S)
    vis = torch.ones(B, S - 1)
    m = BasketJEV(BasketJEVConfig(temporal_layers=2, graph_layers=1))
    out = m(X, R, mask, vis, mask_frac=0.3)
    assert out["action_logits"].shape == (B, 4)
    assert out["target_logits"].shape == (B, 9)
    assert out["traj"].shape == (B, 10, 2)
    assert out["value"].shape == (B,)
    assert out["recon"].shape == (B, S, T, 14)

    # masking visibility must change actor-dependent outputs
    vis0 = torch.zeros(B, S - 1)   # everything invisible
    out0 = m(X, R, mask, vis0)
    assert not torch.allclose(out["action_logits"], out0["action_logits"],
                              atol=1e-4)
    assert m.param_count() > 1e6


def test_causal_check_api(canonical):
    b = build_decision_samples(canonical, mode="pretrain")
    if b is None:
        return
    chk = causal_integrity_check(b, canonical)
    assert chk["label_min_t_gt_feature_max_t"]
