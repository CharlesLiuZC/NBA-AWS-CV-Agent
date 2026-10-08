#!/usr/bin/env python3
"""Offline quality report for batch-pipeline outputs (riskfix T6). Pure stdlib.

Reads only local structured logs / manifests — never AWS, never network, never
secret files — and emits a machine-parseable ``quality_report.v1`` JSON whose
every check carries ``{check_id, status, evidence, thresholds_used}`` with
status in ``PASS | WARN | FAIL | NOT_RUN``.

Inputs
------
- ``manifest``: RunManifest v1 (tools/riskfix/run_manifest.py, T1) as a dict or
  a path to its JSON. Supplies run_id / dataset_version / input SHA256 / class
  prior baseline (``class_prior`` in the manifest or its config).
- ``state``: batch task state (basketjev/train/batch_runner.py, T2) as a dict,
  a ``<task_id>.json`` path, or a state *directory* (every ``*.json`` inside).
- ``logs_dir``: directory of JSON / JSONL structured logs. Recognized row
  shapes (classification is by content, filename only hints a human reader):

    * batch state rows      ``{"schema_version": "batch_task_state.v1", ...}``
                            or ``{"task_id", "status", "attempts", ...}``
    * review queue rows     ``{"schema": "nba.review.v1", ...}`` (identity
                            adapter queue) or ``{"kind", "status"}`` /
                            ``{"priority", "status"}`` rows
    * scene gate rows       ``{"frame", "scene", "gate", "reason"}``
                            (scene_contract.py gate decision stream)
    * detection rows        ``{"frame", "count"}`` (``detections`` /
                            ``num_detections`` / ``n`` / ``boxes`` aliases; a
                            list value counts its length), or a JSON summary
                            ``{"per_frame": {frame: count}}`` / ``{"frames":
                            [rows]}``
    * exec / ffmpeg rows    any row carrying a numeric ``exit_code``
    * stats rows            ``{"stat"|"name", "value"}`` (reconciliation)
    * metric carrier rows   dicts carrying ``detection_mAP`` / ``MOTA`` /
                            ``IDF1`` / ``pose_OKS`` / ``scene_confusion`` /
                            ``effective_fps`` / ``latency_ms`` (list or scalar)

  ``quality_report*.json`` files are skipped entirely: a historical report's
  numbers are never re-read as this run's measurements.

Robustness: missing files, unreadable JSON and bad JSONL lines are counted in
``decode_errors`` (with samples); nothing ever raises out of parsing.

Checks
------
- ``detection_drop``   per-bucket mean detection count (bucket = frame order,
                       ``bucket_frames`` per bucket, default 300); an adjacent
                       non-empty bucket mean dropping more than
                       ``detection_drop_ratio`` (default 0.5) -> FAIL with the
                       bucket pair.
- ``class_prior_drift`` max per-class absolute prior-vs-observed difference >
                       ``class_prior_drift_abs`` (default 0.3) -> WARN; no
                       baseline in the manifest -> NOT_RUN.
- ``review_ratio``     review-flagged queue rows > ``review_ratio_warn``
                       (default 0.10) -> WARN; unknown / empty scene labels >
                       ``unknown_ratio_fail`` / ``empty_ratio_fail`` (default
                       0.5) -> FAIL. No queue and no gate rows -> NOT_RUN.
- ``bad_inputs``       manifest input paths that do not exist, or input files
                       of 0 bytes (plus explicit ``watch_paths`` from config)
                       -> FAIL when any.
- ``ffmpeg_fail``      count of log rows with numeric ``exit_code != 0`` -> FAIL
                       when any; zero such rows at all -> NOT_RUN.
- ``reconciliation``   observed stats vs ``config.reconciliation_targets``:
                       relative difference > ``reconciliation_rel_diff``
                       (default 0.05) -> FAIL; targets present but a target has
                       no matching measurement -> WARN; no targets -> NOT_RUN.

Metrics (``detection_mAP``, ``tracking_MOTA_IDF1``, ``pose_OKS``,
``scene_confusion``, ``latency_p50_p95_p99``, ``effective_fps``,
``queue_backlog``): ``{"status": "NOT_RUN"}`` unless a *measurement input* of
this run provides them; ``latency_ms`` arrays yield nearest-rank p50/p95/p99;
``queue_backlog`` is the review-queue row count. GT-dependent scores are never
invented and historical reports are never trusted.

Thresholds come from ``config["thresholds"]`` (or top-level config keys); any
key not configured uses its default and is marked ``"provisional": true``.
Every WARN/FAIL check carries the run provenance (run_id / dataset_version /
input+output SHA256, passed through from manifest/state, ``"MISSING"`` when
absent).

Overall status: any FAIL -> FAIL; else any WARN -> WARN; else PASS (NOT_RUN
never upgrades severity).

CLI::

    python quality_report.py report --manifest M.json --state S.json|DIR \
        --logs-dir LOGS --config C.json -o OUT_DIR

Writes ``OUT_DIR/quality_report.json`` (artifacts style: refuses to overwrite
an existing file). Exit codes: 0 = PASS, 1 = FAIL, 2 = WARN, 3 = usage / IO
error (incl. overwrite refusal).
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import tempfile
from collections import Counter
from datetime import datetime, timezone
from typing import Any, Mapping, Sequence

SCHEMA_VERSION = "quality_report.v1"
REPORT_FILENAME = "quality_report.json"

REVIEW_QUEUE_SCHEMA = "nba.review.v1"            # T3 identity adapter queue rows
BATCH_TASK_STATE_SCHEMA = "batch_task_state.v1"  # T2 state files
SCENE_UNKNOWN = "unknown"

#: queue statuses that explicitly require a human look (T3 EMITTED_STATUSES
#: vocabulary plus generic spellings).
_REVIEW_STATUSES = frozenset(
    {"reconfirm_needed", "needs_review", "review", "human_pending"})

DEFAULT_THRESHOLDS: dict[str, Any] = {
    "bucket_frames": 300,
    "detection_drop_ratio": 0.5,
    "class_prior_drift_abs": 0.3,
    "review_ratio_warn": 0.10,
    "unknown_ratio_fail": 0.5,
    "empty_ratio_fail": 0.5,
    "reconciliation_rel_diff": 0.05,
}

#: fields that may carry a per-frame detection count (list -> its length).
_COUNT_FIELDS = ("count", "detections", "num_detections", "n", "boxes")

#: metric-name -> accepted carrier keys (this run's measurement files only).
_METRIC_SPEC: dict[str, tuple[str, ...]] = {
    "detection_mAP": ("detection_mAP", "detection_map"),
    "tracking_MOTA_IDF1": ("MOTA", "IDF1"),
    "pose_OKS": ("pose_OKS", "OKS"),
    "scene_confusion": ("scene_confusion",),  # dict or numeric
    "effective_fps": ("effective_fps",),
}
_METRIC_ORDER = ("detection_mAP", "tracking_MOTA_IDF1", "pose_OKS",
                 "scene_confusion", "latency_p50_p95_p99", "effective_fps",
                 "queue_backlog")

_MAX_DECODE_SAMPLES = 8
_MAX_EXIT_SAMPLES = 5


# --------------------------------------------------------------------- helpers
def _is_num(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _as_num(v: Any) -> float | None:
    return float(v) if _is_num(v) else None


def _percentile(sorted_vals: Sequence[float], p: float) -> float | None:
    """Nearest-rank percentile: sorted_vals[ceil(p/100*n)-1] (deterministic)."""
    if not sorted_vals:
        return None
    k = max(1, min(len(sorted_vals), math.ceil(p / 100.0 * len(sorted_vals))))
    return float(sorted_vals[k - 1])


class _Logs:
    """Mutable bag of everything harvested from logs_dir (plus decode errors)."""

    def __init__(self) -> None:
        self.detections: list[tuple[Any, int]] = []  # (frame, count)
        self.gate_rows = 0
        self.gate_unknown = 0
        self.gate_empty = 0
        self.label_counts: dict[str, int] = {}
        self.review_rows = 0
        self.review_flagged = 0
        self.review_sources: set[str] = set()
        self.exit_rows = 0
        self.exit_nonzero = 0
        self.exit_samples: list[dict[str, Any]] = []
        self.stats: dict[str, float] = {}
        self.state_rows: list[dict[str, Any]] = []
        self.metrics: dict[str, dict[str, Any]] = {}
        self.latency_ms: list[float] = []
        self.latency_source: str | None = None
        self.decode_errors: list[dict[str, Any]] = []
        self.skipped_reports: list[str] = []

    def decode_error(self, file: str, error: str, line: int | None = None) -> None:
        self.decode_errors.append({"file": file, "line": line, "error": error})


# ------------------------------------------------------------------- loading
def _coerce_manifest(manifest: Any, logs: _Logs) -> dict[str, Any]:
    if manifest is None:
        return {}
    if isinstance(manifest, Mapping):
        return dict(manifest)
    try:
        with open(os.fspath(manifest), "r", encoding="utf-8-sig") as fh:
            doc = json.load(fh)
    except (OSError, ValueError) as exc:
        logs.decode_error(str(manifest), f"manifest unreadable: {exc}")
        return {}
    if isinstance(doc, Mapping):
        return dict(doc)
    logs.decode_error(str(manifest), "manifest root is not a JSON object")
    return {}


def _coerce_state(state: Any, logs: _Logs) -> list[dict[str, Any]]:
    if state is None:
        return []
    if isinstance(state, Mapping):
        return [dict(state)]
    p = os.fspath(state)
    if os.path.isdir(p):
        out: list[dict[str, Any]] = []
        try:
            names = sorted(os.listdir(p))
        except OSError as exc:
            logs.decode_error(p, f"state dir unreadable: {exc}")
            return []
        for name in names:
            if name.startswith(".") or not name.endswith(".json"):
                continue  # atomic-write temp files never count as state
            full = os.path.join(p, name)
            try:
                with open(full, "r", encoding="utf-8-sig") as fh:
                    doc = json.load(fh)
            except (OSError, ValueError) as exc:
                logs.decode_error(full, f"state file unreadable: {exc}")
                continue
            if isinstance(doc, Mapping):
                out.append(dict(doc))
            else:
                logs.decode_error(full, "state file root is not a JSON object")
        return out
    try:
        with open(p, "r", encoding="utf-8-sig") as fh:
            doc = json.load(fh)
    except (OSError, ValueError) as exc:
        logs.decode_error(p, f"state file unreadable: {exc}")
        return []
    if isinstance(doc, Mapping):
        return [dict(doc)]
    logs.decode_error(p, "state file root is not a JSON object")
    return []


def _load_logs(logs_dir: Any, logs: _Logs) -> None:
    if logs_dir is None:
        logs.decode_error("<logs_dir>", "logs_dir not provided")
        return
    root = os.fspath(logs_dir)
    if not os.path.isdir(root):
        logs.decode_error(root, "logs_dir does not exist")
        return
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        for name in sorted(filenames):
            full = os.path.join(dirpath, name)
            rel = os.path.relpath(full, root).replace(os.sep, "/")
            low = name.lower()
            if low.startswith("quality_report"):
                # historical reports are never re-read as measurements
                logs.skipped_reports.append(rel)
                continue
            if low.endswith(".jsonl") or low.endswith(".ndjson"):
                _parse_jsonl(full, rel, logs)
            elif low.endswith(".json"):
                _parse_json(full, rel, logs)


def _parse_jsonl(path: str, rel: str, logs: _Logs) -> None:
    try:
        with open(path, "r", encoding="utf-8-sig") as fh:
            text = fh.read()
    except OSError as exc:
        logs.decode_error(rel, f"unreadable: {exc}")
        return
    for i, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        if not stripped:
            continue
        try:
            doc = json.loads(stripped)
        except ValueError as exc:
            logs.decode_error(rel, f"bad JSON line: {exc}", line=i)
            continue
        if isinstance(doc, Mapping):
            _classify(dict(doc), logs, rel)
        else:
            logs.decode_error(rel, "line is not a JSON object", line=i)


def _parse_json(path: str, rel: str, logs: _Logs) -> None:
    try:
        with open(path, "r", encoding="utf-8-sig") as fh:
            doc = json.load(fh)
    except (OSError, ValueError) as exc:
        logs.decode_error(rel, f"unreadable: {exc}")
        return
    if isinstance(doc, Mapping):
        _classify(dict(doc), logs, rel)
    elif isinstance(doc, list):
        for i, item in enumerate(doc):
            if isinstance(item, Mapping):
                _classify(dict(item), logs, rel)
            else:
                logs.decode_error(rel, "array element is not a JSON object", line=i)
    else:
        logs.decode_error(rel, "root is neither a JSON object nor an array")


def _det_count(doc: Mapping[str, Any]) -> int | None:
    for key in _COUNT_FIELDS:
        if key in doc:
            v = doc[key]
            if isinstance(v, list):
                return len(v)
            n = _as_num(v)
            if n is not None:
                return int(n)
    return None


def _harvest_metrics(doc: Mapping[str, Any], logs: _Logs, source: str) -> None:
    holders: list[Mapping[str, Any]] = [doc]
    sub = doc.get("metrics")
    if isinstance(sub, Mapping):
        holders.append(sub)
    for name, keys in _METRIC_SPEC.items():
        if name in logs.metrics:
            continue
        for h in holders:
            if name == "tracking_MOTA_IDF1":
                val = {k: float(h[k]) for k in keys if _is_num(h.get(k))}
                if val:
                    logs.metrics[name] = {"value": val, "source": source}
                    break
            elif name == "scene_confusion":
                v = h.get(keys[0])
                if _is_num(v) or isinstance(v, Mapping):
                    logs.metrics[name] = {"value": v, "source": source}
                    break
            else:
                for k in keys:
                    if _is_num(h.get(k)):
                        logs.metrics[name] = {"value": float(h[k]), "source": source}
                        break
                if name in logs.metrics:
                    break
    for h in holders:
        lat = h.get("latency_ms")
        if isinstance(lat, list):
            nums = [float(x) for x in lat if _is_num(x)]
            if nums:
                logs.latency_ms.extend(nums)
                logs.latency_source = logs.latency_source or source
        elif _is_num(lat):
            logs.latency_ms.append(float(lat))
            logs.latency_source = logs.latency_source or source


def _stat_pair(doc: Mapping[str, Any]) -> tuple[str, float] | None:
    name = doc.get("stat") or doc.get("name") or doc.get("metric_name")
    if not isinstance(name, str) or not name.strip():
        return None
    for key in ("value", "observed"):
        n = _as_num(doc.get(key))
        if n is not None:
            return name.strip(), n
    return None


def _classify(doc: Mapping[str, Any], logs: _Logs, source: str) -> None:
    # metric carriers are harvested from every object: measurement keys are
    # orthogonal to the row's primary class
    _harvest_metrics(doc, logs, source)

    n_exit = _as_num(doc.get("exit_code")) if "exit_code" in doc else None
    if n_exit is not None:
        logs.exit_rows += 1
        if n_exit != 0:
            logs.exit_nonzero += 1
            if len(logs.exit_samples) < _MAX_EXIT_SAMPLES:
                logs.exit_samples.append({
                    "source": source,
                    "exit_code": doc.get("exit_code"),
                    "cmd": doc.get("cmd") or doc.get("command") or doc.get("argv"),
                })
    elif (doc.get("schema_version") == BATCH_TASK_STATE_SCHEMA
            or ("task_id" in doc and "status" in doc and "attempts" in doc)):
        logs.state_rows.append(doc)
    elif (doc.get("schema") == REVIEW_QUEUE_SCHEMA
            or ("kind" in doc and "status" in doc)
            or ("priority" in doc and "status" in doc)):
        logs.review_rows += 1
        logs.review_sources.add(source)
        status = str(doc.get("status") or "").strip().lower()
        if status in _REVIEW_STATUSES:
            logs.review_flagged += 1
    elif "gate" in doc and ("scene" in doc or "reason" in doc):
        logs.gate_rows += 1
        scene = doc.get("scene")
        if scene is None or (isinstance(scene, str) and scene.strip() == ""):
            logs.gate_empty += 1
        else:
            label = str(scene).strip().lower()
            logs.label_counts[label] = logs.label_counts.get(label, 0) + 1
            if label == SCENE_UNKNOWN:
                logs.gate_unknown += 1
    elif isinstance(doc.get("per_frame"), Mapping) or isinstance(doc.get("per_frame_counts"), Mapping):
        pf = doc.get("per_frame") or doc.get("per_frame_counts")
        for frame, cnt in pf.items():  # type: ignore[union-attr]
            n = _as_num(cnt)
            if n is not None:
                logs.detections.append((frame, int(n)))
    elif isinstance(doc.get("frames"), list):
        for item in doc["frames"]:
            if isinstance(item, Mapping) and "frame" in item:
                n = _det_count(item)
                if n is not None:
                    logs.detections.append((item.get("frame"), n))
    elif "frame" in doc and _det_count(doc) is not None:
        logs.detections.append((doc.get("frame"), _det_count(doc) or 0))
        label = doc.get("label")
        if isinstance(label, str) and label.strip():
            key = label.strip().lower()
            logs.label_counts[key] = logs.label_counts.get(key, 0) + 1
    else:
        pair = _stat_pair(doc)
        if pair is not None:
            logs.stats[pair[0]] = pair[1]


# ------------------------------------------------------------------ thresholds
def _effective_thresholds(config: Any) -> dict[str, dict[str, Any]]:
    given: dict[str, Any] = {}
    if isinstance(config, Mapping):
        for k in DEFAULT_THRESHOLDS:
            if k in config:
                given[k] = config[k]
        sub = config.get("thresholds")
        if isinstance(sub, Mapping):
            for k in DEFAULT_THRESHOLDS:
                if k in sub:
                    given[k] = sub[k]
    eff: dict[str, dict[str, Any]] = {}
    for k, default in DEFAULT_THRESHOLDS.items():
        if k in given and _is_num(given[k]):
            eff[k] = {"value": given[k], "provisional": False}
        elif k in given:
            eff[k] = {"value": default, "provisional": True,
                      "note": f"configured value {given[k]!r} is not a finite number; default restored"}
        else:
            eff[k] = {"value": default, "provisional": True}
    bf = eff["bucket_frames"]
    if float(bf["value"]) < 1 or float(bf["value"]) != int(float(bf["value"])):
        eff["bucket_frames"] = {
            "value": DEFAULT_THRESHOLDS["bucket_frames"], "provisional": True,
            "note": f"configured bucket_frames {bf['value']!r} is not a positive integer; default restored"}
    else:
        eff["bucket_frames"]["value"] = int(float(bf["value"]))
    return eff


def _sub_th(eff: Mapping[str, Any], *keys: str) -> dict[str, dict[str, Any]]:
    return {k: eff[k] for k in keys}


# ------------------------------------------------------------------ provenance
def _build_provenance(manifest: Mapping[str, Any],
                      states: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    def g(v: Any) -> Any:
        return v if v not in (None, "") else "MISSING"

    run_id = manifest.get("run_id")
    if not run_id and states:
        run_id = states[0].get("run_id")
    dsv = manifest.get("dataset_version")
    if not dsv and states:
        dsv = states[0].get("dataset_version")

    inputs = manifest.get("inputs")
    if isinstance(inputs, Mapping) and inputs:
        input_sha: Any = {}
        for key in sorted(inputs):
            entry = inputs[key]
            if isinstance(entry, Mapping):
                input_sha[key] = entry.get("sha256") or "MISSING"
    else:
        input_sha = "MISSING"

    output_sha: Any = "MISSING"
    for s in states:
        if s.get("output_sha256"):
            output_sha = s["output_sha256"]
            break
    if output_sha == "MISSING":
        output_sha = manifest.get("output_sha256") or "MISSING"

    return {"run_id": g(run_id), "dataset_version": g(dsv),
            "input_sha256": input_sha, "output_sha256": output_sha}


def _state_summary(states: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    if not states:
        return {"status": "NOT_RUN", "task_states": 0}
    by_status: dict[str, int] = {}
    flagged: list[Any] = []
    for s in states:
        st = str(s.get("status") or "unknown")
        by_status[st] = by_status.get(st, 0) + 1
        if st in ("failed", "needs_review"):
            flagged.append(s.get("task_id"))
    return {"status": "MEASURED", "task_states": len(states),
            "by_status": by_status, "needs_attention": flagged}


# ---------------------------------------------------------------------- checks
def _check(check_id: str, status: str, evidence: dict[str, Any],
           thresholds_used: dict[str, Any],
           prov: Mapping[str, Any]) -> dict[str, Any]:
    entry: dict[str, Any] = {"check_id": check_id, "status": status,
                             "evidence": evidence, "thresholds_used": thresholds_used}
    if status in ("WARN", "FAIL"):
        entry["provenance"] = dict(prov)  # every alarm carries run identity
    return entry


def _check_detection_drop(logs: _Logs, eff: Mapping[str, Any],
                          prov: Mapping[str, Any]) -> dict[str, Any]:
    th = _sub_th(eff, "bucket_frames", "detection_drop_ratio")
    rows = logs.detections
    if not rows:
        return _check("detection_drop", "NOT_RUN",
                      {"reason": "no per-frame detection input found"}, th, prov)

    def numeric(f: Any) -> float | None:
        if isinstance(f, bool):
            return None
        if isinstance(f, (int, float)):
            return float(f)
        try:
            return float(str(f))
        except (TypeError, ValueError):
            return None

    n_bucket: int = eff["bucket_frames"]["value"]  # type: ignore[assignment]
    drop_ratio: float = float(eff["detection_drop_ratio"]["value"])  # type: ignore[arg-type]

    vals = [(numeric(f), c) for f, c in rows]
    buckets: dict[int, list[int]] = {}
    if all(v is not None for v, _ in vals):
        for fv, cnt in vals:
            idx = int(math.floor(fv / n_bucket))  # type: ignore[operator]
            buckets.setdefault(idx, []).append(cnt)
        bucket_mode = "frame_number_floor"
    else:
        for i, (_, cnt) in enumerate(vals):  # positional fallback, sorted later
            buckets.setdefault(i // n_bucket, []).append(cnt)
        bucket_mode = "positional_index"

    ordered = sorted(buckets)
    means = {b: sum(v) / len(v) for b, v in buckets.items()}
    drops: list[dict[str, Any]] = []
    prev_b: int | None = None
    for b in ordered:
        if prev_b is not None:
            prev, cur = means[prev_b], means[b]
            if prev > 0 and (prev - cur) / prev > drop_ratio:
                drops.append({
                    "from_bucket": prev_b, "to_bucket": b,
                    "prev_mean": round(prev, 3), "cur_mean": round(cur, 3),
                    "drop_ratio": round((prev - cur) / prev, 3)})
        prev_b = b
    gaps = [b for i, b in enumerate(ordered[1:], 1) if b != ordered[i - 1] + 1]
    evidence: dict[str, Any] = {
        "frames": len(rows), "buckets": len(ordered), "bucket_mode": bucket_mode,
        "bucket_means_head": [{"bucket": b, "mean": round(means[b], 3)}
                              for b in ordered[:10]],
        "drops": drops,
    }
    if gaps:
        evidence["empty_bucket_gaps"] = gaps[:20]
    status = "FAIL" if drops else "PASS"
    return _check("detection_drop", status, evidence, th, prov)


def _find_priors(manifest: Mapping[str, Any]) -> dict[str, float] | None:
    sources: list[Mapping[str, Any]] = [manifest]
    cfg = manifest.get("config")
    if isinstance(cfg, Mapping):
        sources.append(cfg)
    for src in sources:
        for key in ("class_prior", "class_prior_baseline", "class_priors"):
            v = src.get(key)
            if isinstance(v, Mapping) and v:
                out = {str(k): float(x) for k, x in v.items() if _is_num(x)}
                if out:
                    return out
    return None


def _check_class_prior_drift(manifest: Mapping[str, Any], logs: _Logs,
                             eff: Mapping[str, Any],
                             prov: Mapping[str, Any]) -> dict[str, Any]:
    th = _sub_th(eff, "class_prior_drift_abs")
    priors = _find_priors(manifest)
    total = sum(logs.label_counts.values())
    if priors is None:
        return _check("class_prior_drift", "NOT_RUN",
                      {"reason": "no class prior baseline in manifest"}, th, prov)
    if total == 0:
        return _check("class_prior_drift", "NOT_RUN",
                      {"reason": "no labeled rows observed"}, th, prov)
    limit = float(eff["class_prior_drift_abs"]["value"])  # type: ignore[arg-type]
    per_class: dict[str, dict[str, float]] = {}
    for cls in sorted(set(priors) | set(logs.label_counts)):
        observed = logs.label_counts.get(cls, 0) / total
        prior = priors.get(cls, 0.0)
        per_class[cls] = {"prior": round(prior, 4),
                          "observed": round(observed, 4),
                          "abs_diff": round(abs(observed - prior), 4)}
    worst_cls = max(per_class, key=lambda c: per_class[c]["abs_diff"])
    worst = per_class[worst_cls]
    evidence = {"total_labeled_rows": total, "per_class": per_class,
                "max_abs_diff": {"class": worst_cls, **worst}}
    status = "WARN" if worst["abs_diff"] > limit else "PASS"
    return _check("class_prior_drift", status, evidence, th, prov)


def _check_review_ratio(logs: _Logs, eff: Mapping[str, Any],
                        prov: Mapping[str, Any]) -> dict[str, Any]:
    th = _sub_th(eff, "review_ratio_warn", "unknown_ratio_fail", "empty_ratio_fail")
    total_review, total_gate = logs.review_rows, logs.gate_rows
    if total_review == 0 and total_gate == 0:
        return _check("review_ratio", "NOT_RUN",
                      {"reason": "no review queue rows and no scene gate rows"}, th, prov)
    review_ratio = (logs.review_flagged / total_review) if total_review else 0.0
    unknown_ratio = (logs.gate_unknown / total_gate) if total_gate else 0.0
    empty_ratio = (logs.gate_empty / total_gate) if total_gate else 0.0
    warn_at = float(eff["review_ratio_warn"]["value"])  # type: ignore[arg-type]
    unknown_at = float(eff["unknown_ratio_fail"]["value"])  # type: ignore[arg-type]
    empty_at = float(eff["empty_ratio_fail"]["value"])  # type: ignore[arg-type]
    status = "PASS"
    if unknown_ratio > unknown_at or empty_ratio > empty_at:
        status = "FAIL"
    elif review_ratio > warn_at:
        status = "WARN"
    evidence = {
        "review_queue_rows": total_review,
        "review_flagged_rows": logs.review_flagged,
        "review_ratio": round(review_ratio, 4),
        "gate_rows": total_gate,
        "unknown_scene_rows": logs.gate_unknown,
        "unknown_ratio": round(unknown_ratio, 4),
        "empty_scene_rows": logs.gate_empty,
        "empty_ratio": round(empty_ratio, 4),
    }
    if total_review == 0:
        evidence["note"] = "no review queue input; review_ratio counted as 0"
    if total_gate == 0:
        evidence["note"] = "no scene gate input; unknown/empty ratios counted as 0"
    return _check("review_ratio", status, evidence, th, prov)


def _check_bad_inputs(manifest: Mapping[str, Any], config: Any,
                      logs: _Logs, eff: Mapping[str, Any],
                      prov: Mapping[str, Any]) -> dict[str, Any]:
    del eff  # no numeric threshold; documented defaults below
    targets: list[tuple[str, str]] = []
    inputs = manifest.get("inputs")
    if isinstance(inputs, Mapping):
        for key in sorted(inputs):
            entry = inputs[key]
            if isinstance(entry, Mapping) and entry.get("path"):
                targets.append((f"manifest:{key}", str(entry["path"])))
    if isinstance(config, Mapping):
        for key in ("watch_paths", "input_paths"):
            extra = config.get(key)
            if isinstance(extra, (list, tuple)):
                for p in extra:
                    if isinstance(p, str) and p:
                        targets.append((f"config:{key}", p))
    missing: list[dict[str, str]] = []
    zero: list[dict[str, str]] = []
    for label, p in targets:
        if not os.path.exists(p):
            missing.append({"input": label, "path": p})
        elif os.path.isfile(p) and os.path.getsize(p) == 0:
            zero.append({"input": label, "path": p})
    count = len(missing) + len(zero)
    evidence = {"paths_checked": len(targets), "bad_count": count,
                "missing_paths": missing, "zero_byte_files": zero}
    status = "FAIL" if count else "PASS"
    return _check("bad_inputs", status, evidence, {}, prov)


def _check_ffmpeg_fail(logs: _Logs, eff: Mapping[str, Any],
                       prov: Mapping[str, Any]) -> dict[str, Any]:
    del eff  # any nonzero exit counts; no numeric threshold
    if logs.exit_rows == 0:
        return _check("ffmpeg_fail", "NOT_RUN",
                      {"reason": "no log rows carry an exit_code field"}, {}, prov)
    evidence = {"rows_with_exit_code": logs.exit_rows,
                "nonzero_exit_count": logs.exit_nonzero,
                "samples": logs.exit_samples}
    status = "FAIL" if logs.exit_nonzero else "PASS"
    return _check("ffmpeg_fail", status, evidence, {}, prov)


def _reconciliation_targets(config: Any) -> dict[str, Any] | None:
    if not isinstance(config, Mapping):
        return None
    for cand in (config.get("reconciliation_targets"),):
        if isinstance(cand, Mapping) and cand:
            return cand
    sub = config.get("reconciliation")
    if isinstance(sub, Mapping):
        t = sub.get("targets")
        if isinstance(t, Mapping) and t:
            return t
    return None


def _check_reconciliation(config: Any, logs: _Logs, eff: Mapping[str, Any],
                          prov: Mapping[str, Any]) -> dict[str, Any]:
    th = _sub_th(eff, "reconciliation_rel_diff")
    targets = _reconciliation_targets(config)
    if not targets:
        return _check("reconciliation", "NOT_RUN",
                      {"reason": "no reconciliation targets configured"}, th, prov)
    limit = float(eff["reconciliation_rel_diff"]["value"])  # type: ignore[arg-type]
    compared: list[dict[str, Any]] = []
    unmatched: list[str] = []
    failed: list[dict[str, Any]] = []
    for name in sorted(targets):
        target = _as_num(targets[name])
        if target is None:
            continue
        if name in logs.stats:
            observed = logs.stats[name]
            if target == 0:
                rel = 0.0 if observed == 0 else math.inf
            else:
                rel = abs(observed - target) / abs(target)
            row = {"stat": name, "target": target, "observed": observed,
                   "rel_diff": (None if math.isinf(rel) else round(rel, 4))}
            compared.append(row)
            if rel > limit:
                failed.append(row)
        else:
            unmatched.append(name)
    evidence = {"targets": sorted(targets), "compared": compared,
                "unmatched_targets": unmatched, "failed": failed}
    if failed:
        status = "FAIL"
    elif unmatched:
        status = "WARN"  # target defined but this run measured no such stat
    else:
        status = "PASS"
    return _check("reconciliation", status, evidence, th, prov)


# --------------------------------------------------------------------- metrics
def _build_metrics(logs: _Logs) -> dict[str, Any]:
    metrics: dict[str, Any] = {}
    for name in _METRIC_ORDER:
        if name == "latency_p50_p95_p99":
            if logs.latency_ms:
                s = sorted(logs.latency_ms)
                metrics[name] = {"status": "MEASURED", "unit": "ms", "n": len(s),
                                 "p50": _percentile(s, 50), "p95": _percentile(s, 95),
                                 "p99": _percentile(s, 99), "method": "nearest-rank",
                                 "source": logs.latency_source}
            else:
                metrics[name] = {"status": "NOT_RUN"}
        elif name == "queue_backlog":
            if logs.review_rows or logs.review_sources:
                metrics[name] = {"status": "MEASURED", "value": logs.review_rows,
                                 "source": sorted(logs.review_sources)}
            else:
                metrics[name] = {"status": "NOT_RUN"}
        elif name in logs.metrics:
            metrics[name] = {"status": "MEASURED", **logs.metrics[name]}
        else:
            metrics[name] = {"status": "NOT_RUN"}
    return metrics


def _aggregate(checks: Sequence[Mapping[str, Any]]) -> str:
    statuses = {c["status"] for c in checks}
    if "FAIL" in statuses:
        return "FAIL"
    if "WARN" in statuses:
        return "WARN"
    return "PASS"


# ------------------------------------------------------------------- assembly
def build_quality_report(manifest: Any = None, state: Any = None,
                         logs_dir: Any = None, config: Any = None) -> dict[str, Any]:
    """Build a ``quality_report.v1`` dict. Never raises on bad/missing inputs."""
    logs = _Logs()
    m = _coerce_manifest(manifest, logs)
    states = _coerce_state(state, logs)
    _load_logs(logs_dir, logs)
    states = states + logs.state_rows  # state files may also live in logs_dir
    eff = _effective_thresholds(config)
    prov = _build_provenance(m, states)

    checks = [
        _check_detection_drop(logs, eff, prov),
        _check_class_prior_drift(m, logs, eff, prov),
        _check_review_ratio(logs, eff, prov),
        _check_bad_inputs(m, config, logs, eff, prov),
        _check_ffmpeg_fail(logs, eff, prov),
        _check_reconciliation(config, logs, eff, prov),
    ]
    report = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "status": _aggregate(checks),
        "checks": checks,
        "metrics": _build_metrics(logs),
        "state_summary": _state_summary(states),
        "provenance": prov,
        "thresholds_effective": eff,
        "decode_errors": {
            "count": len(logs.decode_errors),
            "samples": logs.decode_errors[:_MAX_DECODE_SAMPLES],
            "skipped_historical_reports": logs.skipped_reports,
        },
    }
    return report


def write_report(report: Mapping[str, Any], out_dir: str | os.PathLike[str]) -> str:
    """Write ``out_dir/quality_report.json``; refuse to overwrite an existing file."""
    out = os.fspath(out_dir)
    target = os.path.join(out, REPORT_FILENAME)
    if os.path.exists(target):
        raise FileExistsError(f"refusing to overwrite existing report: {target}")
    os.makedirs(out, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".quality-report-", suffix=".tmp", dir=out)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(report, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, target)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    return target


# ------------------------------------------------------------------------ CLI
def _load_config(path: str) -> dict[str, Any]:
    with open(path, "r", encoding="utf-8-sig") as fh:
        doc = json.load(fh)
    if not isinstance(doc, dict):
        raise ValueError("config root is not a JSON object")
    return doc


def main(argv: Sequence[str] | None = None) -> int:
    try:  # keep Chinese paths decodable on every OS/console codepage
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):  # pragma: no cover
        pass

    parser = argparse.ArgumentParser(
        prog="quality_report.py",
        description="Offline quality report over structured logs (riskfix T6). "
                    "Pure stdlib; no AWS, no network, no secrets.")
    sub = parser.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("report", help="build quality_report.json from logs")
    r.add_argument("--manifest", default=None,
                   help="RunManifest v1 JSON path (omit -> provenance MISSING)")
    r.add_argument("--state", default=None,
                   help="batch task state .json path or state directory (T2)")
    r.add_argument("--logs-dir", dest="logs_dir", default=None,
                   help="directory of JSON/JSONL structured logs")
    r.add_argument("--config", default=None,
                   help="JSON config: thresholds / reconciliation_targets / watch_paths")
    r.add_argument("-o", "--out-dir", dest="out_dir", required=True,
                   help="artifact directory; existing quality_report.json is never overwritten")
    args = parser.parse_args(argv)

    config: dict[str, Any] = {}
    if args.config:
        try:
            config = _load_config(args.config)
        except (OSError, ValueError) as exc:
            print(f"error: cannot read config {args.config}: {exc}", file=sys.stderr)
            return 3

    report = build_quality_report(args.manifest, args.state, args.logs_dir, config)
    try:
        path = write_report(report, args.out_dir)
    except (FileExistsError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 3

    counts = Counter(c["status"] for c in report["checks"])
    not_run = sum(1 for v in report["metrics"].values() if v.get("status") == "NOT_RUN")
    print(f"status={report['status']} checks={len(report['checks'])} "
          f"pass={counts.get('PASS', 0)} warn={counts.get('WARN', 0)} "
          f"fail={counts.get('FAIL', 0)} not_run={counts.get('NOT_RUN', 0)}")
    for c in report["checks"]:
        print(f"  {c['status']:>7} {c['check_id']}")
    print(f"decode_errors={report['decode_errors']['count']} "
          f"metrics_not_run={not_run}/{len(report['metrics'])}")
    print(f"written: {path}")
    return {"PASS": 0, "FAIL": 1, "WARN": 2}[report["status"]]


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
