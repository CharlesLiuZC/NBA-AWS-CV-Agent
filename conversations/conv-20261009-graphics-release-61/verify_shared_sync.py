"""Read exact incoming Git bytes and retained originals after safe FF."""
from pathlib import Path
import hashlib
import json
import subprocess

report = Path(__file__).resolve().parent
plan = json.loads((report / "shared_sync_plan.json").read_text(encoding="utf-8"))
repo = Path(plan["repo_root"])

def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def git(*args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True).stdout.decode().strip()

incoming = []
for entry in plan["incoming_files"]:
    matches = digest(repo / entry["path"]) == entry["target_sha256"]
    retained = "backup" not in entry or digest(entry["backup"]) == entry["original_sha256"]
    assert matches and retained, entry["path"]
    incoming.append({"path": entry["path"], "git_blob_matches": matches, "original_backup_matches": retained})
for move in plan["moves"]:
    assert digest(move["destination"]) == move["original_sha256"], move["path"]
foreign = {name: digest(repo / name) == before for name, before in plan["foreign_modified_sha256_before"].items()}
assert all(foreign.values()), "A foreign tracked file changed during synchronization"
head, remote = git("rev-parse", "HEAD"), git("rev-parse", "origin/main")
assert head == remote == plan["target_head"]
assert not git("diff", "--cached", "--name-only")
result = {"shared_head": head, "origin_main": remote, "target_head": plan["target_head"],
          "incoming_count": len(incoming), "incoming": incoming, "retained_move_count": len(plan["moves"]),
          "foreign_tracked_preserved": foreign, "checkpoint_root": plan["checkpoint_root"],
          "no_deletion_or_cleanup": True, "status": "PASS"}
(report / "shared_sync_report.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps({key: value for key, value in result.items() if key != "incoming"}, ensure_ascii=False))
