"""Read the release Git index; record paths/sizes and presence-only findings."""
from pathlib import Path
import hashlib
import json
import re
import subprocess
import sys

root = Path(sys.argv[1]).resolve()
report_dir = Path(__file__).resolve().parent

def git(*args):
    return subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True).stdout

paths = git("diff", "--cached", "--name-only", "-z").decode("utf-8").split("\0")[:-1]
fixed = {
    "agent/commentator/tools/broadcast_graphics.py", "agent/commentator/tools/__init__.py",
    "docs/specs/2026-10-09-广播图形合同与接入基线.md",
    "docs/specs/2026-10-09-图形引擎源码机制与上游输入.md",
    "docs/specs/2026-10-09-广播级战术可视化引擎完整技术实现.md",
    "docs/assets/broadcast_graphics/gold_native_dense_labels_13p7s.mp4",
    "docs/assets/broadcast_graphics/source14p5_before_after.png",
    "docs/evidence/broadcast_graphics/gold_native_dense_labels_13p7s.qa.json",
    "tests/quality/test_product_web.py", ".gitattributes",
}
patterns = {
    "aws_access_key": re.compile(rb"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"),
    "private_key": re.compile(rb"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    "github_token": re.compile(rb"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})\b"),
    "assigned_credential": re.compile(rb'''(?i)(?:api[_-]?key|secret[_-]?key|access[_-]?key|password)\s*[:=]\s*["'][^"'\r\n]{12,}["']'''),
}
findings, manifest, markers = [], [], []
original = Path("D:/Desktop/NBA AWS")
for path in paths:
    if path not in fixed and not path.startswith(("tools/broadcast_graphics/", "tests/broadcast_graphics/")):
        findings.append({"path": path, "kind": "outside_allowlist"})
    if "__pycache__" in path or Path(path).suffix in {".pyc", ".pt", ".onnx", ".exe", ".dll", ".pem", ".local"}:
        findings.append({"path": path, "kind": "forbidden_file_type"})
    body = git("show", ":" + path)
    manifest.append({"path": path, "git_blob_bytes": len(body), "sha256": hashlib.sha256(body).hexdigest(),
                     "kind": "binary_proof" if Path(path).suffix in {".mp4", ".png"} else "text"})
    if Path(path).suffix not in {".mp4", ".png"}:
        for name, pattern in patterns.items():
            for match in pattern.finditer(body):
                findings.append({"path": path, "kind": name, "line": body[:match.start()].count(b"\n") + 1})
        if path.startswith("tests/"):
            marker_pattern = re.compile(r"^.*(?:pytest\.skip|pytest\.mark\.(?:skip|xfail)).*$", re.M)
            before = (original / path).read_text(encoding="utf-8") if (original / path).is_file() else ""
            added = set(marker_pattern.findall(body.decode("utf-8"))) - set(marker_pattern.findall(before))
            if added:
                markers.append({"path": path, "added_marker_count": len(added)})
result = {"head": git("rev-parse", "HEAD").decode().strip(), "count": len(paths), "total_git_blob_bytes": sum(x["git_blob_bytes"] for x in manifest),
          "findings": findings, "added_skip_xfail_vs_approved_source": markers, "files": manifest}
(report_dir / "stage_manifest.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
(report_dir / "stage_paths.txt").write_text("\n".join(paths) + "\n", encoding="utf-8")
print(json.dumps({key: value for key, value in result.items() if key != "files"}, ensure_ascii=False))
if findings or markers:
    sys.exit(1)
