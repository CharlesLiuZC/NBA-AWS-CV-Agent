"""Evidence-bound service layer behind the five commentary Agent tools."""

from __future__ import annotations

import hashlib
import json
import math
import os
import threading
import uuid
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from .contracts import GraphicsSpecValidationError, canonical_sha256
from .graphics_compiler import _future_evidence, compile_graphics_spec
from .input_loader import PublishedBundle, PublishedBundleError, PublishedBundleLoader, clean_ref


TOOL_SCHEMA = "broadcast_graphics_tools/v1"
_SEMANTICS = {"role_highlight", "corridor", "time_band", "caption"}
_PLAN_MODES = {
    "evidence_first": "clean_broadcast_v2",
    "freeze_analysis": "clean_broadcast_v2",
    "accessibility": "high_contrast_accessible_v1",
}
_RENDER_PROFILES = {
    "broadcast_clean": "clean_broadcast_v2",
    "accessible": "high_contrast_accessible_v1",
}
_JOB_STATES = {"QUEUED", "READY", "DEGRADED", "BLOCKED", "FAILED"}


class RenderWorker(Protocol):
    """Process-configured asynchronous worker; model requests never provide paths."""

    def submit(self, request: Mapping[str, Any]) -> Mapping[str, Any]: ...

    def inspect(self, request: Mapping[str, Any]) -> Mapping[str, Any]: ...


def _response(status: str, **values: Any) -> dict[str, Any]:
    return {"schema_version": TOOL_SCHEMA, "status": status, **values}


def _safe_optional_ref(value: Any, name: str) -> str:
    if value in {None, ""}:
        return ""
    return clean_ref(value, name)


def _bundle_error(exc: PublishedBundleError, run_id: str, revision: str) -> dict[str, Any]:
    blocking = {
        "OBJECT_HASH_MISMATCH", "OBJECT_CHANGED", "POINTER_CHANGED", "MANIFEST_HASH_MISMATCH",
        "RELEASE_VERSION_MISMATCH", "RELEASE_PREFIX_MISMATCH", "CLAIM_GATE_NOT_PASS",
        "UNSAFE_RELEASE_PATH", "PLAN_VERSION_MISMATCH", "JOB_VERSION_MISMATCH",
        "JOB_BINDING_MISMATCH", "RENDER_SOURCE_HASH_MISMATCH", "RENDER_RECIPE_SCHEMA",
        "RENDER_RECIPE_BINDING", "RENDER_SCHEDULE_INVALID", "RENDER_REPORT_BINDING",
        "RENDER_OUTPUT_HASH_MISMATCH", "RENDER_LEDGER_BINDING", "RENDER_ARTIFACT_CHANGED",
    }
    return _response(
        "BLOCKED" if exc.code in blocking else "NOT_AVAILABLE",
        run_id=run_id,
        revision=revision,
        reason_code=exc.code,
        evidence_refs=[],
    )


