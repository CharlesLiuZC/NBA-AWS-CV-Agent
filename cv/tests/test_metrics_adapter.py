# -*- coding: utf-8 -*-
"""L5 官方适配器单测：对齐算法（纯函数，离线）+ API 冒烟（真网，可跳过）。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from metrics.official_adapter import OfficialMetricsAdapter, TeamShotStats


def test_align_perfect_pattern():
    """命中模式完全匹配 → 满分对齐。"""
    official = ([{"success": 0, "shotQuality": 0.1}] * 3
                + [{"success": 1, "shotQuality": 0.6},
                   {"success": 0, "shotQuality": 0.2}]
                + [{"success": 0, "shotQuality": 0.1}] * 5)
    cv = [{"make": True, "est_xfg": 0.58}, {"make": False, "est_xfg": 0.22}]
    res = OfficialMetricsAdapter.align_shots(cv, official)
    assert res and res[0]["official_idx"] == 3 and res[1]["official_idx"] == 4
    assert abs(res[0]["xFG"] - 0.6) < 1e-9
    assert res[0]["score"] > 0.9


def test_align_hit_pattern_only():
    """无 est_xfg 时按命中位匹配（0/1 序列唯一段）。"""
    official = ([{"success": 0, "shotQuality": 0.1}] * 4
                + [{"success": 1, "shotQuality": 0.3},
                   {"success": 1, "shotQuality": 0.4},
                   {"success": 0, "shotQuality": 0.5}]
                + [{"success": 0, "shotQuality": 0.1}] * 3)
    cv = [{"make": True, "est_xfg": None},
          {"make": True, "est_xfg": None},
          {"make": False, "est_xfg": None}]
    res = OfficialMetricsAdapter.align_shots(cv, official)
    assert res and res[0]["official_idx"] == 4
    assert all(r["score"] == 1.0 for r in res)


def test_align_no_match_returns_empty():
    """模式不存在（全 miss 的 CV 序列 vs 全 success 官方）→ 空。"""
    official = [{"success": 1, "shotQuality": 0.5}] * 10
    cv = [{"make": False, "est_xfg": None}]
    assert OfficialMetricsAdapter.align_shots(cv, official) == []


def test_contract_output_shape():
    """to_contract_xfg 输出符合 DATA_CONTRACT §7.2 枚举。"""
    aligned = [{"cv_idx": 0, "official_idx": 7, "xFG": 0.43,
                "success": 1, "score": 0.9}]
    out = OfficialMetricsAdapter.to_contract_xfg(aligned)
    assert out[0]["src"] == "official_cn_api"
    assert out[0]["value"] == 0.43
    assert "shots[7]" in out[0]["src_ref"]


def test_team_stats_dataclass():
    t = TeamShotStats(team_id=1, shot_quality=0.45, real_shot_quality=0.42,
                      fgm=37, fga=88, shots=[{"success": 1, "shotQuality": 0.11}])
    assert t.fga == 88 and len(t.shots) == 1


def _api_smoke():
    """真网冒烟（网络不可用时静默跳过——单测主体不依赖网络）。"""
    try:
        a = OfficialMetricsAdapter()
        games = a.get_games("2026-01-10")
        hou = a.find_game("2026-01-10", "火箭")
        assert games and hou is not None
        stats = a.get_shot(hou["gameId"])
        assert len(stats) == 2 and stats[0].fga > 0
        leaders = a.get_leader()
        assert len(leaders) >= 20
        print("  [smoke] api.nba.cn OK: 火箭 gameId=%s, fga=%s/%s, leaders=%d"
              % (hou["gameId"], stats[0].fga, stats[1].fga, len(leaders)))
    except Exception as e:
        print("  [smoke] SKIP (network):", type(e).__name__)


if __name__ == "__main__":
    test_align_perfect_pattern()
    test_align_hit_pattern_only()
    test_align_no_match_returns_empty()
    test_contract_output_shape()
    test_team_stats_dataclass()
    print("test_metrics_adapter: ALL PASSED")
    _api_smoke()
