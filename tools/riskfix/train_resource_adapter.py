#!/usr/bin/env python3
"""TrainResourceAdapter v1 — resource semantics for argv-launched CV training commands.

Why (recon 2026-10-08, see module-level RECON_FACTS below): every real training
entry in this repo currently hardcodes resource parameters at the call site —
``imgsz``/``batch``/``device`` literals inside ``model.train(...)`` — and none of
them has a wall-time budget. OOM handling exists only as hand-rolled retry
ladders (12→8→6) duplicated per script. This adapter centralizes the resource
concerns so any training command launched by argv can share them:

  - TrainingSpec: batch / imgsz / device / max_runtime_s / grad_accum /
    resume_from — all caller-provided (config dict or CLI), zero magic defaults.
  - probe_budget(): parse ``nvidia-smi`` for VRAM total/free; NEVER fabricates
    throughput numbers; returns NOT_RUN when nvidia-smi is unavailable.
  - plan_batch(): declarative VRAM-tier policy ({"8GB": 4, "16GB": 12}) with
    OOM backoff (coefficient, e.g. 0.5 → 8→4→2→1) and an oom trail;
    grad_accum = ceil(effective_batch / batch).
  - CheckpointTracker: metadata layer over a checkpoint directory (never touches
    real weights). Atomic checkpoint_meta.json writes, resume of the most
    recent valid metadata, CORRUPT detection without crashing.
  - WallTimeGuard: deadline in seconds; a timed-out run is reported as
    TIME_BUDGET_EXHAUSTED and can never be reported as COMPLETED.
  - run_manifest_line(): one dict with args/config, dataset_version,
    config_sha256, code_sha, seed, probe result, checkpoint sha.
  - ``mock-train`` CLI mode: pure CPU/memory simulated training loop (N steps,
    injectable OOM, optional deadline) exercising the full chain
    probe → plan → loop → checkpoint save → resume → wall-time stop.

Pure standard library. Does not import torch / ultralytics / boto3 and does not
modify any real training script; the adapter manages resource semantics only.

Recon facts (read-only, 2026-10-08):
  tools/golden_retrain.py
      model.train(imgsz=640, batch=16, device=0, ...) — hardcoded; only
      --epochs (default 30) / --min / --name are CLI args. No max_runtime.
  tools/rf_det_pk/rfpk_yolo_train_entry.py
      imgsz=960, workers=8, device=0 hardcoded; batch = hardcoded OOM retry
      ladder (12, 8, 6) catching CUDA "out of memory"; epochs/lr from a ROUNDS
      dict (r1: 50ep lr0=1e-4, r2: warm-start 30ep lr0=5e-5). No max_runtime.
  tools/rf_det_pk/rfpk_rfdetr_train_entry.py
      ROUNDS dict carries batch/accum per round (r1h batch4×accum4, r1i
      batch2×accum8 — manual OOM downgrades after A10G 22G OOM); defaults
      batch_size=8 grad_accum_steps=2; resolution=576 and device="cuda"
      hardcoded. No max_runtime.
  basketjev/train.py
      NOT_FOUND — training lives in the basketjev/train/ package instead:
      pretrain.py (--batch default 256, --steps default 20000, device="cuda"
      hardcoded), finetune.py (--batch default 256, --steps default 8000,
      device="cuda" hardcoded), both expose batch/steps/seed via CLI but no
      imgsz (tensor pipeline) and no max_runtime. common.py already writes a
      manifest.json (git_sha/config_hash/seed) — field naming here stays
      compatible (config_sha256 / code_sha / seed / dataset_version).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Mapping, Sequence

SCHEMA_VERSION = "train_resource_adapter.v1"
CHECKPOINT_META_SCHEMA = "checkpoint_meta.v1"
RUN_MANIFEST_LINE_SCHEMA = "train_resource_manifest.v1"
NVIDIA_SMI_QUERY = ("nvidia-smi", "--query-gpu=memory.total,memory.free",
                    "--format=csv,noheader")

_RESUME_KEYWORDS = ("last", "best")
_TIER_TOLERANCE_MB = 16  # marketing "8GB" cards report 8188 MiB, not 8192
_MIB_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(MiB|GiB)", re.IGNORECASE)


# --------------------------------------------------------------------- helpers

def canonical_json(obj: Any) -> str:
    """Deterministic JSON text (sorted keys) for config hashing."""
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def hash_config(config: Mapping[str, Any] | None) -> str | None:
    """SHA-256 over the canonical JSON of a config dict; None when unhashable."""
    if isinstance(config, Mapping):
        return hashlib.sha256(canonical_json(config).encode("utf-8")).hexdigest()
    return None


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _atomic_write_json(path: str, obj: Any) -> None:
    """Write JSON to *path* atomically (tmp file in same dir + os.replace)."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".train-res-", suffix=".tmp", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(obj, fh, ensure_ascii=False, indent=2, sort_keys=True)
            fh.write("\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _sha256_file(path: str | os.PathLike[str]) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# ------------------------------------------------------------------ TrainingSpec

@dataclass(frozen=True)
class TrainingSpec:
    """Resource parameters for one training launch.

    Every value is caller-provided (config dict or CLI) — the spec itself has
    zero magic defaults: ``batch`` and ``imgsz`` are required, the rest are
    optional ``None`` meaning "not specified" (never a silent fallback like
    imgsz=640 / batch=16 / device=0, which is what the real entry points
    currently hardcode).

    ``resume_from`` is None (fresh run) | "last" | "best" | a checkpoint
    metadata path (any other non-empty string).
    """

    batch: int
    imgsz: int
    device: str | None = None
    max_runtime_s: float | None = None
    grad_accum: int | None = None
    resume_from: str | None = None
    config: Mapping[str, Any] | None = None  # raw config, kept for the manifest

    def __post_init__(self) -> None:
        for name in ("batch", "imgsz"):
            v = getattr(self, name)
            if not isinstance(v, int) or isinstance(v, bool) or v <= 0:
                raise ValueError(f"{name} must be a positive int, got {v!r}")
        if self.device is not None and not isinstance(self.device, str):
            raise ValueError(f"device must be a str or None, got {self.device!r}")
        if self.max_runtime_s is not None:
            if not isinstance(self.max_runtime_s, (int, float)) or isinstance(self.max_runtime_s, bool) \
                    or self.max_runtime_s < 0:
                raise ValueError(f"max_runtime_s must be a non-negative number or None, "
                                 f"got {self.max_runtime_s!r}")
        if self.grad_accum is not None:
            if not isinstance(self.grad_accum, int) or isinstance(self.grad_accum, bool) \
                    or self.grad_accum < 1:
                raise ValueError(f"grad_accum must be a positive int or None, got {self.grad_accum!r}")
        if self.resume_from is not None:
            if not isinstance(self.resume_from, str) or not self.resume_from:
                raise ValueError("resume_from must be None, 'last', 'best' or a non-empty path str")

    def to_dict(self) -> dict[str, Any]:
        """Args snapshot used by run_manifest_line (plain dict, JSON-safe)."""
        return {
            "batch": self.batch,
            "imgsz": self.imgsz,
            "device": self.device,
            "max_runtime_s": self.max_runtime_s,
            "grad_accum": self.grad_accum,
            "resume_from": self.resume_from,
        }

    @classmethod
    def from_config(cls, config: Mapping[str, Any]) -> "TrainingSpec":
        """Build a spec from a config dict. Missing batch/imgsz is an error —
        the adapter never invents resource values."""
        if not isinstance(config, Mapping):
            raise ValueError("config must be a mapping")
        missing = [k for k in ("batch", "imgsz") if config.get(k) is None]
        if missing:
            raise ValueError(f"config missing required key(s): {', '.join(missing)}")
        return cls(
            batch=int(config["batch"]),
            imgsz=int(config["imgsz"]),
            device=config.get("device"),
            max_runtime_s=config.get("max_runtime_s"),
            grad_accum=config.get("grad_accum"),
            resume_from=config.get("resume_from"),
            config=dict(config),
        )

    @classmethod
    def from_args(cls, argv: Sequence[str]) -> "TrainingSpec":
        """Build a spec from CLI args (--batch/--imgsz required, no defaults)."""
        ap = argparse.ArgumentParser(prog="TrainingSpec.from_args", add_help=False)
        ap.add_argument("--batch", type=int, required=True)
        ap.add_argument("--imgsz", type=int, required=True)
        ap.add_argument("--device", default=None)
        ap.add_argument("--max-runtime-s", type=float, default=None, dest="max_runtime_s")
        ap.add_argument("--grad-accum", type=int, default=None, dest="grad_accum")
        ap.add_argument("--resume-from", default=None, dest="resume_from")
        ns, _unknown = ap.parse_known_args(list(argv))
        return cls(batch=ns.batch, imgsz=ns.imgsz, device=ns.device,
                   max_runtime_s=ns.max_runtime_s, grad_accum=ns.grad_accum,
                   resume_from=ns.resume_from)


# ------------------------------------------------------------------- probe_budget

def probe_budget(nvidia_smi: str = "nvidia-smi", timeout_s: float = 10.0) -> dict[str, Any]:
    """Probe available VRAM via nvidia-smi. Never fabricates throughput numbers.

    Returns one of
      {"status": "OK", "vram_total_mb": int, "vram_free_mb": int, "source": "nvidia_smi", ...}
      {"status": "NOT_RUN", "reason": "no_nvidia_smi" | "nvidia_smi_exit_N" | ...}
    """
    if shutil.which(nvidia_smi) is None:
        return {"status": "NOT_RUN", "reason": "no_nvidia_smi"}
    try:
        proc = subprocess.run(
            list(NVIDIA_SMI_QUERY),
            capture_output=True, text=True, timeout=timeout_s)
    except subprocess.TimeoutExpired:
        return {"status": "NOT_RUN", "reason": "nvidia_smi_timeout"}
    except OSError as exc:
        return {"status": "NOT_RUN", "reason": f"nvidia_smi_error:{type(exc).__name__}"}
    if proc.returncode != 0:
        return {"status": "NOT_RUN", "reason": f"nvidia_smi_exit_{proc.returncode}"}
    line = (proc.stdout or "").strip().splitlines()
    if not line:
        return {"status": "NOT_RUN", "reason": "nvidia_smi_empty_output"}
    matches = _MIB_RE.findall(line[0])
    if len(matches) < 2:
        return {"status": "NOT_RUN", "reason": "nvidia_smi_parse_failed",
                "raw": line[0]}
    def _to_mb(value: str, unit: str) -> float:
        mb = float(value)
        return mb * 1024.0 if unit.upper() == "GIB" else mb
    total_mb = _to_mb(*matches[0])
    free_mb = _to_mb(*matches[1])
    return {
        "status": "OK",
        "vram_total_mb": int(round(total_mb)),
        "vram_free_mb": int(round(free_mb)),
        "source": "nvidia_smi",
        "raw": line[0],
        "gpu_index": 0,
    }


# --------------------------------------------------------------------- plan_batch

def _parse_tier_mb(key: str) -> int:
    """'8GB' -> 8192 (MiB); strict — a malformed tier key is a config error."""
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*GB", key.strip(), re.IGNORECASE)
    if not m:
        raise ValueError(f"bad policy tier key {key!r} (expected e.g. '8GB')")
    return int(round(float(m.group(1)) * 1024))


def plan_batch(base_batch: int, vram_total_mb: int | None = None,
               vram_free_mb: int | None = None,
               policy: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Pick a batch size from a declarative policy. No throughput model.

    policy (all keys optional):
      "8GB": 4, "16GB": 12   — VRAM tiers keyed by card size; the largest tier
                               whose size fits vram_total_mb (±16 MiB tolerance)
                               wins. Card smaller than every declared tier ->
                               smallest tier's batch (conservative). No VRAM
                               info -> base_batch is kept untouched.
      "effective_batch": 16  — target effective batch for grad_accum
                               (defaults to base_batch).
      "min_batch": 1         — floor for the chosen batch.
      "oom_backoff": 0.5     — coefficient echoed for OOMBackoff (see below).

    grad_accum = ceil(effective_batch / batch).
    """
    if not isinstance(base_batch, int) or isinstance(base_batch, bool) or base_batch < 1:
        raise ValueError(f"base_batch must be a positive int, got {base_batch!r}")
    policy = dict(policy or {})
    unknown = [k for k in policy
               if not (isinstance(k, str) and (
                   re.search(r"GB$", k.strip(), re.IGNORECASE)
                   or k in ("effective_batch", "min_batch", "oom_backoff")))]
    if unknown:  # strict declarative contract: a typo'd key must not be silently ignored
        raise ValueError(f"unknown policy key(s): {', '.join(map(repr, unknown))}")
    tiers = {k: v for k, v in policy.items()
             if isinstance(k, str) and re.search(r"GB$", k.strip(), re.IGNORECASE)}
    for k, v in tiers.items():
        if not isinstance(v, int) or isinstance(v, bool) or v < 1:
            raise ValueError(f"policy tier {k!r} must map to a positive int batch")

    min_batch = int(policy.get("min_batch", 1))
    if min_batch < 1:
        raise ValueError("policy min_batch must be >= 1")

    batch = base_batch
    tier_key = None
    tier_note = None
    if tiers and vram_total_mb:
        qualifying = [(mb, k, v) for k, v in tiers.items()
                      if vram_total_mb + _TIER_TOLERANCE_MB >= (mb := _parse_tier_mb(k))]
        if qualifying:
            _, tier_key, batch = max(qualifying, key=lambda t: t[0])
        else:
            # smaller than every declared tier -> most conservative declared batch
            tier_key = min(tiers, key=_parse_tier_mb)
            batch = tiers[tier_key]
            tier_note = "below_smallest_tier_used_smallest_batch"
    elif tiers and not vram_total_mb:
        tier_note = "no_vram_info_base_batch_kept"

    batch = max(min_batch, int(batch))
    effective = policy.get("effective_batch", base_batch)
    if not isinstance(effective, int) or isinstance(effective, bool) or effective < 1:
        raise ValueError(f"effective_batch must be a positive int, got {effective!r}")
    grad_accum = math.ceil(effective / batch)
    return {
        "batch": batch,
        "base_batch": base_batch,
        "effective_batch": effective,
        "grad_accum": grad_accum,
        "tier": tier_key,
        "tier_note": tier_note,
        "min_batch": min_batch,
        "vram_total_mb": vram_total_mb,
        "vram_free_mb": vram_free_mb,
        "oom_backoff": policy.get("oom_backoff"),
    }


@dataclass
class OOMBackoff:
    """Halve (or scale by *coefficient*) the batch on every reported OOM event,
    keeping a trail of every backoff step, e.g. 8 → 4 → 2 → 1."""

    coefficient: float = 0.5
    min_batch: int = 1
    trail: list[dict[str, Any]] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not (0.0 < self.coefficient < 1.0):
            raise ValueError(f"coefficient must be in (0, 1), got {self.coefficient!r}")
        if self.min_batch < 1:
            raise ValueError("min_batch must be >= 1")

    def next_batch(self, current_batch: int) -> int:
        if not isinstance(current_batch, int) or current_batch < 1:
            raise ValueError(f"current_batch must be a positive int, got {current_batch!r}")
        nxt = max(self.min_batch, int(current_batch * self.coefficient))
        entry = {"from": current_batch, "to": nxt, "coefficient": self.coefficient,
                 "at_utc": _utcnow_iso()}
        if nxt >= current_batch:
            entry["floor"] = True  # cannot go lower; caller must stop, not fake progress
        self.trail.append(entry)
        return nxt


class BatchPlanner:
    """plan_batch + OOM backoff trail in one stateful helper."""

    def __init__(self, policy: Mapping[str, Any] | None = None):
        self.policy = dict(policy or {})
        self.backoff = OOMBackoff(coefficient=float(self.policy.get("oom_backoff", 0.5)),
                                  min_batch=int(self.policy.get("min_batch", 1)))
        self.plan: dict[str, Any] | None = None

    def initial(self, base_batch: int, vram_total_mb: int | None = None,
                vram_free_mb: int | None = None) -> dict[str, Any]:
        self.plan = plan_batch(base_batch, vram_total_mb, vram_free_mb, self.policy)
        return self.plan

    def on_oom(self, current_batch: int | None = None) -> int:
        """Register a caller-reported OOM event; return the backed-off batch."""
        if current_batch is None:
            if self.plan is None:
                raise ValueError("on_oom needs current_batch before initial()")
            current_batch = self.plan["batch"]
        nxt = self.backoff.next_batch(current_batch)
        if self.plan is not None:
            self.plan["batch"] = nxt
            self.plan["grad_accum"] = math.ceil(self.plan["effective_batch"] / nxt)
        return nxt

    @property
    def trail(self) -> list[dict[str, Any]]:
        return self.backoff.trail


# ---------------------------------------------------------------- CheckpointTracker

class CheckpointTracker:
    """Metadata layer over a checkpoint directory — never touches real weights.

    save() atomically writes checkpoint_meta.json (best runs write
    best_checkpoint_meta.json) and appends every save to
    checkpoint_history.jsonl. resume() returns the most recent valid metadata;
    a corrupt primary file surfaces as {"status": "CORRUPT"} without raising.

    Schema fields optimizer / scheduler / global_step / seed / dataset_version
    keep their training-side names — values are caller-provided; this class
    owns only the schema and the atomicity.
    """

    META_FILENAME = "checkpoint_meta.json"
    BEST_META_FILENAME = "best_checkpoint_meta.json"
    HISTORY_FILENAME = "checkpoint_history.jsonl"

    def __init__(self, ckpt_dir: str | os.PathLike[str] | None = None):
        self.ckpt_dir: str | None = os.fspath(ckpt_dir) if ckpt_dir is not None else None
        self.last_meta: dict[str, Any] | None = None

    # -- save ---------------------------------------------------------------

    def save(self, dir: str | os.PathLike[str] | None = None, *, step: int,
             seed: int, dataset_version: str, config_sha256: str, code_sha: str,
             optimizer: Any = None, scheduler: Any = None,
             global_step: int | None = None, extra: Mapping[str, Any] | None = None,
             kind: str = "last") -> dict[str, Any]:
        """Atomically persist one checkpoint metadata record; returns the meta."""
        if kind not in _RESUME_KEYWORDS:
            raise ValueError(f"kind must be one of {_RESUME_KEYWORDS}, got {kind!r}")
        target = os.fspath(dir) if dir is not None else self.ckpt_dir
        if not target:
            raise ValueError("no checkpoint dir: pass dir= or construct with ckpt_dir")
        if not isinstance(step, int) or isinstance(step, bool) or step < 0:
            raise ValueError(f"step must be a non-negative int, got {step!r}")
        meta: dict[str, Any] = {
            "schema_version": CHECKPOINT_META_SCHEMA,
            "kind": kind,
            "created_at_utc": _utcnow_iso(),
            "step": step,
            "global_step": global_step if global_step is not None else step,
            "seed": seed,
            "dataset_version": dataset_version,
            "config_sha256": config_sha256,
            "code_sha": code_sha,
            "optimizer": optimizer,
            "scheduler": scheduler,
            "extra": dict(extra) if extra else {},
        }
        path = os.path.join(target,
                            self.META_FILENAME if kind == "last" else self.BEST_META_FILENAME)
        _atomic_write_json(path, meta)
        record = dict(meta)
        record["path"] = path
        os.makedirs(target, exist_ok=True)
        with open(os.path.join(target, self.HISTORY_FILENAME), "a", encoding="utf-8",
                  newline="\n") as fh:
            fh.write(canonical_json(record) + "\n")
        self.last_meta = meta
        return meta

    # -- resume -------------------------------------------------------------

    def _history_recovery(self, target: str, kind: str) -> dict[str, Any] | None:
        """Most recent valid history record of *kind* (used only when the
        primary meta file is absent — e.g. the run died before first save)."""
        hist = os.path.join(os.path.dirname(target), self.HISTORY_FILENAME)
        if not os.path.isfile(hist):
            return None
        found: dict[str, Any] | None = None
        try:
            with open(hist, "r", encoding="utf-8") as fh:
                for line in fh:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        rec = json.loads(line)
                    except ValueError:
                        continue
                    if isinstance(rec, dict) and rec.get("kind", "last") == kind:
                        found = rec
        except OSError:
            return None
        return found

    def resume(self, dir: str | os.PathLike[str] | None = None, *,
               which: str = "last",
               path: str | os.PathLike[str] | None = None) -> dict[str, Any]:
        """Return the most recent valid checkpoint metadata under dir.

        which: "last" | "best" (or pass an explicit meta file *path*).
        Returns {"status": "OK", ...meta} | {"status": "CORRUPT", ...} |
        {"status": "NOT_FOUND"} — never raises for missing/corrupt files.
        """
        if path is None and which not in _RESUME_KEYWORDS:
            path = which  # resume_from carried a concrete metadata path
        if path is None:
            target_dir = os.fspath(dir) if dir is not None else self.ckpt_dir
            if not target_dir:
                raise ValueError("no checkpoint dir: pass dir= or construct with ckpt_dir")
            fname = self.META_FILENAME if which == "last" else self.BEST_META_FILENAME
            target = os.path.join(target_dir, fname)
        else:
            target = os.fspath(path)
            which = "last" if os.path.basename(target) != self.BEST_META_FILENAME else "best"
        try:
            with open(target, "r", encoding="utf-8") as fh:
                meta = json.load(fh)
        except FileNotFoundError:
            rec = self._history_recovery(target, which)
            if rec is not None:
                out = dict(rec)
                out["status"] = "OK"
                out["recovered_from"] = "history"
                out["path"] = target
                return out
            return {"status": "NOT_FOUND", "path": target}
        except OSError as exc:
            return {"status": "NOT_RUN", "reason": f"io_error:{type(exc).__name__}",
                    "path": target}
        except ValueError as exc:  # corrupt JSON — surface, never crash
            return {"status": "CORRUPT", "path": target, "reason": str(exc)}
        if not isinstance(meta, dict) or meta.get("schema_version") != CHECKPOINT_META_SCHEMA:
            return {"status": "CORRUPT", "path": target,
                    "reason": "schema_version mismatch or not a JSON object"}
        out = dict(meta)
        out["status"] = "OK"
        out["path"] = target
        return out


def resolve_resume(tracker: CheckpointTracker, ckpt_dir: str | os.PathLike[str] | None,
                   resume_from: str | None) -> dict[str, Any]:
    """Map TrainingSpec.resume_from → a CheckpointTracker.resume() call."""
    if resume_from is None:
        return {"status": "NO_RESUME"}
    if resume_from in _RESUME_KEYWORDS:
        return tracker.resume(ckpt_dir, which=resume_from)
    return tracker.resume(ckpt_dir, path=resume_from)


# -------------------------------------------------------------------- WallTimeGuard

class WallTimeGuard:
    """Deadline guard. A timed-out run is TIME_BUDGET_EXHAUSTED and can never
    be reported as COMPLETED — even if mark_completed() is called too late."""

    def __init__(self, max_runtime_s: float | None, *,
                 clock: Callable[[], float] = time.monotonic):
        if max_runtime_s is not None and max_runtime_s < 0:
            raise ValueError("max_runtime_s must be >= 0")
        self.max_runtime_s = max_runtime_s
        self._clock = clock
        self._start = clock()
        self._deadline = None if max_runtime_s is None else self._start + max_runtime_s
        self._completed = False

    def should_stop(self) -> bool:
        return self._deadline is not None and self._clock() >= self._deadline

    def mark_completed(self) -> None:
        self._completed = True

    def elapsed_s(self) -> float:
        return self._clock() - self._start

    def final_status(self) -> str:
        if self.should_stop():
            return "TIME_BUDGET_EXHAUSTED"  # checked FIRST: timeout never becomes COMPLETED
        return "COMPLETED" if self._completed else "RUNNING"


# ----------------------------------------------------------------- run_manifest_line

def run_manifest_line(spec: TrainingSpec, tracker: CheckpointTracker,
                      probe: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """One-line run metadata: args/config, dataset_version, config_sha256,
    code_sha, seed, resource probe result, checkpoint sha."""
    meta = tracker.last_meta or {}
    ckpt_dir = tracker.ckpt_dir
    checkpoint_sha256 = None
    if ckpt_dir is not None:
        meta_path = os.path.join(ckpt_dir, CheckpointTracker.META_FILENAME)
        if os.path.isfile(meta_path):
            checkpoint_sha256 = _sha256_file(meta_path)
    return {
        "schema_version": RUN_MANIFEST_LINE_SCHEMA,
        "created_at_utc": _utcnow_iso(),
        "args": spec.to_dict(),
        "config": dict(spec.config) if isinstance(spec.config, Mapping) else None,
        "dataset_version": meta.get("dataset_version"),
        "config_sha256": meta.get("config_sha256"),
        "code_sha": meta.get("code_sha"),
        "seed": meta.get("seed"),
        "probe": dict(probe) if probe is not None else probe_budget(),
        "checkpoint_sha256": checkpoint_sha256,
    }


# ---------------------------------------------------------------------- mock-train

def mock_train(*, steps: int, base_batch: int, imgsz: int, ckpt_dir: str | os.PathLike[str],
               device: str = "cpu", max_runtime_s: float | None = None,
               oom_at: Sequence[int] = (), step_delay_s: float = 0.0,
               ckpt_every: int = 1, dataset_version: str = "mock-ds",
               config: Mapping[str, Any] | None = None, code_sha: str = "",
               seed: int = 42, policy: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Pure CPU/memory simulated training loop demonstrating the full chain:
    probe → plan → loop (injectable OOM + deadline) → checkpoint save →
    resume → wall-time verdict. No torch / ultralytics — for tests and smoke."""
    if steps < 1:
        raise ValueError("steps must be >= 1")
    spec = TrainingSpec(batch=base_batch, imgsz=imgsz, device=device,
                        max_runtime_s=max_runtime_s, grad_accum=None,
                        resume_from=None, config=config)
    probe = probe_budget()
    planner = BatchPlanner(policy)
    plan = planner.initial(base_batch, probe.get("vram_total_mb"), probe.get("vram_free_mb"))
    batch_initial = plan["batch"]  # snapshot: the live plan dict is mutated on OOM
    batch = plan["batch"]
    guard = WallTimeGuard(spec.max_runtime_s)
    tracker = CheckpointTracker(ckpt_dir)
    config_sha256 = hash_config(config) or ""
    oom_at_set = {int(s) for s in oom_at}
    executed = 0
    stopped_early = False
    for step in range(1, steps + 1):
        if guard.should_stop():
            stopped_early = True
            break
        if step in oom_at_set:
            batch = planner.on_oom(batch)
            continue  # this step produced no progress; retry next step at lower batch
        executed = step
        if step % ckpt_every == 0 or step == steps:
            tracker.save(step=step, seed=seed, dataset_version=dataset_version,
                         config_sha256=config_sha256, code_sha=code_sha,
                         optimizer={"lr": 1e-4, "kind": "mock"},
                         scheduler={"name": "cosine", "kind": "mock"},
                         global_step=step,
                         extra={"imgsz": spec.imgsz, "batch": batch,
                                "grad_accum": plan["grad_accum"], "device": spec.device})
        if step_delay_s > 0:
            time.sleep(step_delay_s)
    if not stopped_early:
        guard.mark_completed()
    resume_meta = tracker.resume(ckpt_dir)
    manifest = run_manifest_line(spec, tracker, probe=probe)
    return {
        "schema_version": SCHEMA_VERSION,
        "final_status": guard.final_status(),
        "steps_total": steps,
        "steps_executed": executed,
        "stopped_early": stopped_early,
        "batch_initial": batch_initial,
        "batch_final": batch,
        "grad_accum": plan["grad_accum"],
        "oom_backoff_trail": planner.trail,
        "resume_status": resume_meta.get("status"),
        "resumed_step": resume_meta.get("step"),
        "manifest": manifest,
    }


# ------------------------------------------------------------------------------ CLI

def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="train_resource_adapter.py",
        description="TrainResourceAdapter v1: declarative batch/VRAM planning, OOM "
                    "backoff, checkpoint metadata, wall-time guard. Pure stdlib; "
                    "manages resource semantics for argv-launched training commands.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("probe", help="probe VRAM via nvidia-smi (never fabricates)")
    p.set_defaults(func=lambda args: _cmd_probe())

    m = sub.add_parser("mock-train", help="simulated training loop (probe->plan->loop->"
                                          "checkpoint->resume->wall-time)")
    m.add_argument("--steps", type=int, required=True)
    m.add_argument("--base-batch", type=int, required=True, dest="base_batch")
    m.add_argument("--imgsz", type=int, required=True)
    m.add_argument("--device", default="cpu")
    m.add_argument("--max-runtime-s", type=float, default=None, dest="max_runtime_s")
    m.add_argument("--oom-at", default="", help="comma-separated step numbers that "
                                                "inject an OOM event (e.g. 2,7)")
    m.add_argument("--step-delay-s", type=float, default=0.0, dest="step_delay_s")
    m.add_argument("--ckpt-dir", required=True, dest="ckpt_dir")
    m.add_argument("--ckpt-every", type=int, default=1, dest="ckpt_every")
    m.add_argument("--dataset-version", default="mock-ds", dest="dataset_version")
    m.add_argument("--config-json", default=None, dest="config_json",
                   help="JSON config dict (hashed into config_sha256)")
    m.add_argument("--code-sha", default="", dest="code_sha")
    m.add_argument("--seed", type=int, default=42)
    m.add_argument("--policy-json", default=None, dest="policy_json",
                   help='declarative policy, e.g. \'{"8GB": 4, "16GB": 12, '
                        '"oom_backoff": 0.5, "effective_batch": 16}\'')
    m.set_defaults(func=_cmd_mock_train)
    return parser


def _cmd_probe() -> int:
    print(json.dumps(probe_budget(), ensure_ascii=False, indent=2))
    return 0


def _cmd_mock_train(args: argparse.Namespace) -> int:
    def _json_arg(raw: str | None, name: str) -> Any:
        if raw is None or raw == "":
            return None
        try:
            return json.loads(raw)
        except ValueError as exc:
            raise SystemExit(f"error: {name} is not valid JSON: {exc}")
    oom_at = [int(s) for s in args.oom_at.split(",") if s.strip()]
    summary = mock_train(
        steps=args.steps, base_batch=args.base_batch, imgsz=args.imgsz,
        ckpt_dir=args.ckpt_dir, device=args.device,
        max_runtime_s=args.max_runtime_s, oom_at=oom_at,
        step_delay_s=args.step_delay_s, ckpt_every=max(1, args.ckpt_every),
        dataset_version=args.dataset_version,
        config=_json_arg(args.config_json, "--config-json"),
        code_sha=args.code_sha, seed=args.seed,
        policy=_json_arg(args.policy_json, "--policy-json") or {})
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    try:  # keep piped output decodable on every OS/console codepage
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):  # pragma: no cover
        pass
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "--mock-train":  # documented flag alias
        argv[0] = "mock-train"
    parser = _build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