def _sha_path(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _json_copy(value: Any) -> Any:
    return json.loads(json.dumps(value, ensure_ascii=False, allow_nan=False))


class NativeRenderDispatcher:
    """Resolve immutable refs into real native jobs under a process-owned root.

    ``render_recipe.json`` is a released producer artifact, not model input.  It
    names release objects and exact frames.  Compiled specs and outputs live in
    a separate, unique directory; no release or current pointer is written.
    """

    def __init__(self, loader: PublishedBundleLoader, native_worker: Any, artifact_root: str | os.PathLike[str]):
        self.loader = loader
        self.worker = native_worker
        self.root = Path(artifact_root).expanduser().resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.jobs: dict[str, dict[str, Any]] = {}
        self.lock = threading.RLock()

    @staticmethod
    def _assert_bundle(request: Mapping[str, Any], bundle: PublishedBundle) -> None:
        if request.get("pointer_sha256") != bundle.pointer_sha256 or request.get("release_sha256") != bundle.release_sha256:
            raise PublishedBundleError("POINTER_CHANGED", "release/pointer changed after planning or submission")

    @staticmethod
    def _artifact(path: Path, digest: str | None = None) -> dict[str, Any]:
        return {"path": str(path), "sha256": digest or _sha_path(path), "bytes": path.stat().st_size}

    def _resolve_job(self, request: Mapping[str, Any], bundle: PublishedBundle) -> dict[str, Any]:
        self._assert_bundle(request, bundle)
        graph, visual, _ = _catalog(bundle)
        for key, value in (("claim_graph_sha256", graph), ("visual_spec_sha256", visual)):
            if request.get(key) != canonical_sha256(value):
                raise PublishedBundleError("OBJECT_CHANGED", f"{key} changed after planning")
        recipe, _ = _document(bundle, ("render_recipe.json",))
        if not isinstance(recipe, dict) or recipe.get("schema_version") != "broadcast_graphics_render_recipe/v1":
            raise PublishedBundleError("RENDER_RECIPE_SCHEMA", "native render recipe is missing or unsupported")
        if (recipe.get("run_id"), recipe.get("revision")) != (bundle.run_id, bundle.revision):
            raise PublishedBundleError("RENDER_RECIPE_BINDING", "recipe must bind the immutable release")
        occurrences = recipe.get("occurrences")
        if not isinstance(occurrences, list):
            raise PublishedBundleError("RENDER_RECIPE_SCHEMA", "recipe occurrences must be an array")
        selected = [row for row in occurrences if isinstance(row, dict) and row.get("occurrence_id") == request["occurrence_id"]]
        if len(selected) != 1:
            raise PublishedBundleError("OCCURRENCE_NOT_AVAILABLE", "recipe lacks exactly one selected occurrence")
        occurrence = selected[0]
        source_name = recipe.get("source_media_object")
        if not isinstance(source_name, str) or source_name not in bundle.objects:
            raise PublishedBundleError("OBJECT_NOT_AVAILABLE", "recipe source media must name a released object")
        source_path = bundle.verified_path(source_name)
        source_sha = bundle.objects[source_name].sha256
        schedule = occurrence.get("spec_schedule")
        if not isinstance(schedule, list) or not schedule:
            raise PublishedBundleError("RENDER_SCHEDULE_INVALID", "recipe needs at least one exact-frame spec")
        operations = occurrence.get("operations")
        if not isinstance(operations, list) or not operations:
            raise PublishedBundleError("RENDER_SCHEDULE_INVALID", "recipe operations are missing")
        if any(not isinstance(row, dict) or set(row) - {"mode", "source_start_seconds", "source_end_seconds", "duration_seconds", "effect_rate", "audio_policy", "label"} for row in operations):
            raise PublishedBundleError("RENDER_SCHEDULE_INVALID", "recipe operation fields are unsupported")
        from .time_map import build_time_map
        try:
            mapping = build_time_map(operations)
        except (KeyError, TypeError, ValueError, OverflowError) as exc:
            raise PublishedBundleError("RENDER_SCHEDULE_INVALID", "recipe TimeMap is invalid") from exc
        output_fps = occurrence.get("output_fps", "30/1")
        from .time_map import as_fraction
        try:
            fps = as_fraction(output_fps)
            if isinstance(output_fps, bool) or not 1 <= fps <= 120:
                raise ValueError("fps outside bounded native range")
        except (ValueError, TypeError, OverflowError, ZeroDivisionError) as exc:
            raise PublishedBundleError("RENDER_SCHEDULE_INVALID", "recipe output FPS is invalid") from exc
        crf = occurrence.get("crf", 18)
        if isinstance(crf, bool) or not isinstance(crf, int) or not 0 <= crf <= 51:
            raise PublishedBundleError("RENDER_SCHEDULE_INVALID", "recipe CRF is invalid")
        style = _RENDER_PROFILES[request["render_profile"]]
        resolved: list[tuple[dict[str, Any], dict[str, Any], dict[str, str] | None]] = []
        artifacts = [self._artifact(source_path, source_sha)]
        previous_end = -1.0
        # Compile and validate everything before starting an async task.
        for row in schedule:
            if not isinstance(row, dict) or set(row) - {"source_frame_index", "presentation_range_seconds", "timeline", "mask_binding"}:
                raise PublishedBundleError("RENDER_SCHEDULE_INVALID", "schedule accepts frame, range, timeline and released mask refs only")
            frame = row.get("source_frame_index")
            if isinstance(frame, bool) or not isinstance(frame, int) or frame < 0:
                raise PublishedBundleError("RENDER_SCHEDULE_INVALID", "source frame is invalid")
            span = row.get("presentation_range_seconds")
            if not isinstance(span, list) or len(span) != 2 or any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in span):
                raise PublishedBundleError("RENDER_SCHEDULE_INVALID", "presentation range must be finite numbers")
            start, end = float(span[0]), float(span[1])
            if start < 0 or start >= end or start < previous_end or end > float(mapping.duration) + 1e-6:
                raise PublishedBundleError("RENDER_SCHEDULE_INVALID", "presentation ranges overlap or exceed TimeMap")
            previous_end = end
            timeline = row.get("timeline") or {}
            if not isinstance(timeline, dict) or set(timeline) - {"occurrence_id", "presentation_pts_seconds", "reveal_stage"}:
                raise PublishedBundleError("RENDER_SCHEDULE_INVALID", "timeline fields are not compiler-trusted")
            if timeline.get("occurrence_id", request["occurrence_id"]) != request["occurrence_id"]:
                raise PublishedBundleError("RENDER_RECIPE_BINDING", "schedule occurrence mismatches plan")
            timeline = {**timeline, "occurrence_id": request["occurrence_id"], "presentation_pts_seconds": start}
            inputs = _frame_inputs(bundle, frame)
            proof_name = _timestamp_proof_object(bundle, inputs["source_ref"])
            if proof_name is not None:
                artifacts.append(self._artifact(bundle.verified_path(proof_name), bundle.objects[proof_name].sha256))
            if inputs["source_ref"].get("source_sha256") != source_sha:
                raise PublishedBundleError("RENDER_SOURCE_HASH_MISMATCH", "exact frame source hash mismatches released media")
            spec = compile_graphics_spec(visual, graph, inputs["frame_state"], inputs["camera_mapping"],
                identity_evidence=inputs.get("identity_evidence"), style_preset=style, timeline=timeline,
                source_ref=inputs["source_ref"], mask_refs=inputs.get("mask_refs"))
            mask_binding = row.get("mask_binding")
            native_mask = None
            if mask_binding is not None:
                if not isinstance(mask_binding, dict) or set(mask_binding) != {"manifest_object", "source_frame_object", "mask_objects"}:
                    raise PublishedBundleError("RENDER_SCHEDULE_INVALID", "mask binding must contain released object names")
                mask_names = mask_binding["mask_objects"]
                if not isinstance(mask_names, list) or not mask_names:
                    raise PublishedBundleError("RENDER_SCHEDULE_INVALID", "mask objects must be non-empty")
                names = [mask_binding["manifest_object"], mask_binding["source_frame_object"], *mask_names]
                if any(not isinstance(name, str) or name not in bundle.objects for name in names):
                    raise PublishedBundleError("OBJECT_NOT_AVAILABLE", "mask objects must belong to the release")
                paths = [bundle.verified_path(name) for name in names]
                # Mask manifest-relative paths must resolve to these exact
                # immutable release objects, not merely anywhere under root.
                manifest = bundle.read_json(mask_binding["manifest_object"])
                records = manifest.get("masks") if isinstance(manifest, dict) else None
                if not isinstance(records, list) or not records:
                    raise PublishedBundleError("RENDER_SCHEDULE_INVALID", "mask manifest has no entries")
                allowed = {path.resolve() for path in paths[2:]}
                for item in records:
                    relative = item.get("path") if isinstance(item, dict) else None
                    if not isinstance(relative, str) or (paths[0].parent / relative).resolve() not in allowed:
                        raise PublishedBundleError("UNSAFE_RELEASE_PATH", "mask manifest refers to a non-released mask")
                native_mask = {"manifest_path": str(paths[0]), "source_frame_path": str(paths[1]), "artifact_root": str(paths[0].parent)}
                artifacts.extend(self._artifact(path, bundle.objects[name].sha256) for name, path in zip(names, paths, strict=True))
            elif spec["bindings"]["mask_refs"]:
                raise PublishedBundleError("RENDER_SCHEDULE_INVALID", "compiled masks require their released native mask binding")
            resolved.append((row, spec, native_mask))
        job_dir = self.root / ("dispatch-" + uuid.uuid4().hex)
        job_dir.mkdir(exist_ok=False)
        compiled_schedule = []
        for index, (row, spec, mask_binding) in enumerate(resolved):
            path = job_dir / f"spec-{index:06d}.json"
            path.write_text(json.dumps(spec, ensure_ascii=False, sort_keys=True, allow_nan=False), encoding="utf-8")
            artifacts.append(self._artifact(path))
            compiled_schedule.append({"presentation_range_seconds": row["presentation_range_seconds"],
                "graphics_spec_path": str(path), "source_frame_index": spec["frame"]["source_frame_index"], "mask_binding": mask_binding})
        binding = {key: request[key] for key in ("run_id", "revision", "plan_id", "occurrence_id", "pointer_sha256", "release_sha256", "claim_graph_sha256", "visual_spec_sha256")}
        binding["request_sha256"] = canonical_sha256(request)
        binding["schedule_sha256"] = canonical_sha256([{"range": row["presentation_range_seconds"], "graphics_spec_sha256": spec["hashes"]["graphics_spec_sha256"]} for row, spec, _ in resolved])
        unique_artifacts: dict[str, dict[str, Any]] = {}
        for artifact in artifacts:
            key = str(Path(artifact["path"]).resolve())
            prior = unique_artifacts.get(key)
            if prior is not None and (prior["sha256"], prior["bytes"]) != (artifact["sha256"], artifact["bytes"]):
                raise PublishedBundleError("RENDER_ARTIFACT_CHANGED", "shared schedule artifact changed between stages")
            unique_artifacts[key] = artifact
        artifacts = list(unique_artifacts.values())
        job = {"kind": "clip", "source_media_path": str(source_path), "output_path": str(job_dir / "episode.mp4"),
            "ledger_path": str(job_dir / "episode.ledger.jsonl"), "operations": operations,
            "spec_schedule": compiled_schedule, "output_fps": output_fps, "crf": crf,
            "request_binding": binding, "input_artifacts": artifacts}
        binding["native_job_sha256"] = canonical_sha256(job)
        # Persist pre-submit evidence independently from the native worker.
        (job_dir / "dispatch-request.json").write_text(json.dumps(job, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
        return job

    def submit(self, request: Mapping[str, Any]) -> Mapping[str, Any]:
        request = _json_copy(request)
        bundle = self.loader.load(request["run_id"], request["revision"])
        job = self._resolve_job(request, bundle)
        # Recheck the pointer after compilation and before crossing the worker boundary.
        self._assert_bundle(request, self.loader.load(request["run_id"], request["revision"]))
        native = self.worker.submit(job)
        if not isinstance(native, Mapping) or native.get("status") != "QUEUED":
            raise PublishedBundleError("RENDER_REPORT_BINDING", "native submit returned an invalid queue acknowledgement")
        job_id = clean_ref(native.get("job_id"), "job_id")
        with self.lock:
            if job_id in self.jobs:
                raise PublishedBundleError("JOB_BINDING_MISMATCH", "native job id was reused")
            self.jobs[job_id] = {"request": request, "job": _json_copy(job)}
        return {"status": "QUEUED", "run_id": request["run_id"], "revision": request["revision"], "job_id": job_id,
            "request_sha256": job["request_binding"]["request_sha256"], "schedule_sha256": job["request_binding"]["schedule_sha256"],
            "evidence_refs": [f"release:{bundle.release_sha256}"], "publication_status": "LOCAL_VALIDATION"}

    def inspect(self, request: Mapping[str, Any]) -> Mapping[str, Any]:
        with self.lock:
            stored = self.jobs.get(request["job_id"])
        if stored is None:
            raise PublishedBundleError("JOB_NOT_AVAILABLE", "native job was not submitted through this dispatcher")
        submitted, job = stored["request"], stored["job"]
        if (request["run_id"], request["revision"]) != (submitted["run_id"], submitted["revision"]):
            raise PublishedBundleError("JOB_VERSION_MISMATCH", "job identity does not match requested view")
        bundle = self.loader.load(request["run_id"], request["revision"])
        self._assert_bundle(submitted, bundle)
        self._assert_bundle(request, bundle)
        report = self.worker.get_report(request["job_id"])
        if not isinstance(report, Mapping) or report.get("job_id") != request["job_id"] or report.get("job") != job:
            raise PublishedBundleError("JOB_BINDING_MISMATCH", "native report does not bind the submitted job")
        for artifact in job["input_artifacts"]:
            path = Path(artifact["path"])
            if not path.is_file() or path.stat().st_size != artifact["bytes"] or _sha_path(path) != artifact["sha256"]:
                raise PublishedBundleError("RENDER_ARTIFACT_CHANGED", "native job input changed after submission")
        native_status = report.get("status")
        status = {"QUEUED": "QUEUED", "RUNNING": "QUEUED", "COMPLETED": "READY", "FAILED": "FAILED"}.get(native_status)
        if status is None:
            raise PublishedBundleError("RENDER_REPORT_BINDING", "native report status is unsupported")
        result = report.get("result") or {}
        output_hash = ledger_hash = None
        if native_status == "COMPLETED":
            output, ledger = Path(job["output_path"]), Path(job["ledger_path"])
            if not isinstance(result, Mapping) or not output.is_file() or not ledger.is_file():
                raise PublishedBundleError("RENDER_OUTPUT_HASH_MISMATCH", "native output or ledger is missing")
            output_hash, ledger_hash = _sha_path(output), _sha_path(ledger)
            if result.get("output_sha256") != output_hash or result.get("ledger_sha256") != ledger_hash or result.get("ledger_path") != str(ledger):
                raise PublishedBundleError("RENDER_OUTPUT_HASH_MISMATCH", "native result hash does not match artifact bytes")
            if result.get("output", {}).get("path") != str(output) or result.get("source", {}).get("source_sha256") != job["input_artifacts"][0]["sha256"]:
                raise PublishedBundleError("RENDER_REPORT_BINDING", "native report source/output identity mismatches the resolved job")
            specs = [(row["presentation_range_seconds"], json.loads(Path(row["graphics_spec_path"]).read_text(encoding="utf-8"))) for row in job["spec_schedule"]]
            rendered_count = 0
            degraded = False
            for line in ledger.read_text(encoding="utf-8").splitlines():
                row = json.loads(line)
                time, render = row.get("time_map", {}), row.get("render", {})
                pts = time.get("presentation_pts_seconds")
                if isinstance(pts, bool) or not isinstance(pts, (int, float)) or not math.isfinite(pts):
                    raise PublishedBundleError("RENDER_LEDGER_BINDING", "ledger presentation PTS is invalid")
                matches = [spec for span, spec in specs if span[0] <= pts < span[1]]
                if not matches:
                    if render.get("mode") != "cleanplate":
                        raise PublishedBundleError("RENDER_LEDGER_BINDING", "unscheduled frame is not an intentional cleanplate")
                    continue
                spec = matches[0]
                if any(render.get(key) != spec[key] for key in ("run_id", "revision", "state_ref")) or render.get("graphics_spec_sha256") != spec["hashes"]["graphics_spec_sha256"]:
                    raise PublishedBundleError("RENDER_LEDGER_BINDING", "frame ledger does not bind its exact compiled spec")
                if time.get("source_frame_index") != spec["frame"]["source_frame_index"] or abs(time.get("source_pts_seconds", -1) - spec["frame"]["source_pts_seconds"]) > 1e-6:
                    raise PublishedBundleError("RENDER_LEDGER_BINDING", "frame ledger has wrong source frame/PTS")
                rendered_count += 1
                from .ledger import RenderLedgerError, validate_render_ledger
                try:
                    validate_render_ledger(render, spec)
                except (RenderLedgerError, GraphicsSpecValidationError) as exc:
                    raise PublishedBundleError("RENDER_LEDGER_BINDING", "native frame ledger contract failed") from exc
                degraded = degraded or render.get("status") != "READY" or bool(spec["skipped"])
            if rendered_count == 0 or result.get("rendered_frame_count") != rendered_count:
                raise PublishedBundleError("RENDER_LEDGER_BINDING", "native task did not render the scheduled frames")
            status = "DEGRADED" if degraded else "READY"
        return {"status": status, "native_status": native_status, "run_id": submitted["run_id"], "revision": submitted["revision"],
            "job_id": request["job_id"], "plan_id": submitted["plan_id"], "occurrence_id": submitted["occurrence_id"],
            "request_sha256": job["request_binding"]["request_sha256"], "schedule_sha256": job["request_binding"]["schedule_sha256"],
            "report_sha256": canonical_sha256(report), "output_sha256": output_hash, "ledger_sha256": ledger_hash,
            "reason_code": "NATIVE_RENDER_FAILED" if status == "FAILED" else None,
            "native_error": report.get("error") if status == "FAILED" else None,
            "publication_status": "LOCAL_VALIDATION", "evidence_refs": [f"release:{bundle.release_sha256}"] + ([f"render-ledger:{ledger_hash}"] if ledger_hash else [])}


def _document(bundle: PublishedBundle, names: tuple[str, ...]) -> tuple[Any, str]:
    for name in names:
        if name in bundle.objects:
            return bundle.read_json(name), name
    raise PublishedBundleError("OBJECT_NOT_AVAILABLE", f"none of the supported objects are released: {names}")


def _claim_legal(
    claim_id: str,
    by_id: Mapping[str, Mapping[str, Any]],
    memo: dict[str, bool],
    visiting: set[str],
) -> bool:
    if claim_id in memo:
        return memo[claim_id]
    if claim_id in visiting:
        return False
    claim = by_id.get(claim_id)
    if claim is None:
        return False
    visiting.add(claim_id)
    refs = claim.get("evidence_refs")
    legal = (
        claim.get("status") in {"active", "degraded"}
        and claim.get("display_policy") in {"show", "show_with_limit"}
        and not (claim.get("status") == "degraded" and claim.get("display_policy") != "show_with_limit")
        and isinstance(refs, list)
        and bool(refs)
        and not any(_future_evidence(ref, _catalog_as_of(claim.get("as_of"))) for ref in refs)
    )
    dependencies = claim.get("dependency_claim_ids") or []
    if not isinstance(dependencies, list):
        legal = False
    if legal:
        for dependency_id in dependencies:
            dependency = by_id.get(dependency_id)
            if (
                dependency is None
                or dependency.get("status") != "active"
                or dependency.get("display_policy") != "show"
                or not _claim_legal(str(dependency_id), by_id, memo, visiting)
            ):
                legal = False
                break
    visiting.remove(claim_id)
    memo[claim_id] = legal
    return legal


def _catalog_as_of(value: Any) -> dict[str, Any]:
    """Only normalize aliases for listing; exact compile still gates every frame."""
    ref = dict(value) if isinstance(value, Mapping) else {}
    pts = ref.get("source_pts_seconds", ref.get("source_t_s", -1))
    ref["source_pts_seconds"] = pts if isinstance(pts, (int, float)) and not isinstance(pts, bool) and math.isfinite(pts) else -1
    index = ref.get("source_frame_index", -1)
    ref["source_frame_index"] = index if isinstance(index, int) and not isinstance(index, bool) else -1
    ref["seg_id"] = str(ref.get("seg_id", ""))
    ref.setdefault("run_id", None)
    ref.setdefault("revision", None)
    return ref


def _catalog(bundle: PublishedBundle) -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]]]:
    graph, _ = _document(bundle, ("claim_graph.json", "claims.json"))
    visual, _ = _document(bundle, ("visual_spec.json",))
    if not isinstance(graph, dict) or graph.get("schema") != "claim_graph/v1":
        raise PublishedBundleError("CLAIM_GRAPH_SCHEMA", "released ClaimGraph schema is unsupported")
    if graph.get("state") not in {"PASS", "DEGRADED"}:
        raise PublishedBundleError("CLAIM_GRAPH_STATE", "released ClaimGraph is not displayable")
    if not isinstance(visual, dict) or (visual.get("schema") or visual.get("schema_version")) != "visual_spec/v1":
        raise PublishedBundleError("VISUAL_SPEC_SCHEMA", "released VisualSpec schema is unsupported")
    claims = graph.get("claims")
    if not isinstance(claims, list):
        raise PublishedBundleError("CLAIM_GRAPH_SCHEMA", "released ClaimGraph claims are malformed")
    by_id = {
        str(claim["claim_id"]): claim
        for claim in claims
        if isinstance(claim, dict) and isinstance(claim.get("claim_id"), str)
    }
    links: dict[str, dict[str, set[str]]] = {}
    occurrences = visual.get("occurrences")
    if isinstance(occurrences, list):
        for occurrence in occurrences:
            if not isinstance(occurrence, dict) or not isinstance(occurrence.get("occurrence_id"), str):
                continue
            for layer in occurrence.get("layers") or []:
                if not isinstance(layer, dict):
                    continue
                semantic = layer.get("semantic_type") or layer.get("type")
                claim_id = layer.get("claim_id")
                if semantic in _SEMANTICS and claim_id in by_id:
                    row = links.setdefault(str(claim_id), {"semantic_types": set(), "occurrence_ids": set()})
                    row["semantic_types"].add(str(semantic))
                    row["occurrence_ids"].add(str(occurrence["occurrence_id"]))
    else:
        for layer in visual.get("layers") or []:
            if isinstance(layer, dict):
                semantic = layer.get("semantic_type") or layer.get("type")
                claim_id = layer.get("claim_id")
                if semantic in _SEMANTICS and claim_id in by_id:
                    row = links.setdefault(str(claim_id), {"semantic_types": set(), "occurrence_ids": set()})
                    row["semantic_types"].add(str(semantic))
                    timeline = visual.get("timeline") or {}
                    if isinstance(timeline.get("occurrence_id"), str):
                        row["occurrence_ids"].add(timeline["occurrence_id"])
    memo: dict[str, bool] = {}
    rows = []
    for claim_id in sorted(links):
        if not _claim_legal(claim_id, by_id, memo, set()):
            continue
        claim = by_id[claim_id]
        rows.append({
            "claim_id": claim_id,
            "kind": claim.get("kind"),
            "status": claim.get("status"),
            "display_policy": claim.get("display_policy"),
            "semantic_types": sorted(links[claim_id]["semantic_types"]),
            "occurrence_ids": sorted(links[claim_id]["occurrence_ids"]),
            "evidence_ref_count": len(claim.get("evidence_refs") or []),
        })
    return graph, visual, rows


