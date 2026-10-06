# -*- coding: utf-8 -*-
"""no-bypass 守卫测试(T2 卡5 BP-4)——消费者旁路零新增,已知缺口必须登记在案。
跑法: cd 仓库根 && python -m pytest tests/test_no_bypass.py -q"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "world_model"))

from no_bypass_guard import scan, KNOWN_GAPS, CONSUMERS  # noqa: E402


def test_no_new_consumer_bypass():
    """守卫对当前仓库扫描:known_gaps 之外的新违规必须为 0。"""
    _, _, fail = scan()
    assert fail == [], f"新增消费者旁路: {fail}"


def test_known_gaps_all_scannable():
    """每个已知缺口必须在 CONSUMERS 扫描名单里——否则是扫不到的假账。"""
    for gap in KNOWN_GAPS:
        assert gap in CONSUMERS, f"KNOWN_GAPS 条目 {gap} 不在扫描名单"


def test_make_demo_routes_through_sole_builder():
    """make_demo 主链必须经唯一 state_builder(不再旁路产事实)。"""
    src = (ROOT / "tools" / "make_demo.py").read_text(encoding="utf-8")
    assert "world_model/state_builder.py" in src, "make_demo 未接入唯一 builder"


def test_make_demo_facts_only_e2e(tmp_path):
    """E2E:mini run(无视频)经 make_demo --facts-only 全链 → 唯一 builder 产出 worldstate.jsonl,
    且未来事件不挂载(as-of 修复在主链上生效)。"""
    import json
    import subprocess
    import sys as _sys
    kpts = [[float(i), float(i + 1), 0.9] for i in range(17)]
    (tmp_path / "tracks.jsonl").write_text(
        json.dumps({"t": 10.0, "players": [{"id": 7, "kpts17": kpts}]}) + "\n" +
        json.dumps({"t": 10.12, "players": [{"id": 7, "kpts17": [[x + 1, y + 1, c] for x, y, c in kpts]}]}),
        encoding="utf-8")
    (tmp_path / "events.json").write_text(json.dumps({"events": [
        {"id": "ev_past", "type": "make", "t": [9.5], "actors": [["r", "s", 7]], "conf": 0.9},
        {"id": "ev_future", "type": "shot", "t": [11.5], "actors": [["r", "s", 7]], "conf": 0.9}]},
        ensure_ascii=False), encoding="utf-8")
    r = subprocess.run([_sys.executable, str(ROOT / "tools" / "make_demo.py"),
                        "--run-dir", str(tmp_path), "--facts-only"],
                       capture_output=True, text=True, timeout=120,
                       env={**__import__("os").environ, "PYTHONIOENCODING": "utf-8"})
    assert r.returncode == 0, f"make_demo facts-only 失败: {r.stdout}\n{r.stderr}"
    ws = tmp_path / "worldstate.jsonl"
    assert ws.exists() and ws.stat().st_size > 0, "worldstate.jsonl 未产出"
    rows = [json.loads(l) for l in ws.read_text(encoding="utf-8").splitlines() if l.strip()]
    ids = {e["id"] for e in rows[0]["events"]}
    assert ids == {"ev_past"}, f"主链 as-of 失效(应只含已发生事件): {ids}"
