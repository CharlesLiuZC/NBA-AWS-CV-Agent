"""Checkpoint only approved incoming files; never delete or move a file."""
from pathlib import Path
import hashlib
import json
import subprocess
import sys

repo = Path("D:/Desktop/NBA AWS").resolve()
report = Path(__file__).resolve().parent
target = sys.argv[1]
checkpoint = report / "shared_sync_checkpoint_8f2_20261009_01"
initial = report / "approved_scope_checkpoint_01"
registry = "agent/commentator/tools/__init__.py"
full_doc = "docs/specs/2026-10-09-广播级战术可视化引擎完整技术实现.md"

def git(*args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True).stdout

def digest(body):
    return hashlib.sha256(body).hexdigest()

paths = [item["path"] for item in json.loads((report / "stage_manifest.json").read_text(encoding="utf-8"))["files"]]
paths.append(".github/workflows/aws-ci.yml")
assert len(paths) == len(set(paths)) == 66
assert not git("diff", "--cached", "--name-only", "-z"), "Shared index has foreign staged files"
assert git("rev-parse", "origin/main").decode().strip() == target
git("merge-base", "--is-ancestor", "HEAD", target)
tracked = set(git("ls-files", "-z").decode().split("\0")[:-1])
modified = git("diff", "--name-only", "-z").decode().split("\0")[:-1]
assert set(modified) & set(paths) <= {registry}, "An incoming tracked file has unexpected changes"
if registry in modified:
    assert git("diff", "--numstat", "--", registry).decode().strip() == "12\t0\t" + registry
foreign = {name: digest((repo / name).read_bytes()) for name in modified if name not in paths}
known_original = {full_doc: "a9a155c60faaa482f6651333460e6dad28321d7a8ca0f91ace93f442ee1599b0"}
entries, moves = [], []
assert not checkpoint.exists(), "Never overwrite a retained checkpoint"
checkpoint.mkdir()
for name in paths:
    source = (repo / name).resolve()
    source.relative_to(repo)
    assert not (repo / name).is_symlink()
    target_body = git("show", target + ":" + name)
    entry = {"path": name, "target_bytes": len(target_body), "target_sha256": digest(target_body)}
    if source.exists():
        assert source.is_file(), "Only single files are permitted"
        body = source.read_bytes()
        if name not in tracked or name == registry:
            previous = initial / name
            expected = digest(previous.read_bytes()) if previous.is_file() else known_original.get(name, digest(target_body))
            assert digest(body) == expected, "Owned original changed since approval: " + name
        backup = checkpoint / "files_before" / name
        backup.parent.mkdir(parents=True, exist_ok=True)
        with backup.open("xb") as stream:
            stream.write(body)
        assert digest(backup.read_bytes()) == digest(body)
        entry.update({"source": str(source), "original_bytes": len(body), "original_sha256": digest(body), "backup": str(backup)})
        if name not in tracked or name in modified:
            destination = (checkpoint / "moved_originals" / name).resolve()
            destination.relative_to(checkpoint.resolve())
            destination.parent.mkdir(parents=True, exist_ok=True)
            assert not destination.exists()
            move = {"path": name, "source": str(source), "destination": str(destination), "original_sha256": digest(body)}
            if name == registry:
                baseline = checkpoint / "baseline_registry.gitblob"
                with baseline.open("xb") as stream:
                    stream.write(git("show", "HEAD:" + name))
                move["baseline_path"] = str(baseline)
            moves.append(move)
    entries.append(entry)
result = {"shared_head_before": git("rev-parse", "HEAD").decode().strip(), "target_head": target,
          "repo_root": str(repo), "checkpoint_root": str(checkpoint.resolve()),
          "foreign_modified_sha256_before": foreign, "incoming_files": entries, "moves": moves}
body = (json.dumps(result, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
(checkpoint / "plan.json").write_bytes(body)
(report / "shared_sync_plan.json").write_bytes(body)
print(json.dumps({"head_before": result["shared_head_before"], "target": target, "incoming": len(entries),
                  "backed_up": sum("backup" in v for v in entries), "move_count": len(moves),
                  "foreign_tracked_count": len(foreign), "plan_sha256": digest(body),
                  "checkpoint": str(checkpoint)}, ensure_ascii=False))