def _select_occurrence(visual: Mapping[str, Any], occurrence_id: str) -> tuple[str, list[Mapping[str, Any]]]:
    occurrences = visual.get("occurrences")
    if isinstance(occurrences, list):
        candidates = [row for row in occurrences if isinstance(row, Mapping)]
        if occurrence_id:
            candidates = [row for row in candidates if row.get("occurrence_id") == occurrence_id]
        else:
            freezes = [row for row in candidates if row.get("presentation") == "freeze"]
            candidates = freezes[:1]
        if len(candidates) != 1:
            raise PublishedBundleError("OCCURRENCE_NOT_AVAILABLE", "occurrence does not identify exactly one released view")
        selected = candidates[0]
        layers = selected.get("layers")
        if not isinstance(layers, list):
            raise PublishedBundleError("VISUAL_SPEC_SCHEMA", "occurrence layers are malformed")
        return str(selected.get("occurrence_id")), [row for row in layers if isinstance(row, Mapping)]
    timeline = visual.get("timeline")
    layers = visual.get("layers")
    if not isinstance(timeline, Mapping) or not isinstance(layers, list):
        raise PublishedBundleError("VISUAL_SPEC_SCHEMA", "VisualSpec has no selectable occurrence")
    selected_id = str(timeline.get("occurrence_id") or "")
    if occurrence_id and occurrence_id != selected_id:
        raise PublishedBundleError("OCCURRENCE_NOT_AVAILABLE", "occurrence is absent")
    return selected_id, [row for row in layers if isinstance(row, Mapping)]


