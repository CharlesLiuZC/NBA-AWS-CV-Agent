# -*- coding: utf-8 -*-
"""RunBundle 组装器(七步令第③步 1/2)。

从 artifacts/gold/episode_houdal_0201/ 收集 T3-T6 全量产物,组装为不可变 RunBundle 并发布到 S3:

    s3://{bucket}/awsbatch/runs/ep_houdal_0201/r0001/
        manifest.json         (T0 episode manifest,原样拷贝)
        window_race.json      (T3 WindowRace 包络)
        claims.json           (T4 claim_graph.json,发布名规范化为 claims.json)
        visual_spec.json      (T5 渲染合同)
        commentary_plan.json  (T6 解说计划)
        release.json          (release manifest: 每对象 sha256 + ClaimGate 结果 + 时间戳)

发布顺序遵循 docs/specs/2026-10-06-P0复核与赛事服务架构升级方案.md §11:
先写全部不可变对象(每对象带 If-None-Match:* 防覆盖 + ChecksumSHA256 完整性),
再写 immutable release.json;published/current.json 指针由 publish/pointer.py 单独条件切换。

纪律: 五个源产物只读,本模块不修改任何 artifacts/ 或 claims/ 下内容。
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
EPISODE_DIR = REPO_ROOT / "artifacts" / "gold" / "episode_houdal_0201"

# 发布名 -> (源文件, 是否允许缺失)
BUNDLE_SOURCES = {
    "manifest.json": EPISODE_DIR / "manifest.json",
    "window_race.json": EPISODE_DIR / "window_race.json",
    "claims.json": REPO_ROOT / "claims" / "claim_graph.json",
    "visual_spec.json": EPISODE_DIR / "visual_spec.json",
    "commentary_plan.json": EPISODE_DIR / "commentary_plan.json",
}

DEFAULT_PREFIX = "awsbatch/runs/ep_houdal_0201/r0001"
IMMUTABLE_CACHE_CONTROL = "public,max-age=31536000,immutable"
REQUIRED_BUNDLE_OBJECTS = tuple(BUNDLE_SOURCES)


class ReleaseValidationError(ValueError):
    """Published release metadata or object bytes failed validation."""


class ImmutableConflict(RuntimeError):
    """An immutable key already contains different bytes or an unsafe state."""


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def b64_checksum(data: bytes) -> str:
    """S3 put_object ChecksumSHA256 参数(base64 编码)。"""
    return base64.b64encode(hashlib.sha256(data).digest()).decode()


def _jload(data: bytes):
    return json.loads(data.decode("utf-8"))


def _bundle_entries(bundle: dict) -> dict[str, tuple[bytes, str]]:
    if not isinstance(bundle, dict):
        raise ReleaseValidationError("bundle must be an object")
    missing = [name for name in REQUIRED_BUNDLE_OBJECTS if name not in bundle]
    if missing:
        raise ReleaseValidationError("missing objects: %s" % ", ".join(missing))
    for name, value in bundle.items():
        if not isinstance(value, tuple) or len(value) != 2:
            raise ReleaseValidationError("%s must be (bytes, sha256)" % name)
        data, declared = value
        if not isinstance(data, bytes):
            raise ReleaseValidationError("%s body must be bytes" % name)
        if not isinstance(declared, str) or len(declared) != 64:
            raise ReleaseValidationError("%s sha256 must be 64 lowercase hex" % name)
    return bundle


def claim_gate(bundle: dict) -> dict:
    """ClaimGate 结果: claim 状态统计 + 跨产物 sha256 引用核验。

    只核验已声明引用,不重算任何语义(话语纪律: 机器只做绑定校验)。
    """
    _bundle_entries(bundle)
    claims_doc = _jload(bundle["claims.json"][0])
    visual = _jload(bundle["visual_spec.json"][0])
    plan = _jload(bundle["commentary_plan.json"][0])
    claims = claims_doc.get("claims", [])

    by_status: dict[str, int] = {}
    by_display: dict[str, int] = {}
    for c in claims:
        by_status[c.get("status", "unknown")] = by_status.get(c.get("status", "unknown"), 0) + 1
        dp = c.get("display_policy", "unknown")
        by_display[dp] = by_display.get(dp, 0) + 1

    checks = []

    def add_check(name: str, expected, actual):
        checks.append({"check": name, "expected": expected, "actual": actual, "pass": expected == actual})

    add_check("claim_graph_state", "PASS", claims_doc.get("state"))
    add_check("all_claims_active", len(claims), by_status.get("active", 0))
    add_check("claim_count_positive", True, bool(claims))
    wr = _jload(bundle["window_race.json"][0])
    add_check("envelope_count_positive", True, bool(wr.get("envelopes")))
    add_check("visible_claim_count_positive", True,
              any(c.get("status") == "active" and c.get("display_policy") != "hide"
                  for c in claims))
    ids = [c.get("claim_id") for c in claims]
    add_check("claim_ids_unique", len(ids), len(set(ids)))
    add_check("claim_statuses_allowlisted", True,
              all(c.get("status") in {"active", "withdrawn", "degraded"} for c in claims))
    add_check("display_policies_allowlisted", True,
              all(c.get("display_policy") in {"show", "show_with_limit", "hide"}
                  for c in claims))
    visible_ids = {c.get("claim_id") for c in claims
                   if c.get("status") == "active" and c.get("display_policy") != "hide"}
    visual_ids = {layer.get("claim_id") for occ in visual.get("occurrences", [])
                  for layer in occ.get("layers", []) if layer.get("claim_id")}
    plan_ids = {line.get("claim_id") for line in plan.get("lines", []) if line.get("claim_id")}
    add_check("visual_claim_refs_visible", True, visual_ids <= visible_ids)
    add_check("commentary_claim_refs_visible", True, plan_ids <= visible_ids)
    add_check("plan_gate_pass", "PASS",
              (plan.get("gates") or {}).get("claimgate_validate_result", {}).get("state"))
    add_check(
        "claims_sha256_vs_visual_spec",
        visual.get("sources", {}).get("claims_sha256"),
        bundle["claims.json"][1],
    )
    add_check(
        "manifest_sha256_vs_visual_spec",
        visual.get("episode_ref", {}).get("manifest_sha256"),
        bundle["manifest.json"][1],
    )
    add_check(
        "manifest_sha256_vs_commentary_plan",
        plan.get("episode_ref", {}).get("manifest_sha256"),
        bundle["manifest.json"][1],
    )
    add_check(
        "window_race_sha256_vs_visual_spec",
        visual.get("sources", {}).get("window_race_sha256"),
        bundle["window_race.json"][1],
    )

    add_check(
        "envelope_count_vs_claim_graph",
        claims_doc.get("summary", {}).get("envelope_count"),
        len(wr.get("envelopes", [])),
    )

    verdict_counts: dict[str, int] = {}
    for e in wr.get("envelopes", []):
        v = e.get("verdict", "unknown")
        verdict_counts[v] = verdict_counts.get(v, 0) + 1

    for name, (data, declared) in bundle.items():
        add_check("declared_sha256_%s" % name, sha256_bytes(data), declared)
    return {
        "state": "PASS" if all(c["pass"] for c in checks) else "FAIL",
        "claim_count": len(claims),
        "active_claims": by_status.get("active", 0),
        "by_status": by_status,
        "by_display_policy": by_display,
        "envelope_verdict_counts": verdict_counts,
        "calibrated_probability": None,
        "checks": checks,
    }


def build_release(run_id: str, revision: str, artifact_prefix: str, bundle: dict) -> tuple[bytes, dict]:
    _bundle_entries(bundle)
    gate = claim_gate(bundle)
    objects = [
        {"name": name, "key": f"{artifact_prefix}/{name}", "sha256": sha256_bytes(data), "bytes": len(data)}
        for name, (data, _declared) in bundle.items()
    ]
    release = {
        "schema": "runbundle_release/v1",
        "run_id": run_id,
        "revision": revision,
        "artifact_prefix": artifact_prefix,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "immutable": True,
        "manifest_sha256": sha256_bytes(bundle["manifest.json"][0]),
        "objects": objects,
        "claim_gate": gate,
    }
    body = (json.dumps(release, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    return body, gate


def load_bundle() -> dict:
    """读取五个源产物(只读),返回 {发布名: (bytes, sha256)}。"""
    bundle: dict[str, tuple[bytes, str]] = {}
    for name, path in BUNDLE_SOURCES.items():
        if not path.exists():
            raise FileNotFoundError(f"缺少源产物: {path}")
        data = path.read_bytes()
        bundle[name] = (data, sha256_bytes(data))
    return bundle


def put_immutable(s3, bucket: str, key: str, data: bytes, force: bool = False) -> dict:
    """写入不可变对象: If-None-Match:* + ChecksumSHA256;已存在则冲突报错,不静默覆盖。"""
    params = {
        "Bucket": bucket,
        "Key": key,
        "Body": data,
        "ContentType": "application/json",
        "CacheControl": IMMUTABLE_CACHE_CONTROL,
        "ChecksumSHA256": b64_checksum(data),
    }
    params["IfNoneMatch"] = "*"
    try:
        resp = s3.put_object(**params)
    except s3.exceptions.ClientError as exc:  # noqa: UP038
        code = (exc.response.get("Error") or {}).get("Code", "")
        if code in ("PreconditionFailed", "ConditionalRequestConflict", "409", "404", "NoSuchKey"):
            try:
                existing = s3.get_object(Bucket=bucket, Key=key)["Body"].read()
            except s3.exceptions.ClientError as read_exc:
                read_code = (read_exc.response.get("Error") or {}).get("Code", "")
                if read_code in ("404", "NoSuchKey", "NotFound"):
                    raise ImmutableConflict(f"immutable key {key}: no current object") from exc
                raise
            if existing == data:
                return {"key": key, "etag": "", "created": False}
            raise ImmutableConflict(f"immutable key {key} already exists; force cannot overwrite") from exc
        raise
    return {"key": key, "etag": (resp.get("ETag") or "").strip('"'), "created": True}


def release_object_entries(release: dict, prefix: str) -> dict[str, dict]:
    if not isinstance(release, dict):
        raise ReleaseValidationError("root must be an object")
    if release.get("schema") != "runbundle_release/v1":
        raise ReleaseValidationError("release schema")
    if not all(release.get(field) for field in ("run_id", "revision", "artifact_prefix")):
        raise ReleaseValidationError("missing pointer fields")
    if release.get("artifact_prefix") != prefix:
        raise ReleaseValidationError("artifact_prefix")
    if release.get("immutable") is not True:
        raise ReleaseValidationError("immutable must be true")
    if not isinstance(release.get("created_at"), str) or not release["created_at"]:
        raise ReleaseValidationError("created_at")
    checks = (release.get("claim_gate") or {}).get("checks")
    if not isinstance(checks, list) or not checks:
        raise ReleaseValidationError("checks must be non-empty")
    if not isinstance(release.get("manifest_sha256"), str) or not re.fullmatch(r"[0-9a-f]{64}", release["manifest_sha256"]):
        raise ReleaseValidationError("manifest_sha256 must be 64 lowercase hex")
    objects = release.get("objects")
    if not isinstance(objects, list) or not objects:
        raise ReleaseValidationError("objects must be a non-empty list")
    entries = {}
    for obj in objects:
        if not isinstance(obj, dict):
            raise ReleaseValidationError("entry must be an object")
        name, key = obj.get("name"), obj.get("key")
        if name in entries or key in {e.get("key") for e in entries.values()}:
            raise ReleaseValidationError("names and keys must be unique")
        if name not in REQUIRED_BUNDLE_OBJECTS:
            raise ReleaseValidationError("invalid release object name")
        if key != f"{prefix}/{name}":
            raise ReleaseValidationError("outside its prefix")
        if not isinstance(obj.get("sha256"), str) or not re.fullmatch(r"[0-9a-f]{64}", obj["sha256"]):
            raise ReleaseValidationError("invalid sha256")
        if not isinstance(obj.get("bytes"), int) or isinstance(obj.get("bytes"), bool) or obj["bytes"] < 0:
            raise ReleaseValidationError("invalid byte count")
        entries[name] = obj
    missing = set(REQUIRED_BUNDLE_OBJECTS) - set(entries)
    if missing:
        raise ReleaseValidationError("missing required objects")
    if entries["manifest.json"]["sha256"] != release["manifest_sha256"]:
        raise ReleaseValidationError("does not match manifest object entry")
    return entries


def validate_release_bundle(release: dict, prefix: str, objects: dict[str, bytes]) -> dict:
    entries = release_object_entries(release, prefix)
    if set(objects) != set(REQUIRED_BUNDLE_OBJECTS):
        missing = set(REQUIRED_BUNDLE_OBJECTS) - set(objects)
        if missing:
            raise ReleaseValidationError("object missing: %s" % sorted(missing)[0])
    bundle = {}
    for name, obj in entries.items():
        data = objects.get(name)
        if data is None:
            raise ReleaseValidationError("object missing: %s" % name)
        actual = sha256_bytes(data)
        if len(data) != obj["bytes"] or actual != obj["sha256"]:
            raise ReleaseValidationError("object verification failed: %s" % name)
        bundle[name] = (data, actual)
    expected_gate = claim_gate(bundle)
    if release.get("claim_gate") != expected_gate:
        raise ReleaseValidationError("recomputed ClaimGate failed: does not match recomputed ClaimGate")
    if release.get("manifest_sha256") != bundle["manifest.json"][1]:
        raise ReleaseValidationError("manifest object entry does not match manifest_sha256")
    return {"run_id": release.get("run_id"), "revision": release.get("revision"),
            "artifact_prefix": release.get("artifact_prefix"),
            "manifest_sha256": bundle["manifest.json"][1]}


def assemble(bucket: str | None, run_id: str, revision: str, prefix: str,
             force: bool = False, dry_run: bool = False, out_dir: Path | None = None) -> dict:
    bundle = load_bundle()
    release_body, gate = build_release(run_id, revision, prefix, bundle)
    gate_state = gate["state"]

    plan = {
        "bucket": bucket or "(dry-run)",
        "prefix": prefix,
        "objects": [
            {"name": name, "key": f"{prefix}/{name}", "sha256": sha256_bytes(data), "bytes": len(data)}
            for name, (data, _declared) in bundle.items()
        ] + [{"name": "release.json", "key": f"{prefix}/release.json",
              "sha256": sha256_bytes(release_body), "bytes": len(release_body)}],
        "claim_gate_state": gate_state,
        "run_id": run_id,
        "revision": revision,
    }
    print(json.dumps(plan, ensure_ascii=False, indent=2))

    if out_dir is not None:
        out_dir.mkdir(parents=True, exist_ok=True)
        for name, (data, _sha) in bundle.items():
            (out_dir / name).write_bytes(data)
        (out_dir / "release.json").write_bytes(release_body)

    if dry_run:
        return plan
    if gate_state != "PASS":
        raise RuntimeError(f"ClaimGate FAIL({gate_state}): 按 §11 发布顺序中止,不写 release,不切指针。")
    if not bucket:
        raise RuntimeError("需要 --bucket(或 --dry-run)。")

    import boto3

    s3 = boto3.session.Session(
        profile_name=os.environ.get("AWS_PROFILE") or None,
        region_name="us-east-1",
    ).client("s3")

    release_key = f"{prefix}/release.json"
    try:
        existing_raw = s3.get_object(Bucket=bucket, Key=release_key)["Body"].read()
    except s3.exceptions.ClientError as exc:  # noqa: UP038
        code = (exc.response.get("Error") or {}).get("Code", "")
        existing_raw = None if code in ("404", "NoSuchKey", "NotFound") else (_ for _ in ()).throw(exc)
    if existing_raw is not None:
        try:
            existing = _jload(existing_raw)
            release_object_entries(existing, prefix)
            objects = {}
            for name in REQUIRED_BUNDLE_OBJECTS:
                objects[name] = s3.get_object(Bucket=bucket, Key=f"{prefix}/{name}")["Body"].read()
            fields = validate_release_bundle(existing, prefix, objects)
        except json.JSONDecodeError as exc:
            raise ReleaseValidationError("invalid release JSON") from exc
        except ReleaseValidationError as exc:
            raise ReleaseValidationError("existing release invalid: %s" % exc) from exc
        if fields["run_id"] != run_id or fields["revision"] != revision:
            raise ImmutableConflict("existing release identity conflicts with requested release")
        plan["release_sha256"] = sha256_bytes(existing_raw)
        return plan

    # §11 顺序: 先全部不可变对象,后 release.json(指针在 pointer.py,不属于本步)
    for name, (data, _sha) in bundle.items():
        resp = put_immutable(s3, bucket, f"{prefix}/{name}", data, force=force)
        print(f"  PUT s3://{bucket}/{prefix}/{name} etag={resp['etag']}")
    resp = put_immutable(s3, bucket, f"{prefix}/release.json", release_body, force=force)
    print(f"  PUT s3://{bucket}/{prefix}/release.json etag={resp['etag']}")
    print(f"OK release.json sha256={sha256_bytes(release_body)} claim_gate={gate_state}")
    plan["release_sha256"] = sha256_bytes(release_body)
    return plan


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="RunBundle 组装并发布到 S3(不可变对象+release.json)")
    ap.add_argument("--bucket", default=None, help="站点桶名")
    ap.add_argument("--run-id", default="ep_houdal_0201")
    ap.add_argument("--revision", default="r0001")
    ap.add_argument("--prefix", default=DEFAULT_PREFIX, help="桶内 artifact prefix")
    ap.add_argument("--force", action="store_true", help="已存在同 key 时允许覆盖(默认拒绝)")
    ap.add_argument("--dry-run", action="store_true", help="只组装打印,不写 S3")
    ap.add_argument("--out-dir", default=None, help="额外把 bundle 落到本地目录(调试)")
    args = ap.parse_args(argv)
    out_dir = Path(args.out_dir) if args.out_dir else None
    assemble(args.bucket, args.run_id, args.revision, args.prefix,
             force=args.force, dry_run=args.dry_run, out_dir=out_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
