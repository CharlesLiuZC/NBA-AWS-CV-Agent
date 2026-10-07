"""Small CI gate for Blender/GLB asset packs; no Blender dependency."""

from __future__ import annotations

import argparse
import json
import struct
from pathlib import Path


def validate_glb(path: Path) -> dict:
    raw = path.read_bytes()
    if len(raw) < 20 or raw[:4] != b"glTF":
        raise ValueError(f"{path}: invalid GLB magic/header")
    version, declared_len = struct.unpack_from("<II", raw, 4)
    if version != 2 or declared_len != len(raw):
        raise ValueError(f"{path}: version/length mismatch ({version}, {declared_len}, {len(raw)})")
    json_len, json_type = struct.unpack_from("<II", raw, 12)
    if json_type != 0x4E4F534A or 20 + json_len > len(raw):
        raise ValueError(f"{path}: missing JSON chunk")
    doc = json.loads(raw[20 : 20 + json_len].decode("utf-8").rstrip(" \t\r\n\x00"))
    external = []
    for item in doc.get("buffers", []):
        if item.get("uri"):
            external.append(item["uri"])
    return {
        "path": str(path),
        "version": version,
        "bytes": len(raw),
        "meshes": len(doc.get("meshes", [])),
        "nodes": len(doc.get("nodes", [])),
        "skins": len(doc.get("skins", [])),
        "animations": len(doc.get("animations", [])),
        "external_uris": external,
    }


def validate_manifest(manifest_path: Path, explicit_glb: Path | None = None) -> dict:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    required = ("manifest_version", "coordinate_frame")
    missing = [field for field in required if field not in manifest]
    has_license = "license_status" in manifest or bool(manifest.get("assets"))
    if not has_license:
        missing.append("license_status/assets")
    if missing:
        raise ValueError(f"{manifest_path}: missing {missing}")
    files = manifest.get("files", {})
    result = {"manifest": str(manifest_path), "glb": None}
    glb_ref = explicit_glb or (manifest_path.parent / files["glb"] if files.get("glb") else None)
    if glb_ref:
        result["glb"] = validate_glb(Path(glb_ref))
        if result["glb"]["external_uris"]:
            raise ValueError(f"{manifest_path}: GLB has external URI(s)")
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--glb", type=Path, default=None, help="Optional GLB when manifest uses assets[] paths")
    args = parser.parse_args()
    result = validate_manifest(args.manifest, args.glb)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