def _record_frame(record: Mapping[str, Any]) -> int | None:
    value = record.get("source_frame_index")
    if value is None and isinstance(record.get("state_ref"), Mapping):
        value = record["state_ref"].get("source_frame_index")
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def _find_record(rows: list[dict[str, Any]], frame: int) -> dict[str, Any] | None:
    matches = [row for row in rows if _record_frame(row) == frame]
    return matches[0] if len(matches) == 1 else None


def _rows(bundle: PublishedBundle, names: tuple[str, ...]) -> list[dict[str, Any]]:
    for name in names:
        if name not in bundle.objects:
            continue
        if name.endswith(".jsonl"):
            return bundle.read_jsonl(name)
        value = bundle.read_json(name)
        if isinstance(value, list):
            return [row for row in value if isinstance(row, dict)]
        if isinstance(value, dict):
            for key in ("frames", "records", "items", "bindings"):
                if isinstance(value.get(key), list):
                    return [row for row in value[key] if isinstance(row, dict)]
            return [value]
    return []


def _frame_inputs(bundle: PublishedBundle, frame: int) -> dict[str, Any]:
    inputs = _load_frame_inputs(bundle, frame)
    allowed = {obj.path.resolve() for obj in bundle.objects.values()}
    masks = inputs.get("mask_refs") or []
    if not isinstance(masks, list):
        raise PublishedBundleError("GRAPHICS_INPUT_SCHEMA", "mask refs must be an array")
    for mask in masks:
        if isinstance(mask, Mapping) and mask.get("path") is not None:
            raw = mask["path"]
            if not isinstance(raw, str) or Path(raw).resolve() not in allowed:
                raise PublishedBundleError("UNSAFE_RELEASE_PATH", "compiler mask path is not a released object")
    _timestamp_proof_object(bundle, inputs["source_ref"])
    return inputs


