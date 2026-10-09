# Main merge / stash / 66-file read-only scan

Scan root: D:/Desktop/NBA AWS  
Current main target: 8f2ea6e5d26d01092da59c650719a693b4945ea9  
Fixed stash: stash@{0}, ce859a59e6deacd92789d68b96659e7ebd147f07

Result: engineering-file/blob verification PASS with a preserved-stash scope caveat. Main CI is still running and is not judged here.

Stash metadata:

- Stash commit SHA: ce859a59e6deacd92789d68b96659e7ebd147f07; commit object bytes: 423.
- Stash parents: tracked base bfe2ab3103bdd6a68cd96267ca7161c5172c4834, index parent 779bd172374094ca8ea3388c7eb1c583a0006e89, untracked parent 7921d524fad8d36da3093140d0540d1842a6efe3.
- Release stage manifest was read by blob only: 13,855 bytes, SHA-256 fe1765937bcd226bb1d7105d69f6d3cf6e281ea0ca60f116b66ccf855b834eb3; it declares 65 release files.
- The stash tree contains 32,510 paths. No stash pop/drop/reset/delete was performed.

Preservation evidence:

- The foreign root Handoff+对话记录.md path is present in the stash tracked tree and its tracked parent; the exact filename is represented with Git’s escaped path bytes in this environment.
- agent/REPORT_BOARD.md is present in the stash tracked tree and its tracked parent.
- There are 321 conversations paths in the tracked parent/stash tree.
- The untracked third-parent tree contains 150 conversation paths, all unique versus the tracked parent; these are the actual untracked conversation evidence found.
- The scan makes no claim that the stash covers every former workspace file. No other log contents were printed.
- My own Input&Output.md was missing in the original repo, so only that exact missing file was restored from the fixed stash third parent: blob c550c727b05c2166c0345610ca5bfff72d56d8f2, 6,926 bytes, SHA-256 5b83d1f1fcd8b056af97e547353bd5903657c02ec2062bd9060f08f695a6211b; post-write byte verification passed. No other file was restored.

66-file current-main verification:

- Target set = the 65 paths from the release manifest plus .github/workflows/aws-ci.yml.
- All 66 paths exist in D:/Desktop/NBA AWS and each current byte sequence exactly matches its Git blob at 8f2ea6e5d26d01092da59c650719a693b4945ea9.
- missing_paths=[]; mismatch_paths=[].
- The three proof assets match the approved hashes:
  - docs/assets/broadcast_graphics/gold_native_dense_labels_13p7s.mp4 — 16,969,811 bytes; eb33da932fe05798720e264ddf3e5d099e94da8d4052499232cc58009fd99762.
  - docs/assets/broadcast_graphics/source14p5_before_after.png — 2,976,283 bytes; cbe79eb8e22333f191373a3a2e4ae0debadf22af5341b85d8cbb27949aeb4a50.
  - docs/evidence/broadcast_graphics/gold_native_dense_labels_13p7s.qa.json — 3,953 bytes; 3fe7a355f94864040e84a3076a9fae2d82aa7421c03c27ccedabcdfcd760c8c0.

The full per-file current bytes/SHA-256 comparison was performed for all 66 paths in memory; no raw video/model/env/credential contents were scanned. Three current 8f blobs differ from the older 65-file release manifest (the complete technical document, test_input_masks.py, and mask/sidecar.py) because the post-release CI/main fixes are now incorporated; they still match the current 8f Git blobs exactly.

