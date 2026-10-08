# -*- coding: utf-8 -*-
"""published/current.json 发布指针(七步令第③步核心)。

S3 published/current.json 是唯一发布指针(P0 复核方案 §11):
  - 首次发布用 If-None-Match:*(不存在才能创建);
  - 后续更新用期望 ETag 的 If-Match(并发令牌,失败=冲突,绝不静默覆盖);
  - 内容完整性另用 SHA-256(pointer 内容携带 manifest_sha256);
  - 指针对象 Cache-Control: no-cache(短缓存/revalidate),切换后对 CloudFront
    只做 /published/current.json 的定向 invalidation(不清全站)。

三个 CLI:
  python publish/pointer.py get      --bucket B
  python publish/pointer.py create   --bucket B --run-id .. --revision .. [--artifact-prefix ..] [--manifest-sha256 ..] [--distribution-id ..]
  python publish/pointer.py update   --bucket B --run-id .. --revision .. [--expect-etag ..] [--release-prefix ..]
退出码: 0 成功 / 2 条件写冲突(指针未变,输出当前指针与 ETag) / 3 无指针 / 4 参数或其他错误。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone

POINTER_KEY = "published/current.json"
POINTER_SCHEMA = "published_pointer/v1"
POINTER_CACHE_CONTROL = "no-cache"

EXIT_OK = 0
EXIT_CONFLICT = 2
EXIT_NO_POINTER = 3
EXIT_ERROR = 4


class PointerConflict(RuntimeError):
    """条件写失败: 期望状态与线上不符,本次写入被 S3 拒绝(未产生任何覆盖)。"""

    def __init__(self, message: str, live_etag: str | None = None, live_body: bytes | None = None):
        super().__init__(message)
        self.live_etag = live_etag
        self.live_body = live_body


class PointerMissing(RuntimeError):
    pass


def pointer_body(run_id: str, revision: str, artifact_prefix: str,
                 manifest_sha256: str, published_time: str | None = None) -> bytes:
    body = {
        "schema": POINTER_SCHEMA,
        "run_id": run_id,
        "revision": revision,
        "artifact_prefix": artifact_prefix,
        "published_time": published_time or datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "manifest_sha256": manifest_sha256,
    }
    return (json.dumps(body, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


# ---------------------------------------------------------------- S3 原语(可注入 client,便于条件写单测)

def put_pointer(s3, bucket: str, key: str, body: bytes, if_none_match: str | None = None,
                if_match: str | None = None) -> str:
    """条件写指针,返回新 ETag;条件不满足抛 PointerConflict。"""
    if (if_none_match is None) == (if_match is None):
        raise ValueError("exactly one conditional CAS mode is required")
    if if_none_match is not None and if_none_match != "*":
        raise ValueError("if_none_match must be '*'")
    if if_match is not None and not if_match.strip('"'):
        raise ValueError("if_match must be non-empty")
    params = {
        "Bucket": bucket,
        "Key": key,
        "Body": body,
        "ContentType": "application/json",
        "CacheControl": POINTER_CACHE_CONTROL,
    }
    if if_none_match is not None:
        params["IfNoneMatch"] = if_none_match
    if if_match is not None:
        # 规范为带引号 entity-tag(S3 返回与期望的规范形式);接受带/不带引号输入
        params["IfMatch"] = '"%s"' % if_match.strip('"')
    try:
        resp = s3.put_object(**params)
    except s3.exceptions.ClientError as exc:  # noqa: UP038
        code = (exc.response.get("Error") or {}).get("Code", "")
        if code in ("PreconditionFailed", "ConditionalRequestConflict", "NoSuchKey", "404", "NotFound"):
            live_etag, live_body = None, None
            try:
                got = s3.get_object(Bucket=bucket, Key=key)
                live_etag = (got.get("ETag") or "").strip('"')
                live_body = got["Body"].read()
            except s3.exceptions.ClientError as read_exc:
                read_code = (read_exc.response.get("Error") or {}).get("Code", "")
                if read_code not in ("404", "NoSuchKey", "NotFound"):
                    raise
            raise PointerConflict(
                f"CONFLICT: {key} 条件写被拒(code={code}),未写入。当前指针 ETag={live_etag}",
                live_etag=live_etag, live_body=live_body,
            ) from exc
        raise
    return (resp.get("ETag") or "").strip('"')


def get_pointer(s3, bucket: str, key: str = POINTER_KEY) -> tuple[bytes, str]:
    try:
        got = s3.get_object(Bucket=bucket, Key=key)
    except s3.exceptions.ClientError as exc:  # noqa: UP038
        code = (exc.response.get("Error") or {}).get("Code", "")
        if code in ("404", "NoSuchKey", "NotFound"):
            raise PointerMissing(f"指针不存在: s3://{bucket}/{key}") from exc
        raise
    return got["Body"].read(), (got.get("ETag") or "").strip('"')


def get_object_if_exists(s3, bucket: str, key: str) -> bytes | None:
    try:
        return s3.get_object(Bucket=bucket, Key=key)["Body"].read()
    except s3.exceptions.ClientError as exc:  # noqa: UP038
        code = (exc.response.get("Error") or {}).get("Code", "")
        if code in ("404", "NoSuchKey", "NotFound"):
            return None
        raise


def _load_validated_release(s3, bucket: str, prefix: str) -> dict:
    """Load release.json and all immutable objects, validating bytes before use."""
    from publish import assemble

    release_key = f"{prefix.rstrip('/')}/release.json"
    raw = get_object_if_exists(s3, bucket, release_key)
    if raw is None:
        raise RuntimeError(f"release.json 不存在: s3://{bucket}/{release_key}")
    try:
        release = json.loads(raw)
    except (TypeError, json.JSONDecodeError) as exc:
        raise RuntimeError("release.json 不可解析") from exc
    objects = {}
    for name in assemble.REQUIRED_BUNDLE_OBJECTS:
        data = get_object_if_exists(s3, bucket, f"{prefix.rstrip('/')}/{name}")
        if data is None:
            raise RuntimeError(f"RunBundle 对象不存在: {name}")
        objects[name] = data
    try:
        fields = assemble.validate_release_bundle(release, prefix.rstrip('/'), objects)
    except assemble.ReleaseValidationError as exc:
        raise RuntimeError(str(exc)) from exc
    return {**release, **fields}


def invalidate_path(session, distribution_id: str, paths: list[str]) -> str | None:
    """定向 invalidation(只针对指针/shell,§11 禁止清全站)。"""
    if not distribution_id:
        return None
    cf = session.client("cloudfront")
    resp = cf.create_invalidation(
        DistributionId=distribution_id,
        InvalidationBatch={"Paths": {"Quantity": len(paths), "Items": paths}, "CallerReference":
                           f"pointer-{datetime.now(timezone.utc).timestamp()}"},
    )
    return resp["Invalidation"]["Id"]


# ---------------------------------------------------------------- CLI 动作

def _session(profile: str | None):
    import boto3

    return boto3.session.Session(profile_name=profile or os.environ.get("AWS_PROFILE") or None,
                                 region_name=os.environ.get("AWS_REGION") or "us-east-1")


def _resolve_fields(args, s3=None) -> dict:
    """组装指针字段;--release-prefix 时从已发布 release.json 回填 manifest_sha256。"""
    fields = {
        "run_id": args.run_id,
        "revision": args.revision,
        "artifact_prefix": args.artifact_prefix,
        "manifest_sha256": args.manifest_sha256,
    }
    if args.release_prefix:
        if args.artifact_prefix and args.artifact_prefix.rstrip('/') != args.release_prefix.rstrip('/'):
            raise RuntimeError("CLI fields must point to same validated release (必须指向同一)")
        client = s3 or _session(args.profile).client("s3")
        rel = _load_validated_release(client, args.bucket, args.release_prefix)
        for field in ("run_id", "revision", "artifact_prefix", "manifest_sha256"):
            manual = fields[field]
            if manual is not None and manual != rel.get(field):
                raise RuntimeError("CLI fields must point to same validated release (必须指向同一)")
            fields[field] = rel.get(field) or manual
    elif s3 is not None:
        if not args.artifact_prefix:
            raise RuntimeError("缺少 --release-prefix")
        rel = _load_validated_release(s3, args.bucket, args.artifact_prefix)
        for field in ("run_id", "revision", "artifact_prefix", "manifest_sha256"):
            manual = fields[field]
            if manual is not None and manual != rel.get(field):
                raise RuntimeError("CLI fields must point to same validated release (必须指向同一)")
            fields[field] = rel.get(field) or manual
    if not all([fields["run_id"], fields["revision"], fields["artifact_prefix"], fields["manifest_sha256"]]):
        raise RuntimeError("缺少必填字段: --run-id/--revision/--artifact-prefix/--manifest-sha256 或 --release-prefix")
    return fields


def _print_conflict(exc: PointerConflict) -> None:
    print(f"[CONFLICT] {exc}")
    if exc.live_body:
        try:
            print("当前指针内容:")
            print(exc.live_body.decode("utf-8"))
        except UnicodeDecodeError:
            pass
    print("已拒绝写入(不静默覆盖)。请先 get 确认线上指针,再带正确 --expect-etag 或改用 create。")
    print("如确认要强制接管,需人工决策后显式传入 --force(仅 update,仍要求 ETag)。")


def cmd_get(args) -> int:
    s3 = _session(args.profile).client("s3")
    try:
        body, etag = get_pointer(s3, args.bucket)
    except PointerMissing as exc:
        print(f"[NO_POINTER] {exc}")
        return EXIT_NO_POINTER
    print(f"ETag: {etag}")
    print(body.decode("utf-8"))
    return EXIT_OK


def cmd_create(args) -> int:
    fields = _resolve_fields(args)
    body = pointer_body(published_time=args.published_time, **fields)
    s3 = _session(args.profile).client("s3")
    try:
        etag = put_pointer(s3, args.bucket, POINTER_KEY, body, if_none_match="*")
    except PointerConflict as exc:
        _print_conflict(exc)
        return EXIT_CONFLICT
    print(f"OK 首次发布指针 s3://{args.bucket}/{POINTER_KEY} ETag={etag}")
    print(body.decode("utf-8"))
    if args.distribution_id:
        inv = invalidate_path(_session(args.profile), args.distribution_id, ["/" + POINTER_KEY, "/index.html"])
        print(f"invalidation: {inv}")
    return EXIT_OK


def cmd_update(args) -> int:
    s3 = _session(args.profile).client("s3")
    # 期望 ETag: 显式指定,否则取当前线上 ETag(读-改-写仍受 If-Match 保护,并发窗口内他写则失败)
    if args.expect_etag:
        expected = args.expect_etag.strip('"')
    else:
        try:
            _, expected = get_pointer(s3, args.bucket)
        except PointerMissing:
            print("[NO_POINTER] 指针尚不存在,应使用 create(If-None-Match:*)而非 update。")
            return EXIT_NO_POINTER
    fields = _resolve_fields(args, s3)
    body = pointer_body(published_time=args.published_time, **fields)
    try:
        etag = put_pointer(s3, args.bucket, POINTER_KEY, body, if_match=expected)
    except PointerConflict as exc:
        _print_conflict(exc)
        return EXIT_CONFLICT
    print(f"OK 指针已条件切换 -> {fields['revision']}  ETag={expected} -> {etag}")
    print(body.decode("utf-8"))
    if args.distribution_id:
        inv = invalidate_path(_session(args.profile), args.distribution_id, ["/" + POINTER_KEY, "/index.html"])
        print(f"invalidation: {inv}")
    return EXIT_OK


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="published/current.json 条件发布指针(create/update/get)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p):
        p.add_argument("--bucket", required=True)
        p.add_argument("--profile", default=None, help="AWS profile(默认 AWS_PROFILE/nba)")
        p.add_argument("--distribution-id", default=None, help="可选: 切换后对 /published/current.json 定向 invalidation")

    p = sub.add_parser("get", help="读取当前指针与 ETag")
    common(p)

    p = sub.add_parser("create", help="首次发布(If-None-Match:*,已存在则冲突退出)")
    common(p)
    p.add_argument("--run-id", default=None)
    p.add_argument("--revision", default=None)
    p.add_argument("--artifact-prefix", default=None)
    p.add_argument("--manifest-sha256", default=None)
    p.add_argument("--release-prefix", default=None, help="从该 prefix 的 release.json 回填四个字段")
    p.add_argument("--published-time", default=None)

    p = sub.add_parser("update", help="条件更新(If-Match 期望 ETag,冲突则拒绝)")
    common(p)
    p.add_argument("--run-id", default=None)
    p.add_argument("--revision", default=None)
    p.add_argument("--artifact-prefix", default=None)
    p.add_argument("--manifest-sha256", default=None)
    p.add_argument("--release-prefix", default=None)
    p.add_argument("--published-time", default=None)
    p.add_argument("--expect-etag", default=None, help="显式期望 ETag(缺省=当前线上 ETag)")

    args = ap.parse_args(argv)
    try:
        return {"get": cmd_get, "create": cmd_create, "update": cmd_update}[args.cmd](args)
    except (PointerMissing, RuntimeError) as exc:
        print(f"[ERROR] {exc}")
        return EXIT_ERROR


if __name__ == "__main__":
    sys.exit(main())