def _timestamp_proof_object(bundle: PublishedBundle, source_ref: Mapping[str, Any]) -> str | None:
    """Bind local legacy timestamp precision evidence to immutable object bytes."""
    bridge = source_ref.get("timestamp_bridge")
    if bridge is None:
        return None
    if not isinstance(bridge, Mapping) or not isinstance(bridge.get("evidence_ref"), str):
        raise PublishedBundleError("GRAPHICS_INPUT_SCHEMA", "timestamp bridge evidence is malformed")
    object_ref, separator, suffix = bridge["evidence_ref"].partition("#/frames/source_frame_index=")
    frame = source_ref.get("source_frame_index")
    if not separator or suffix != str(frame):
        raise PublishedBundleError("GRAPHICS_INPUT_SCHEMA", "timestamp evidence has the wrong frame")
    name = object_ref if object_ref in bundle.objects else next((
        key for key, obj in bundle.objects.items() if obj.path.resolve() == Path(object_ref).resolve()
    ), None)
    if name is None:
        raise PublishedBundleError("UNSAFE_RELEASE_PATH", "timestamp evidence is not a released object")
    if bundle.objects[name].sha256 != bridge.get("evidence_sha256"):
        raise PublishedBundleError("OBJECT_HASH_MISMATCH", "timestamp evidence hash does not match the released object")
    proof = bundle.read_json(name)
    media_sha = source_ref.get("source_sha256") or source_ref.get("video_sha256")
    if not isinstance(proof, Mapping) or proof.get("schema_version") != "nba_media_probe_evidence/v1" or proof.get("source_media_sha256") != media_sha:
        raise PublishedBundleError("GRAPHICS_INPUT_SCHEMA", "timestamp evidence does not bind exact source media")
    rows = proof.get("frames")
    matches = [row for row in rows if isinstance(row, Mapping) and row.get("source_frame_index") == frame] if isinstance(rows, list) else []
    exact = source_ref.get("source_pts_seconds")
    if len(matches) != 1 or matches[0].get("pts_seconds") != exact or bridge.get("exact_source_pts_seconds") != exact:
        raise PublishedBundleError("GRAPHICS_INPUT_SCHEMA", "timestamp evidence lacks its exact source frame/PTS")
    return name


