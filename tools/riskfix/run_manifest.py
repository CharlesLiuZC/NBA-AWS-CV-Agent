#!/usr/bin/env python3
"""RunManifest v1 for local batch-training reproducibility (riskfix #4 + adjacent-frame leakage guard).

Motivation (artifacts/quality/riskfix1008-2230/evidence_inventory.md):
  - risk #4 "数据版本化缺失": summary json files carry no label-snapshot hash, so a
    reported metric cannot be tied to the exact dataset that produced it.
  - §四 adjacent-frame leakage: frame-level train/val splits (阿门 "每 10 帧抽 1 入 val")
    inflate metrics; 贾巴里 shot-group isolation is the in-repo correct precedent.

This module is pure standard library, side-effect free at import, and never touches
AWS, network, or product-chain files. Field naming aligns with the AWS-side adapter
contract (aws/optional_services/service_adapter.py + AGENTS.md T0 InputManifest):
``schema_version`` / ``run_id`` / ``config_sha256`` / ``code_sha``.

CLI:
    python run_manifest.py build --frames DIR --labels DIR --model FILE \
        --config cfg.json --code-sha SHA [-o manifest.json] [--video DIR] [--run-id ID]
    python run_manifest.py check manifest.json

Exit codes: 0 = verified PASS; 1 = mismatch / invalid / tampered; 2 = consistent but
blockers (UNVERIFIED inputs) present -> never a PASS semantics.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Iterable, Mapping, Sequence

SCHEMA_VERSION = "run_manifest.v1"
CHUNK_SIZE = 8 * 1024 * 1024  # 8 MB streamed reads
UNVERIFIED = "UNVERIFIED"
_INPUT_ORDER = ("video_dir", "frames_dir", "labels_dir", "model_path")
_REQUIRED_INPUTS = ("frames_dir", "labels_dir", "model_path")


@dataclass(frozen=True)
class StableHash:
    """Result of a stable (path-independent) content hash."""

    sha256: str
    files: int = 0
    total_bytes: int = 0
    symlinks_skipped: int = 0
    kind: str = "file"  # "file" | "dir"

    def __str__(self) -> str:  # pragma: no cover - convenience only
        return self.sha256


def _sha256_file(path: str | os.PathLike[str]) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            chunk = fh.read(CHUNK_SIZE)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _iter_dir_records(root: str) -> tuple[list[tuple[str, int, str]], int]:
    """Walk *root* collecting (posix_relpath, size, sha256); symlinks are skipped+counted."""
    records: list[tuple[str, int, str]] = []
    skipped = 0
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        kept: list[str] = []
        for name in dirnames:
            full = os.path.join(dirpath, name)
            if os.path.islink(full):
                skipped += 1  # never follow / never hash a symlink
            else:
                kept.append(name)
        dirnames[:] = kept
        for name in filenames:
            full = os.path.join(dirpath, name)
            if os.path.islink(full):
                skipped += 1
                continue
            rel = os.path.relpath(full, root).replace(os.sep, "/")
            records.append((rel, os.path.getsize(full), _sha256_file(full)))
    records.sort(key=lambda t: t[0])  # stable POSIX relative-path ordering
    return records, skipped


def compute_stable_hash(path: str | os.PathLike[str]) -> StableHash:
    """Hash a file or directory by content only — never by absolute path.

    - directory: one record per file ``(posix relative path, byte size, content sha256)``,
      sorted by relative path; the hash covers the ordered record list, so identical
      trees copied to different absolute locations (Chinese names, spaces, drive-letter
      casing) yield identical hashes.
    - single file: hash depends only on ``(size, content sha256)``, not the filename.
    - symlinks are skipped and counted, never followed.
    - reads are chunked at 8 MB so multi-GB frame directories do not buffer in RAM.

    Raises FileNotFoundError when *path* does not exist.
    """
    p = os.fspath(path)
    if os.path.islink(p):
        return StableHash(sha256=hashlib.sha256(b"stable-symlink-skipped-v1").hexdigest(),
                          files=0, total_bytes=0, symlinks_skipped=1, kind="symlink")
    if os.path.isdir(p):
        records, skipped = _iter_dir_records(p)
        h = hashlib.sha256()
        h.update(f"stable-dir-v1\nfiles={len(records)}\n".encode("utf-8"))
        total = 0
        for rel, size, digest in records:
            h.update(f"{rel}\t{size}\t{digest}\n".encode("utf-8"))
            total += size
        return StableHash(sha256=h.hexdigest(), files=len(records), total_bytes=total,
                          symlinks_skipped=skipped, kind="dir")
    if os.path.exists(p):
        size = os.path.getsize(p)
        h = hashlib.sha256()
        h.update(f"stable-file-v1\n{size}\t{_sha256_file(p)}\n".encode("utf-8"))
        return StableHash(sha256=h.hexdigest(), files=1, total_bytes=size, kind="file")
    raise FileNotFoundError(p)


def canonical_json(obj: Any) -> str:
    """Deterministic JSON text used for config hashing."""
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def _hash_config(config: Mapping[str, Any] | None) -> str:
    if isinstance(config, Mapping):
        return hashlib.sha256(canonical_json(config).encode("utf-8")).hexdigest()
    return UNVERIFIED


def dataset_version_from(input_hashes: Mapping[str, str], config_sha256: str,
                         code_sha: str) -> str:
    """First 16 hex chars of the SHA256 over the concatenation of every version input.

    Any change — one flipped byte in any input tree, one swapped file, one config key,
    one code_sha character — must change this value.
    """
    parts = [SCHEMA_VERSION]
    for key in _INPUT_ORDER:
        parts.append(f"{key}={input_hashes.get(key, 'ABSENT')}")
    parts.append(f"config={config_sha256}")
    parts.append(f"code={code_sha or UNVERIFIED}")
    return hashlib.sha256("\n".join(parts).encode("utf-8")).hexdigest()[:16]


def build_run_manifest(*, video_dir: str | os.PathLike[str] | None = None,
                       frames_dir: str | os.PathLike[str] | None = None,
                       labels_dir: str | os.PathLike[str] | None = None,
                       model_path: str | os.PathLike[str] | None = None,
                       config: Mapping[str, Any] | None = None,
                       code_sha: str | None = None,
                       run_id: str | None = None) -> dict[str, Any]:
    """Build a RunManifest v1 dict. Never raises for missing inputs — records blockers.

    Unhashable items (missing path / absent config / empty code_sha) are marked
    ``UNVERIFIED`` and appended to ``blockers``; ``status`` is ``BLOCKED`` (never PASS)
    until every blocker is resolved.
    """
    blockers: list[dict[str, str]] = []
    inputs: dict[str, dict[str, Any]] = {}
    source = {"video_dir": video_dir, "frames_dir": frames_dir,
              "labels_dir": labels_dir, "model_path": model_path}

    for key in _INPUT_ORDER:
        raw = source[key]
        if raw is None:
            if key in _REQUIRED_INPUTS:
                blockers.append({"input": key, "path": "", "reason": "not provided"})
            continue  # optional input simply absent (video_dir)
        path = os.path.abspath(os.fspath(raw))
        try:
            sh = compute_stable_hash(path)
            sha = sh.sha256
        except FileNotFoundError:
            sh = StableHash(sha256=UNVERIFIED, kind="missing")
            sha = UNVERIFIED
            blockers.append({"input": key, "path": path, "reason": "path does not exist"})
        inputs[key] = {
            "path": path,
            "kind": sh.kind,
            "sha256": sha,
            "files": sh.files,
            "bytes": sh.total_bytes,
            "symlinks_skipped": sh.symlinks_skipped,
        }

    if not isinstance(config, Mapping):
        blockers.append({"input": "config", "path": "", "reason": "config not provided"})
    config_sha256 = _hash_config(config)
    if config_sha256 == UNVERIFIED:
        blockers.append({"input": "config", "path": "", "reason": "config not hashable"})

    if not code_sha:
        blockers.append({"input": "code_sha", "path": "", "reason": "code_sha empty"})
        code_sha = ""

    input_hashes = {k: v["sha256"] for k, v in inputs.items()}
    dsv = dataset_version_from(input_hashes, config_sha256, code_sha)

    manifest = {
        "schema_version": SCHEMA_VERSION,
        "run_id": run_id or f"local-{dsv}",
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "inputs": inputs,
        "config": dict(config) if isinstance(config, Mapping) else None,
        "config_sha256": config_sha256,
        "code_sha": code_sha,
        "dataset_version": dsv,
        "status": "PASS" if not blockers else "BLOCKED",
        "blockers": blockers,
    }
    return manifest


def split_guard(assignment: Mapping[str, Iterable[str]] | None,
                groups: Mapping[str, Iterable[str]] | None
                ) -> tuple[bool, list[dict[str, Any]]]:
    """Whole-group split isolation for train/val/test (adjacent-frame leakage guard).

    ``assignment`` maps split name (e.g. "train"/"val"/"test") to an iterable of sample
    ids (frame ids). ``groups`` maps group id -> member sample ids; pass every level you
    must isolate — game, video and shot_group — as namespaced keys, e.g.::

        groups = {**{f"game:{g}": ids for g, ids in by_game.items()},
                  **{f"shot:{s}": ids for s, ids in by_shot.items()}}

    A group (or a single sample) whose members land in more than one split is leakage.
    Returns ``(ok, leakage_list)``; ``ok`` is True only when ``leakage_list`` is empty.
    """
    leakage: list[dict[str, Any]] = []
    split_of: dict[str, str] = {}
    for split, samples in (assignment or {}).items():
        for sample in samples:
            prev = split_of.get(sample)
            if prev is not None and prev != split:
                leakage.append({
                    "kind": "sample_in_multiple_splits",
                    "sample": sample,
                    "splits": sorted({prev, split}),
                })
            else:
                split_of[sample] = split
    for group_id, members in (groups or {}).items():
        if isinstance(members, str):
            members = [members]
        per_split: dict[str, list[str]] = {}
        for sample in members:
            sp = split_of.get(sample)
            if sp is not None:
                per_split.setdefault(sp, []).append(sample)
        if len(per_split) > 1:
            leakage.append({
                "kind": "group_leaked_across_splits",
                "group": group_id,
                "splits": sorted(per_split),
                "samples": sorted(sum(per_split.values(), [])),
            })
    return (not leakage), leakage


def _resolved(p: str | os.PathLike[str]) -> str:
    return os.path.normcase(os.path.realpath(os.fspath(p)))


def _inside(child: str, ancestor: str) -> bool:
    child, ancestor = _resolved(child), _resolved(ancestor)
    return child == ancestor or child.startswith(ancestor + os.sep)


def output_isolation(manifest_path: str | os.PathLike[str],
                     input_paths: Iterable[str | os.PathLike[str] | None],
                     state_dir: str | os.PathLike[str] | None,
                     output_dir: str | os.PathLike[str]) -> tuple[bool, list[str]]:
    """Reject any overlap (either direction, after resolve+normcase prefix test)
    between the training output directory and the inputs / manifest / state dir."""
    protected: list[tuple[str, str | os.PathLike[str] | None]] = [
        ("manifest", manifest_path),
        ("state", state_dir),
    ] + [("input", p) for p in (input_paths or [])]
    violations: list[str] = []
    for name, p in protected:
        if p is None or str(p) == "":
            continue
        if _inside(output_dir, p) or _inside(p, output_dir):
            violations.append(f"output overlaps {name}: {output_dir!s} vs {p!s}")
    return (not violations), violations


# --------------------------------------------------------------------------- CLI

def _write_json(path: str, obj: Any) -> None:
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


def _cmd_build(args: argparse.Namespace) -> int:
    try:
        with open(args.config, "r", encoding="utf-8") as fh:
            config = json.load(fh)
    except (OSError, ValueError) as exc:
        print(f"error: cannot read config {args.config}: {exc}")
        return 1
    manifest = build_run_manifest(
        video_dir=args.video, frames_dir=args.frames, labels_dir=args.labels,
        model_path=args.model, config=config, code_sha=args.code_sha, run_id=args.run_id)
    _write_json(args.output, manifest)
    print(f"manifest written: {args.output}")
    print(f"run_id={manifest['run_id']} dataset_version={manifest['dataset_version']}")
    print(f"status={manifest['status']} blockers={len(manifest['blockers'])}")
    for b in manifest["blockers"]:
        print(f"  BLOCKER {b['input']}: {b['reason']} {b['path']}")
    return 0 if manifest["status"] == "PASS" else 2


def verify_manifest(manifest: Mapping[str, Any]) -> tuple[str, list[str]]:
    """Recompute every hashable field of a stored manifest and compare (anti-tamper).

    Returns ``(verdict, details)`` where verdict is ``PASS`` / ``MISMATCH`` / ``BLOCKED``.
    ``created_at`` is intentionally not compared (it is not a content hash).
    """
    details: list[str] = []
    if manifest.get("schema_version") != SCHEMA_VERSION:
        return "MISMATCH", [f"schema_version: {manifest.get('schema_version')!r} != {SCHEMA_VERSION!r}"]

    stored_inputs: dict[str, Mapping[str, Any]] = manifest.get("inputs") or {}
    input_hashes: dict[str, str] = {}
    for key in _INPUT_ORDER:
        entry = stored_inputs.get(key)
        if entry is None:
            continue
        path = entry.get("path", "")
        try:
            sha = compute_stable_hash(path).sha256
        except FileNotFoundError:
            sha = UNVERIFIED
        input_hashes[key] = sha
        if sha != entry.get("sha256"):
            details.append(f"{key}: hash {entry.get('sha256')} -> {sha} ({path})")

    config = manifest.get("config")
    config_sha = _hash_config(config)
    if config_sha != manifest.get("config_sha256"):
        details.append(f"config_sha256: {manifest.get('config_sha256')} -> {config_sha}")

    code_sha = manifest.get("code_sha") or ""
    dsv = dataset_version_from(input_hashes, config_sha, code_sha)
    if dsv != manifest.get("dataset_version"):
        details.append(f"dataset_version: {manifest.get('dataset_version')} -> {dsv}")

    run_id = manifest.get("run_id") or ""
    if run_id.startswith("local-") and run_id != f"local-{dsv}":
        details.append(f"run_id: {run_id} does not match dataset_version {dsv}")

    blockers = manifest.get("blockers") or []
    if blockers:
        details.append(f"{len(blockers)} blocker(s) recorded: manifest is UNVERIFIED, not PASS")
        return "BLOCKED", details
    if details:
        return "MISMATCH", details
    return "PASS", []


def _cmd_check(args: argparse.Namespace) -> int:
    try:
        with open(args.manifest, "r", encoding="utf-8") as fh:
            manifest = json.load(fh)
    except (OSError, ValueError) as exc:
        print(f"error: cannot read manifest {args.manifest}: {exc}")
        return 1
    verdict, details = verify_manifest(manifest)
    print(f"manifest={args.manifest} schema={manifest.get('schema_version')} "
          f"run_id={manifest.get('run_id')} verdict={verdict}")
    for d in details:
        print(f"  {d}")
    return {"PASS": 0, "MISMATCH": 1, "BLOCKED": 2}.get(verdict, 1)


def main(argv: Sequence[str] | None = None) -> int:
    try:  # keep piped output decodable on every OS/console codepage
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):  # pragma: no cover
        pass
    parser = argparse.ArgumentParser(
        prog="run_manifest.py",
        description="RunManifest v1: reproducible dataset versioning + leakage guards "
                    "(riskfix #4). Pure stdlib; no AWS calls.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    b = sub.add_parser("build", help="build manifest.json from training inputs")
    b.add_argument("--video", default=None, help="optional input video directory")
    b.add_argument("--frames", required=True, help="frame directory")
    b.add_argument("--labels", required=True, help="label snapshot directory")
    b.add_argument("--model", required=True, help="model file (or directory)")
    b.add_argument("--config", required=True, help="JSON config file (dict)")
    b.add_argument("--code-sha", required=True, dest="code_sha",
                   help="git commit / code hash identifying the training code")
    b.add_argument("--run-id", default=None, dest="run_id", help="explicit run id")
    b.add_argument("-o", "--output", required=True, help="output manifest.json path")
    b.set_defaults(func=_cmd_build)

    c = sub.add_parser("check", help="recompute hashes and compare against manifest.json")
    c.add_argument("manifest", help="path to manifest.json")
    c.set_defaults(func=_cmd_check)

    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
