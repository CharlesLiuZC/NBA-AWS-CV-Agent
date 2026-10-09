"""Read an immutable, hash-bound local mirror of a published RunBundle.

The model supplies only ``run_id`` and ``revision``.  The filesystem root is a
process setting (``NBAWS_PUBLISHED_ROOT``) and every path is taken from the
publisher's signed-by-hash release metadata, never from a tool request.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any


_SAFE_TOKEN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,179}$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class PublishedBundleError(RuntimeError):
    def __init__(self, code: str, message: str):
        self.code = code
        self.message = message
        super().__init__(f"[{code}] {message}")


def clean_ref(value: Any, name: str) -> str:
    if not isinstance(value, str) or not _SAFE_TOKEN.fullmatch(value):
        raise PublishedBundleError("INVALID_REFERENCE", f"{name} is not a safe immutable reference")
    return value


def _json_bytes(path: Path, code: str) -> tuple[bytes, dict[str, Any]]:
    try:
        body = path.read_bytes()
        value = json.loads(body.decode("utf-8"), parse_constant=_reject_constant)
    except (OSError, UnicodeError, ValueError) as exc:
        raise PublishedBundleError(code, "published metadata is missing or malformed") from exc
    if not isinstance(value, dict):
        raise PublishedBundleError(code, "published metadata must be an object")
    return body, value


def _reject_constant(value: str) -> Any:
    raise ValueError(f"nonfinite JSON token {value}")


def _sha_file(path: Path) -> tuple[str, int]:
    digest = hashlib.sha256()
    size = 0
    try:
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                size += len(chunk)
                digest.update(chunk)
    except OSError as exc:
        raise PublishedBundleError("OBJECT_NOT_AVAILABLE", "a released object is missing") from exc
    return digest.hexdigest(), size


def _relative_parts(value: Any, name: str) -> tuple[str, ...]:
    if not isinstance(value, str) or not value:
        raise PublishedBundleError("UNSAFE_RELEASE_PATH", f"{name} is missing")
    path = PurePosixPath(value.replace("\\", "/"))
    if path.is_absolute() or not path.parts or any(part in {"", ".", ".."} for part in path.parts):
        raise PublishedBundleError("UNSAFE_RELEASE_PATH", f"{name} is not a relative release path")
    if any(":" in part for part in path.parts):
        raise PublishedBundleError("UNSAFE_RELEASE_PATH", f"{name} is not a relative release path")
    return tuple(path.parts)


def _contained(root: Path, parts: tuple[str, ...]) -> Path:
    target = root.joinpath(*parts).resolve()
    resolved_root = root.resolve()
    if target == resolved_root or resolved_root not in target.parents:
        raise PublishedBundleError("UNSAFE_RELEASE_PATH", "release object escapes the configured root")
    return target


@dataclass(frozen=True)
class VerifiedObject:
    name: str
    key: str
    sha256: str
    size_bytes: int
    path: Path


@dataclass(frozen=True)
class PublishedBundle:
    run_id: str
    revision: str
    pointer: dict[str, Any]
    release: dict[str, Any]
    pointer_sha256: str
    release_sha256: str
    objects: dict[str, VerifiedObject]

    def read_bytes(self, name: str) -> bytes:
        obj = self.objects.get(name)
        if obj is None:
            raise PublishedBundleError("OBJECT_NOT_AVAILABLE", f"released object {name!r} is absent")
        try:
            body = obj.path.read_bytes()
        except OSError as exc:
            raise PublishedBundleError("OBJECT_NOT_AVAILABLE", f"released object {name!r} is missing") from exc
        if hashlib.sha256(body).hexdigest() != obj.sha256 or len(body) != obj.size_bytes:
            raise PublishedBundleError("OBJECT_CHANGED", f"released object {name!r} no longer matches release.json")
        return body

    def verified_path(self, name: str) -> Path:
        """Resolve a process-trusted release object; never accepts a filesystem path."""
        obj = self.objects.get(name)
        if obj is None:
            raise PublishedBundleError("OBJECT_NOT_AVAILABLE", f"released object {name!r} is absent")
        digest, size = _sha_file(obj.path)
        if digest != obj.sha256 or size != obj.size_bytes:
            raise PublishedBundleError("OBJECT_CHANGED", f"released object {name!r} changed")
        return obj.path

    def read_json(self, name: str) -> Any:
        try:
            return json.loads(self.read_bytes(name).decode("utf-8"), parse_constant=_reject_constant)
        except (UnicodeError, ValueError) as exc:
            raise PublishedBundleError("OBJECT_MALFORMED", f"released object {name!r} is not JSON") from exc

    def read_jsonl(self, name: str) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        try:
            text = self.read_bytes(name).decode("utf-8")
            for line in text.splitlines():
                if line.strip():
                    value = json.loads(line, parse_constant=_reject_constant)
                    if not isinstance(value, dict):
                        raise ValueError("row is not an object")
                    rows.append(value)
        except (UnicodeError, json.JSONDecodeError, ValueError) as exc:
            raise PublishedBundleError("OBJECT_MALFORMED", f"released object {name!r} is not JSONL") from exc
        return rows


class PublishedBundleLoader:
    """Verify the local mirror of ``published/current.json`` and its release."""

    def __init__(self, published_root: str | os.PathLike[str] | None = None):
        raw = published_root if published_root is not None else os.environ.get("NBAWS_PUBLISHED_ROOT")
        self._root = Path(raw).expanduser().resolve() if raw else None

    @property
    def available(self) -> bool:
        return self._root is not None and self._root.is_dir()

    def load(self, run_id: str, revision: str) -> PublishedBundle:
        requested_run = clean_ref(run_id, "run_id")
        requested_revision = clean_ref(revision, "revision")
        if not self.available:
            raise PublishedBundleError("PUBLISHED_ROOT_NOT_CONFIGURED", "published RunBundle root is not configured")
        assert self._root is not None
        pointer_path = self._root / "published" / "current.json"
        pointer_body, pointer = _json_bytes(pointer_path, "POINTER_NOT_AVAILABLE")
        if pointer.get("schema") != "published_pointer/v1":
            raise PublishedBundleError("POINTER_SCHEMA", "current pointer schema is unsupported")
        if pointer.get("run_id") != requested_run or pointer.get("revision") != requested_revision:
            raise PublishedBundleError("POINTER_VERSION_MISMATCH", "current pointer does not match the requested immutable view")
        manifest_sha = pointer.get("manifest_sha256")
        if not isinstance(manifest_sha, str) or not _SHA256.fullmatch(manifest_sha):
            raise PublishedBundleError("POINTER_HASH", "current pointer manifest hash is invalid")
        prefix_parts = _relative_parts(pointer.get("artifact_prefix"), "artifact_prefix")
        release_path = _contained(self._root, prefix_parts + ("release.json",))
        release_body, release = _json_bytes(release_path, "RELEASE_NOT_AVAILABLE")
        if release.get("schema") != "runbundle_release/v1":
            raise PublishedBundleError("RELEASE_SCHEMA", "release schema is unsupported")
        if release.get("run_id") != requested_run or release.get("revision") != requested_revision:
            raise PublishedBundleError("RELEASE_VERSION_MISMATCH", "release identity does not match the pointer")
        if release.get("artifact_prefix") != pointer.get("artifact_prefix"):
            raise PublishedBundleError("RELEASE_PREFIX_MISMATCH", "release prefix does not match the pointer")
        if release.get("immutable") is not True:
            raise PublishedBundleError("RELEASE_NOT_IMMUTABLE", "release is not marked immutable")
        if release.get("manifest_sha256") != manifest_sha:
            raise PublishedBundleError("MANIFEST_HASH_MISMATCH", "release manifest hash does not match current pointer")
        gate = release.get("claim_gate")
        if not isinstance(gate, dict) or gate.get("state") != "PASS":
            raise PublishedBundleError("CLAIM_GATE_NOT_PASS", "published release has no PASS ClaimGate")
        rows = release.get("objects")
        if not isinstance(rows, list) or not rows:
            raise PublishedBundleError("RELEASE_OBJECTS", "release object list is empty")
        objects: dict[str, VerifiedObject] = {}
        for row in rows:
            if not isinstance(row, dict):
                raise PublishedBundleError("RELEASE_OBJECTS", "release object entry is malformed")
            name = row.get("name")
            key = row.get("key")
            sha = row.get("sha256")
            size = row.get("bytes")
            if not isinstance(name, str) or not name or name in objects:
                raise PublishedBundleError("RELEASE_OBJECTS", "release object names must be unique")
            if not isinstance(sha, str) or not _SHA256.fullmatch(sha):
                raise PublishedBundleError("RELEASE_OBJECT_HASH", "release object hash is invalid")
            if isinstance(size, bool) or not isinstance(size, int) or size < 0:
                raise PublishedBundleError("RELEASE_OBJECT_SIZE", "release object size is invalid")
            key_parts = _relative_parts(key, "object.key")
            if key_parts[: len(prefix_parts)] != prefix_parts:
                raise PublishedBundleError("RELEASE_PREFIX_MISMATCH", "release object is outside artifact_prefix")
            object_path = _contained(self._root, key_parts)
            actual_sha, actual_size = _sha_file(object_path)
            if actual_sha != sha or actual_size != size:
                raise PublishedBundleError("OBJECT_HASH_MISMATCH", "a released object does not match release.json")
            objects[name] = VerifiedObject(name, str(key), sha, size, object_path)
        # A concurrent pointer switch cannot make this call return a mixed view.
        try:
            pointer_body_after = pointer_path.read_bytes()
        except OSError as exc:
            raise PublishedBundleError("POINTER_CHANGED", "current pointer changed while the bundle was read") from exc
        if pointer_body_after != pointer_body:
            raise PublishedBundleError("POINTER_CHANGED", "current pointer changed while the bundle was read")
        return PublishedBundle(
            requested_run,
            requested_revision,
            pointer,
            release,
            hashlib.sha256(pointer_body).hexdigest(),
            hashlib.sha256(release_body).hexdigest(),
            objects,
        )


__all__ = [
    "PublishedBundle",
    "PublishedBundleError",
    "PublishedBundleLoader",
    "VerifiedObject",
    "clean_ref",
]