def _load_frame_inputs(bundle: PublishedBundle, frame: int) -> dict[str, Any]:
    if "graphics_inputs.json" in bundle.objects:
        value = bundle.read_json("graphics_inputs.json")
        if not isinstance(value, dict) or value.get("schema_version") != "broadcast_graphics_inputs/v1":
            raise PublishedBundleError("GRAPHICS_INPUT_SCHEMA", "graphics_inputs.json schema is unsupported")
        rows = value.get("frames")
        if not isinstance(rows, list):
            raise PublishedBundleError("GRAPHICS_INPUT_SCHEMA", "graphics input frames are malformed")
        matches = [row for row in rows if isinstance(row, dict) and row.get("source_frame_index") == frame]
        if len(matches) != 1:
            raise PublishedBundleError("FRAME_NOT_AVAILABLE", "requested frame has no exact graphics input record")
        record = matches[0]
        required = {"frame_state", "camera_mapping", "source_ref"}
        if not required.issubset(record):
            raise PublishedBundleError("GRAPHICS_INPUT_SCHEMA", "graphics input record is incomplete")
        return {
            "frame_state": record["frame_state"],
            "camera_mapping": record["camera_mapping"],
            "source_ref": record["source_ref"],
            "identity_evidence": record.get("identity_evidence"),
            "mask_refs": record.get("mask_refs") or [],
        }
    frame_state = _find_record(_rows(bundle, ("worldstate.jsonl", "frame_states.jsonl", "worldstate.json")), frame)
    camera = _find_record(_rows(bundle, ("camera_mapping.jsonl", "camera_mappings.jsonl", "camera_mapping.json")), frame)
    source = _find_record(_rows(bundle, ("source_refs.jsonl", "source_ref.json")), frame)
    identity = _find_record(_rows(bundle, ("identity_evidence.jsonl", "identity_evidence.json")), frame)
    masks = [row for row in _rows(bundle, ("mask_refs.jsonl", "mask_refs.json")) if _record_frame(row) == frame]
    if frame_state is None or camera is None or source is None:
        raise PublishedBundleError("FRAME_NOT_AVAILABLE", "requested frame lacks exact FrameState/camera/source bindings")
    return {
        "frame_state": frame_state,
        "camera_mapping": camera,
        "source_ref": source,
        "identity_evidence": identity,
        "mask_refs": masks,
    }


