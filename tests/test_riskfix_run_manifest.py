"""Tests for tools/riskfix/run_manifest.py (RunManifest v1, riskfix #4).

Pure pytest + stdlib + tmp_path; green on Windows / Linux / macOS.
Covers: hash stability across absolute paths (Chinese/space names), change
sensitivity of dataset_version (byte flip / file swap / config / code_sha),
UNVERIFIED blockers without crash, split_guard leakage detection, output
isolation, and CLI build+check roundtrip incl. tamper detection.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

TOOLS_RISKFIX = Path(__file__).resolve().parents[1] / "tools" / "riskfix"
sys.path.insert(0, str(TOOLS_RISKFIX))

import run_manifest as rm  # noqa: E402

PY = sys.executable
SCRIPT = TOOLS_RISKFIX / "run_manifest.py"
CODE_SHA_A = "a" * 40
CODE_SHA_B = "b" * 40


def _make_tree(tmp_path: Path) -> dict[str, Path]:
    """Minimal but realistic training inputs, with Chinese/space path names."""
    frames = tmp_path / "帧 数据" / "frames"
    labels = tmp_path / "标注 快照 v1"
    model = tmp_path / "模型 dir" / "best.pt"
    for d in (frames, labels, model.parent):
        d.mkdir(parents=True, exist_ok=True)
    (frames / "f0001.jpg").write_bytes(b"\xff\xd8" + b"A" * 1024)
    (frames / "f0002.jpg").write_bytes(b"\xff\xd8" + b"B" * 2048)
    (labels / "labels.json").write_text('{"v": 1}', encoding="utf-8")
    model.write_bytes(b"MODEL-BYTES-0001" * 64)
    return {"frames": frames, "labels": labels, "model": model}


def _build(paths: dict[str, Path], config=None, code_sha=CODE_SHA_A, **overrides):
    return rm.build_run_manifest(
        frames_dir=paths["frames"], labels_dir=paths["labels"],
        model_path=paths["model"], config=config if config is not None else {"batch": 16},
        code_sha=code_sha, **overrides)


# --------------------------------------------------------------- hash stability

def test_hash_stability_same_content_different_paths(tmp_path):
    a = tmp_path / "目录 甲" / "帧 组"
    b = tmp_path / "another place" / "X"
    a.mkdir(parents=True)
    b.mkdir(parents=True)
    for name in ("f1.bin", "子 目录/f2.bin"):
        for root in (a, b):
            p = root / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b"payload-" + name.encode() + b"-same")
    ha, hb = rm.compute_stable_hash(a), rm.compute_stable_hash(b)
    assert ha.sha256 == hb.sha256
    assert ha.files == hb.files == 2

    # single-file case: hash depends on content, not on the file name/location
    f1 = a / "f1.bin"
    f2 = b / "名称 含空格 不同的名字.bin"
    f2.write_bytes(f1.read_bytes())
    assert rm.compute_stable_hash(f1).sha256 == rm.compute_stable_hash(f2).sha256

    # different content -> different hash
    f3 = b / "另一个.bin"
    f3.write_bytes(f1.read_bytes() + b"x")
    assert rm.compute_stable_hash(f1).sha256 != rm.compute_stable_hash(f3).sha256


def test_symlinks_skipped_and_counted(tmp_path):
    d = tmp_path / "d"
    d.mkdir()
    (d / "real.txt").write_bytes(b"x" * 32)
    try:
        os.symlink(d / "real.txt", d / "link.txt")
    except OSError:
        pytest.skip("symlink creation not permitted on this platform/session")
    r = rm.compute_stable_hash(d)
    assert r.files == 1
    assert r.symlinks_skipped == 1


# ------------------------------------------------------------ change sensitivity

def test_dataset_version_sensitive_to_single_byte(tmp_path):
    paths = _make_tree(tmp_path)
    m1 = _build(paths)
    frame = paths["frames"] / "f0001.jpg"
    data = bytearray(frame.read_bytes())
    data[10] ^= 0xFF  # flip exactly one byte
    frame.write_bytes(bytes(data))
    m2 = _build(paths)
    assert m1["inputs"]["frames_dir"]["sha256"] != m2["inputs"]["frames_dir"]["sha256"]
    assert m1["dataset_version"] != m2["dataset_version"]
    assert m1["status"] == m2["status"] == "PASS"


def test_dataset_version_sensitive_to_file_swap(tmp_path):
    paths = _make_tree(tmp_path)
    m1 = _build(paths)
    # swap one file for different content under the same name
    (paths["frames"] / "f0002.jpg").write_bytes(b"\xff\xd8" + b"Z" * 999)
    m2 = _build(paths)
    assert m1["dataset_version"] != m2["dataset_version"]
    # adding a brand-new file also changes the version
    (paths["labels"] / "extra.json").write_text("{}", encoding="utf-8")
    m3 = _build(paths)
    assert m2["dataset_version"] != m3["dataset_version"]


def test_dataset_version_sensitive_to_config_and_code_sha(tmp_path):
    paths = _make_tree(tmp_path)
    m1 = _build(paths, config={"batch": 16})
    m_cfg = _build(paths, config={"batch": 32})
    m_code = _build(paths, config={"batch": 16}, code_sha=CODE_SHA_B)
    assert m1["config_sha256"] != m_cfg["config_sha256"]
    assert m1["dataset_version"] != m_cfg["dataset_version"]
    assert m1["code_sha"] != m_code["code_sha"]
    assert m1["dataset_version"] != m_code["dataset_version"]
    # determinism: identical inputs -> identical everything except timestamps
    m_again = _build(paths, config={"batch": 16})
    assert m_again["dataset_version"] == m1["dataset_version"]
    assert m_again["run_id"] == m1["run_id"]


# ------------------------------------------------------------------ UNVERIFIED

def test_missing_input_marks_unverified_blockers_no_crash(tmp_path):
    paths = _make_tree(tmp_path)
    manifest = _build(paths | {"frames": tmp_path / "不 存在的目录"})  # frames missing
    assert manifest["inputs"]["frames_dir"]["sha256"] == rm.UNVERIFIED
    assert manifest["inputs"]["frames_dir"]["kind"] == "missing"
    assert manifest["blockers"], "blockers must be non-empty for missing input"
    assert manifest["status"] == "BLOCKED"  # never PASS semantics
    assert manifest["status"] != "PASS"
    assert len(manifest["dataset_version"]) == 16
    # empty code_sha and missing config are blockers too
    m2 = rm.build_run_manifest(frames_dir=paths["frames"], labels_dir=paths["labels"],
                               model_path=paths["model"], config=None, code_sha="")
    assert m2["status"] == "BLOCKED"
    assert {b["input"] for b in m2["blockers"]} == {"config", "code_sha"}


# ------------------------------------------------------------------ split_guard

def test_split_guard_detects_leakage():
    groups = {
        "game:HOU-DAL-20261010": ["g1f1", "g1f2", "g2f1", "g2f2"],
        "shot:videoA-0007": ["g1f1", "g1f2"],
        "shot:videoA-0008": ["g2f1", "g2f2"],
        "shot:videoB-0001": ["h1f1"],
    }
    # correct: whole game (and therefore both shots) in train
    ok, leakage = rm.split_guard(
        {"train": ["g1f1", "g1f2", "g2f1", "g2f2"], "val": ["h1f1"], "test": []}, groups)
    assert ok is True and leakage == []

    # adjacent-frame leakage: same shot group split across train/val
    ok, leakage = rm.split_guard(
        {"train": ["g1f1"], "val": ["g1f2"], "test": ["g2f1", "g2f2"]}, groups)
    assert ok is False
    kinds = {(item["kind"], item.get("group") or item.get("sample")) for item in leakage}
    assert ("group_leaked_across_splits", "shot:videoA-0007") in kinds
    assert ("group_leaked_across_splits", "game:HOU-DAL-20261010") in kinds
    leaked = next(i for i in leakage if i.get("group") == "shot:videoA-0007")
    assert set(leaked["splits"]) == {"train", "val"}
    assert sorted(leaked["samples"]) == ["g1f1", "g1f2"]

    # direct duplicate assignment is leakage even without any group entry
    ok, leakage = rm.split_guard({"train": ["x"], "val": ["x"]}, {"shot:s": ["x"]})
    assert ok is False and any(i["kind"] == "sample_in_multiple_splits" for i in leakage)

    # empty inputs are fine
    assert rm.split_guard(None, None) == (True, [])


# -------------------------------------------------------------- output_isolation

def test_output_isolation_rejects_nested_and_overlap(tmp_path):
    inputs = tmp_path / "输入 数据"
    inputs.mkdir()
    state = tmp_path / "state"
    state.mkdir()
    manifest = tmp_path / "manifest.json"

    nested_out = inputs / "训练输出"  # output inside an input -> reject
    ok, violations = rm.output_isolation(manifest, [inputs], state, nested_out)
    assert ok is False and any("input" in v for v in violations)

    same_as_state = state  # output == state dir -> reject
    ok, violations = rm.output_isolation(manifest, [inputs], state, same_as_state)
    assert ok is False and any("state" in v for v in violations)

    inside_out = tmp_path / "输出 目录"
    manifest_in_out = inside_out / "manifest.json"  # manifest inside output -> reject
    ok, violations = rm.output_isolation(manifest_in_out, [inputs], state, inside_out)
    assert ok is False and any("manifest" in v for v in violations)

    ok, violations = rm.output_isolation(  # clean, disjoint location
        manifest, [inputs], state, tmp_path / "输出 目录")
    assert ok is True and violations == []


# ------------------------------------------------------------------ CLI roundtrip

def _run_cli(*argv: str) -> subprocess.CompletedProcess:
    return subprocess.run([PY, str(SCRIPT), *argv], capture_output=True)


def test_cli_build_check_roundtrip_and_tamper(tmp_path):
    paths = _make_tree(tmp_path)
    cfg = tmp_path / "训练 配置.json"
    cfg.write_text(json.dumps({"batch": 16, "imgsz": 1280}, ensure_ascii=False),
                   encoding="utf-8")
    manifest_path = tmp_path / "manifest.json"

    proc = _run_cli("build", "--frames", str(paths["frames"]), "--labels",
                    str(paths["labels"]), "--model", str(paths["model"]),
                    "--config", str(cfg), "--code-sha", CODE_SHA_A,
                    "-o", str(manifest_path))
    out = proc.stdout.decode("utf-8", "replace")
    assert proc.returncode == 0, out + proc.stderr.decode("utf-8", "replace")
    assert "status=PASS" in out and "blockers=0" in out
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["schema_version"] == "run_manifest.v1"
    assert manifest["run_id"] and manifest["created_at"].endswith("+00:00")
    assert len(manifest["dataset_version"]) == 16

    proc = _run_cli("check", str(manifest_path))
    out = proc.stdout.decode("utf-8", "replace")
    assert proc.returncode == 0, out
    assert "verdict=PASS" in out

    # tamper 1: forged dataset_version -> mismatch
    forged = dict(manifest, dataset_version="0" * 16)
    manifest_path.write_text(json.dumps(forged, ensure_ascii=False), encoding="utf-8")
    proc = _run_cli("check", str(manifest_path))
    out = proc.stdout.decode("utf-8", "replace")
    assert proc.returncode == 1 and "verdict=MISMATCH" in out and "dataset_version" in out

    # tamper 2: input content changed after build -> hash mismatch
    (paths["frames"] / "f0001.jpg").write_bytes(b"\xff\xd8TAMPERED")
    proc = _run_cli("check", str(manifest_path))
    out = proc.stdout.decode("utf-8", "replace")
    assert proc.returncode == 1 and "verdict=MISMATCH" in out and "frames_dir" in out


def test_cli_build_missing_input_exits_blocked(tmp_path):
    paths = _make_tree(tmp_path)
    cfg = tmp_path / "cfg.json"
    cfg.write_text("{}", encoding="utf-8")
    manifest_path = tmp_path / "m.json"
    proc = _run_cli("build", "--frames", str(tmp_path / "无 此目录"), "--labels",
                    str(paths["labels"]), "--model", str(paths["model"]),
                    "--config", str(cfg), "--code-sha", CODE_SHA_A, "-o", str(manifest_path))
    out = proc.stdout.decode("utf-8", "replace")
    assert proc.returncode == 2  # manifest still written, but never PASS
    assert "status=BLOCKED" in out
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["blockers"] and manifest["status"] == "BLOCKED"
    proc = _run_cli("check", str(manifest_path))
    assert proc.returncode == 2
    assert "verdict=BLOCKED" in proc.stdout.decode("utf-8", "replace")
