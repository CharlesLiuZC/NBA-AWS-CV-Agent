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


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def b64_checksum(data: bytes) -> str:
    """S3 put_object ChecksumSHA256 参数(base64 编码)。"""
    return base64.b64encode(hashlib.sha256(data).digest()).decode()


def _jload(data: bytes):
    return json.loads(data.decode("utf-8"))


def claim_gate(bundle: dict) -> dict:
    """ClaimGate 结果: claim 状态统计 + 跨产物 sha256 引用核验。

    只核验已声明引用,不重算任何语义(话语纪律: 机器只做绑定校验)。
    """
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

    wr = _jload(bundle["window_race.json"][0])
    add_check(
        "envelope_count_vs_claim_graph",
        claims_doc.get("summary", {}).get("envelope_count"),
        len(wr.get("envelopes", [])),
    )

    verdict_counts: dict[str, int] = {}
    for e in wr.get("envelopes", []):
        v = e.get("verdict", "unknown")
        verdict_counts[v] = verdict_counts.get(v, 0) + 1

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
    gate = claim_gate(bundle)
    objects = [
        {"name": name, "key": f"{artifact_prefix}/{name}", "sha256": sha, "bytes": len(data)}
        for name, (data, sha) in bundle.items()
    ]
    release = {
        "schema": "runbundle_release/v1",
        "run_id": run_id,
        "revision": revision,
        "artifact_prefix": artifact_prefix,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "immutable": True,
        "manifest_sha256": bundle["manifest.json"][1],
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
    if not force:
        params["IfNoneMatch"] = "*"
    try:
        resp = s3.put_object(**params)
    except s3.exceptions.ClientError as exc:  # noqa: UP038
        code = (exc.response.get("Error") or {}).get("Code", "")
        if code in ("PreconditionFailed", "ConditionalRequestConflict"):
            raise RuntimeError(
                f"CONFLICT: s3://{bucket}/{key} 已存在(immutable,If-None-Match:* 拒绝覆盖)。"
                f"换 revision 目录发布,或显式 --force(需人工确认)。"
            ) from exc
        raise
    return {"key": key, "etag": (resp.get("ETag") or "").strip('"')}


def assemble(bucket: str | None, run_id: str, revision: str, prefix: str,
             force: bool = False, dry_run: bool = False, out_dir: Path | None = None) -> dict:
    bundle = load_bundle()
    release_body, gate = build_release(run_id, revision, prefix, bundle)
    gate_state = gate["state"]

    plan = {
        "bucket": bucket or "(dry-run)",
        "prefix": prefix,
        "objects": [
            {"name": name, "key": f"{prefix}/{name}", "sha256": sha, "bytes": len(data)}
            for name, (data, sha) in bundle.items()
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