@dataclass
class BroadcastGraphicsRuntime:
    loader: PublishedBundleLoader
    render_worker: RenderWorker | None = None
    plans: dict[str, dict[str, Any]] = field(default_factory=dict)
    jobs: dict[str, dict[str, Any]] = field(default_factory=dict)
    lock: threading.Lock = field(default_factory=threading.Lock)

    def list_visualizable_claims(self, run_id: str, revision: str, occurrence_id: str = "") -> dict[str, Any]:
        try:
            run_id, revision = clean_ref(run_id, "run_id"), clean_ref(revision, "revision")
            occurrence_id = _safe_optional_ref(occurrence_id, "occurrence_id")
            bundle = self.loader.load(run_id, revision)
            _, _, claims = _catalog(bundle)
            if occurrence_id:
                claims = [row for row in claims if occurrence_id in row["occurrence_ids"]]
            return _response(
                "READY", run_id=run_id, revision=revision, occurrence_id=occurrence_id or None,
                claims=claims, release_sha256=bundle.release_sha256,
                evidence_refs=[f"release:{bundle.release_sha256}"],
            )
        except PublishedBundleError as exc:
            return _bundle_error(exc, str(run_id), str(revision))

    def plan_overlay(self, run_id: str, revision: str, occurrence_id: str, plan_mode: str = "evidence_first") -> dict[str, Any]:
        try:
            run_id, revision = clean_ref(run_id, "run_id"), clean_ref(revision, "revision")
            occurrence_id = _safe_optional_ref(occurrence_id, "occurrence_id")
            if plan_mode not in _PLAN_MODES:
                return _response("INVALID_REQUEST", reason_code="PLAN_MODE", allowed=sorted(_PLAN_MODES))
            bundle = self.loader.load(run_id, revision)
            graph, visual, claims = _catalog(bundle)
            selected_id, layers = _select_occurrence(visual, occurrence_id)
            legal = {row["claim_id"] for row in claims if selected_id in row["occurrence_ids"]}
            selected_layers = [
                layer for layer in layers
                if layer.get("claim_id") in legal and (layer.get("semantic_type") or layer.get("type")) in _SEMANTICS
            ]
            if not selected_layers:
                return _response("BLOCKED", run_id=run_id, revision=revision, reason_code="NO_LEGAL_LAYERS")
            semantics = sorted({str(layer.get("semantic_type") or layer.get("type")) for layer in selected_layers})
            claim_ids = sorted({str(layer["claim_id"]) for layer in selected_layers})
            payload = {
                "run_id": run_id,
                "revision": revision,
                "occurrence_id": selected_id,
                "plan_mode": plan_mode,
                "style_preset": _PLAN_MODES[plan_mode],
                "claim_ids": claim_ids,
                "semantic_types": semantics,
                "pointer_sha256": bundle.pointer_sha256,
                "release_sha256": bundle.release_sha256,
                "claim_graph_sha256": canonical_sha256(graph),
                "visual_spec_sha256": canonical_sha256(visual),
            }
            plan_id = "plan-" + canonical_sha256(payload)[:32]
            stored = {**payload, "plan_id": plan_id}
            with self.lock:
                self.plans[plan_id] = stored
            return _response(
                "READY", plan_id=plan_id, run_id=run_id, revision=revision,
                occurrence_id=selected_id, claim_ids=claim_ids, semantic_types=semantics,
                style_preset=payload["style_preset"], evidence_refs=[f"release:{bundle.release_sha256}"],
            )
        except PublishedBundleError as exc:
            return _bundle_error(exc, str(run_id), str(revision))

    def _plan_and_bundle(self, run_id: str, revision: str, plan_id: str) -> tuple[dict[str, Any], PublishedBundle]:
        run_id, revision = clean_ref(run_id, "run_id"), clean_ref(revision, "revision")
        plan_id = clean_ref(plan_id, "plan_id")
        with self.lock:
            plan = self.plans.get(plan_id)
        if plan is None:
            raise PublishedBundleError("PLAN_NOT_AVAILABLE", "plan is absent from this process")
        if plan["run_id"] != run_id or plan["revision"] != revision:
            raise PublishedBundleError("PLAN_VERSION_MISMATCH", "plan identity does not match request")
        bundle = self.loader.load(run_id, revision)
        if bundle.pointer_sha256 != plan["pointer_sha256"] or bundle.release_sha256 != plan["release_sha256"]:
            raise PublishedBundleError("POINTER_CHANGED", "published revision changed after planning")
        graph, visual, _ = _catalog(bundle)
        if canonical_sha256(graph) != plan["claim_graph_sha256"] or canonical_sha256(visual) != plan["visual_spec_sha256"]:
            raise PublishedBundleError("OBJECT_CHANGED", "claim or visual input changed after planning")
        return plan, bundle

    def preview_overlay(
        self, run_id: str, revision: str, plan_id: str, source_frame_index: int,
        preview_mode: str = "metadata",
    ) -> dict[str, Any]:
        try:
            if isinstance(source_frame_index, bool) or not isinstance(source_frame_index, int) or source_frame_index < 0:
                return _response("INVALID_REQUEST", reason_code="SOURCE_FRAME_INDEX")
            if preview_mode not in {"metadata", "contract"}:
                return _response("INVALID_REQUEST", reason_code="PREVIEW_MODE", allowed=["contract", "metadata"])
            plan, bundle = self._plan_and_bundle(run_id, revision, plan_id)
            graph, visual, _ = _catalog(bundle)
            inputs = _frame_inputs(bundle, source_frame_index)
            spec = compile_graphics_spec(
                visual, graph, inputs["frame_state"], inputs["camera_mapping"],
                identity_evidence=inputs.get("identity_evidence"),
                style_preset=plan["style_preset"],
                timeline={"occurrence_id": plan["occurrence_id"]},
                source_ref=inputs["source_ref"],
                mask_refs=inputs.get("mask_refs"),
            )
            reasons: dict[str, int] = {}
            for row in spec["skipped"]:
                reason = str(row["reason_code"])
                reasons[reason] = reasons.get(reason, 0) + 1
            status = "READY" if spec["layers"] else "BLOCKED"
            return _response(
                status, run_id=run_id, revision=revision, plan_id=plan_id,
                source_frame_index=source_frame_index,
                graphics_spec_sha256=spec["hashes"]["graphics_spec_sha256"],
                visible_layer_count=len(spec["layers"]), skipped_layer_count=len(spec["skipped"]),
                skipped_by_reason=reasons, publication_status=spec["publication_status"],
                evidence_refs=[f"release:{bundle.release_sha256}"],
            )
        except PublishedBundleError as exc:
            return _bundle_error(exc, str(run_id), str(revision))
        except GraphicsSpecValidationError as exc:
            return _response("BLOCKED", run_id=run_id, revision=revision, reason_code=exc.code, field=exc.path)

    def render_approved_episode(
        self, run_id: str, revision: str, plan_id: str, render_profile: str = "broadcast_clean"
    ) -> dict[str, Any]:
        try:
            if render_profile not in _RENDER_PROFILES:
                return _response("INVALID_REQUEST", reason_code="RENDER_PROFILE", allowed=sorted(_RENDER_PROFILES))
            plan, bundle = self._plan_and_bundle(run_id, revision, plan_id)
            if _RENDER_PROFILES[render_profile] != plan["style_preset"]:
                return _response("BLOCKED", reason_code="RENDER_PROFILE_PLAN_MISMATCH")
            if self.render_worker is None:
                return _response(
                    "NOT_AVAILABLE", run_id=run_id, revision=revision,
                    reason_code="RENDER_WORKER_NOT_CONFIGURED", evidence_refs=[],
                )
            request = {
                "schema_version": "broadcast_graphics_render_request/v1",
                "run_id": run_id,
                "revision": revision,
                "plan_id": plan_id,
                "occurrence_id": plan["occurrence_id"],
                "render_profile": render_profile,
                "pointer_sha256": bundle.pointer_sha256,
                "release_sha256": bundle.release_sha256,
                "claim_graph_sha256": plan["claim_graph_sha256"],
                "visual_spec_sha256": plan["visual_spec_sha256"],
            }
            result = self.render_worker.submit(request)
            if isinstance(result, Mapping) and result.get("status") in _JOB_STATES:
                job_id = clean_ref(result.get("job_id"), "job_id")
                with self.lock:
                    if job_id in self.jobs:
                        raise PublishedBundleError("JOB_BINDING_MISMATCH", "render worker reused a job id")
                    self.jobs[job_id] = dict(request)
            return self._worker_result(result, run_id, revision, plan_id)
        except PublishedBundleError as exc:
            return _bundle_error(exc, str(run_id), str(revision))
        except GraphicsSpecValidationError as exc:
            return _response("BLOCKED", run_id=run_id, revision=revision, reason_code=exc.code, field=exc.path)
        except Exception:
            return _response("FAILED", run_id=run_id, revision=revision, reason_code="RENDER_WORKER_ERROR")

    def inspect_render_report(self, run_id: str, revision: str, job_id: str) -> dict[str, Any]:
        try:
            run_id, revision = clean_ref(run_id, "run_id"), clean_ref(revision, "revision")
            job_id = clean_ref(job_id, "job_id")
            with self.lock:
                submitted = self.jobs.get(job_id)
            if submitted is None:
                return _response("NOT_AVAILABLE", run_id=run_id, revision=revision, reason_code="JOB_NOT_AVAILABLE")
            if (submitted["run_id"], submitted["revision"]) != (run_id, revision):
                raise PublishedBundleError("JOB_VERSION_MISMATCH", "job identity does not match requested view")
            bundle = self.loader.load(run_id, revision)
            if submitted["pointer_sha256"] != bundle.pointer_sha256 or submitted["release_sha256"] != bundle.release_sha256:
                raise PublishedBundleError("POINTER_CHANGED", "published pointer or release changed after submission")
            if self.render_worker is None:
                return _response("NOT_AVAILABLE", run_id=run_id, revision=revision, reason_code="RENDER_WORKER_NOT_CONFIGURED")
            result = self.render_worker.inspect({
                "schema_version": "broadcast_graphics_report_request/v1",
                "run_id": run_id,
                "revision": revision,
                "job_id": job_id,
                "pointer_sha256": bundle.pointer_sha256,
                "release_sha256": bundle.release_sha256,
            })
            if not isinstance(result, Mapping) or result.get("job_id") != job_id:
                raise PublishedBundleError("JOB_BINDING_MISMATCH", "worker inspected a different job")
            return self._worker_result(result, run_id, revision, None)
        except PublishedBundleError as exc:
            return _bundle_error(exc, str(run_id), str(revision))
        except Exception:
            return _response("FAILED", run_id=run_id, revision=revision, reason_code="RENDER_WORKER_ERROR")

    @staticmethod
    def _worker_result(
        result: Mapping[str, Any], run_id: str, revision: str, plan_id: str | None
    ) -> dict[str, Any]:
        if not isinstance(result, Mapping) or result.get("status") not in _JOB_STATES:
            return _response("FAILED", run_id=run_id, revision=revision, reason_code="INVALID_WORKER_RESPONSE")
        if result.get("run_id") != run_id or result.get("revision") != revision:
            return _response("FAILED", run_id=run_id, revision=revision, reason_code="WORKER_VERSION_MISMATCH")
        output = {
            "run_id": run_id,
            "revision": revision,
            "job_id": result.get("job_id"),
            "reason_code": result.get("reason_code"),
            "report_sha256": result.get("report_sha256"),
            "evidence_refs": list(result.get("evidence_refs") or []),
        }
        for key in ("native_status", "request_sha256", "schedule_sha256", "output_sha256", "ledger_sha256", "publication_status", "occurrence_id", "native_error"):
            if key in result:
                output[key] = result[key]
        if plan_id is not None:
            output["plan_id"] = plan_id
        return _response(str(result["status"]), **output)


