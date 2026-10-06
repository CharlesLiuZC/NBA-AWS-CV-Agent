# -*- coding: utf-8 -*-
"""t0_manifest 单元测试:生成→校验 MATCH;篡改→MISMATCH(T0 验收"重跑可定位同一输入")
跑法: 仓库根 && Python312 -m pytest tests/test_t0_manifest.py -q"""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import t0_manifest  # noqa: E402


def _write(path, data=b"demo"):
    path.write_bytes(data)
    return path


@pytest.fixture()
def env(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    video = _write(tmp_path / "src.mp4", b"FAKEVIDEO" * 1000)
    rd = tmp_path / "run1"
    rd.mkdir()
    _write(rd / "tracks.jsonl", b'{"t":1}\n{"t":2}\n')
    _write(rd / "meta.json", b"{}")
    return tmp_path, video, rd


def test_generate_then_verify_match(env, capsys):
    tmp, video, rd = env
    m = t0_manifest.build_manifest(video, rd)
    m["source_media"]["resolved_path"] = str(video.resolve())
    mp = rd / "run_manifest.json"
    mp.write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")
    assert t0_manifest.verify_manifest(mp) == 0
    out = capsys.readouterr().out
    assert "MATCH" in out and "FAIL" not in out


def test_verify_detects_source_tamper(env, tmp_path):
    tmp, video, rd = env
    m = t0_manifest.build_manifest(video, rd)
    m["source_media"]["resolved_path"] = str(video.resolve())
    mp = rd / "run_manifest.json"
    mp.write_text(json.dumps(m), encoding="utf-8")
    _write(video, b"TAMPERED" * 1000)  # 源被改
    assert t0_manifest.verify_manifest(mp) == 1


def test_verify_detects_artifact_tamper(env):
    tmp, video, rd = env
    m = t0_manifest.build_manifest(video, rd)
    m["source_media"]["resolved_path"] = str(video.resolve())
    mp = rd / "run_manifest.json"
    mp.write_text(json.dumps(m), encoding="utf-8")
    _write(rd / "tracks.jsonl", b'{"t":3}\n')  # 产物被改
    assert t0_manifest.verify_manifest(mp) == 1


def test_relative_run_dir_resolve(env):
    """生成用相对 run_dir(CWD 语义),verify 双解析必须能定位"""
    tmp, video, rd = env
    m = t0_manifest.build_manifest(video, "run1")
    m["source_media"]["resolved_path"] = str(video.resolve())
    mp = rd / "run_manifest.json"
    mp.write_text(json.dumps(m), encoding="utf-8")
    assert t0_manifest.verify_manifest(mp) == 0


def test_lines_counted_for_jsonl(env):
    tmp, video, rd = env
    m = t0_manifest.build_manifest(video, rd)
    assert m["linked_run"]["artifacts"]["tracks.jsonl"]["lines"] == 2
    assert "lines" not in m["linked_run"]["artifacts"]["meta.json"]