_runtime_lock = threading.Lock()
_runtime: BroadcastGraphicsRuntime | None = None
_runtime_root: str | None = None
_runtime_job_root: str | None = None
_runtime_explicit = False


def configure_runtime(
    *, published_root: str | os.PathLike[str] | None = None,
    render_worker: RenderWorker | None = None,
    native_worker: Any | None = None,
    render_artifact_root: str | os.PathLike[str] | None = None,
) -> BroadcastGraphicsRuntime:
    """Process setup hook.  This function is intentionally not an Agent tool."""

    global _runtime, _runtime_root, _runtime_explicit
    root = str(published_root) if published_root is not None else (os.environ.get("NBAWS_PUBLISHED_ROOT") or None)
    if render_worker is not None and native_worker is not None:
        raise ValueError("configure exactly one render worker interface")
    loader = PublishedBundleLoader(root)
    if native_worker is not None:
        if render_artifact_root is None:
            raise ValueError("native dispatcher requires a process-configured render_artifact_root")
        render_worker = NativeRenderDispatcher(loader, native_worker, render_artifact_root)
    with _runtime_lock:
        _runtime = BroadcastGraphicsRuntime(loader, render_worker)
        _runtime_root = root
        _runtime_explicit = True
        return _runtime


def _current_runtime() -> BroadcastGraphicsRuntime:
    global _runtime, _runtime_root, _runtime_job_root
    root = os.environ.get("NBAWS_PUBLISHED_ROOT") or None
    job_root = os.environ.get("NBAWS_GRAPHICS_JOB_ROOT") or None
    with _runtime_lock:
        if _runtime is None or (not _runtime_explicit and (root, job_root) != (_runtime_root, _runtime_job_root)):
            loader = PublishedBundleLoader(root)
            worker = None
            if root and job_root:
                from .render_worker import RenderWorker as NativeWorker
                worker = NativeRenderDispatcher(loader, NativeWorker(report_root=Path(job_root) / "reports"), Path(job_root) / "dispatches")
            _runtime = BroadcastGraphicsRuntime(loader, worker)
            _runtime_root = root
            _runtime_job_root = job_root
        return _runtime


def list_visualizable_claims(run_id: str, revision: str, occurrence_id: str = "") -> dict[str, Any]:
    return _current_runtime().list_visualizable_claims(run_id, revision, occurrence_id)


def plan_overlay(run_id: str, revision: str, occurrence_id: str, plan_mode: str = "evidence_first") -> dict[str, Any]:
    return _current_runtime().plan_overlay(run_id, revision, occurrence_id, plan_mode)


def preview_overlay(
    run_id: str, revision: str, plan_id: str, source_frame_index: int, preview_mode: str = "metadata"
) -> dict[str, Any]:
    return _current_runtime().preview_overlay(run_id, revision, plan_id, source_frame_index, preview_mode)


def render_approved_episode(
    run_id: str, revision: str, plan_id: str, render_profile: str = "broadcast_clean"
) -> dict[str, Any]:
    return _current_runtime().render_approved_episode(run_id, revision, plan_id, render_profile)


def inspect_render_report(run_id: str, revision: str, job_id: str) -> dict[str, Any]:
    return _current_runtime().inspect_render_report(run_id, revision, job_id)


__all__ = [
    "BroadcastGraphicsRuntime", "NativeRenderDispatcher", "RenderWorker", "TOOL_SCHEMA", "configure_runtime",
    "inspect_render_report", "list_visualizable_claims", "plan_overlay",
    "preview_overlay", "render_approved_episode",
]
