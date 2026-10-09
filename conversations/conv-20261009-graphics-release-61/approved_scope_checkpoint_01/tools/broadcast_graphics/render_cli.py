"""Command-line entry point for the native broadcast graphics runtime."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from .native_backend import NativeBackend
from .render_worker import RenderWorker


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="broadcast-graphics", description="Native evidence-bound broadcast renderer")
    sub = parser.add_subparsers(dest="command", required=True)

    probe = sub.add_parser("probe", help="ffprobe a local source")
    probe.add_argument("source_media_path")

    still = sub.add_parser("still", help="render one compiler-produced GraphicsSpec")
    still.add_argument("--source-media", required=True)
    still.add_argument("--source-frame", required=True)
    still.add_argument("--graphics-spec", required=True)
    still.add_argument("--output", required=True)
    still.add_argument("--mask-manifest")
    still.add_argument("--mask-artifact-root")

    job = sub.add_parser("job", help="submit a JSON still/clip job to the local worker")
    job.add_argument("job_path")
    job.add_argument("--wait", action="store_true")
    job.add_argument("--poll-seconds", type=float, default=0.25)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.command == "probe":
        print(json.dumps(NativeBackend().probe(args.source_media_path), ensure_ascii=False, indent=2))
        return 0
    worker = RenderWorker()
    if args.command == "still":
        payload = {
            "kind": "still",
            "source_media_path": args.source_media,
            "source_frame_path": args.source_frame,
            "graphics_spec_path": args.graphics_spec,
            "output_path": args.output,
        }
        if bool(args.mask_manifest) != bool(args.mask_artifact_root):
            raise SystemExit("--mask-manifest and --mask-artifact-root must be supplied together")
        if args.mask_manifest:
            payload.update({"mask_manifest_path": args.mask_manifest, "mask_artifact_root": args.mask_artifact_root})
    else:
        payload = json.loads(Path(args.job_path).read_text(encoding="utf-8"))
    accepted = worker.submit(payload)
    if not getattr(args, "wait", args.command == "still"):
        print(json.dumps(accepted, ensure_ascii=False, indent=2))
        return 0
    while True:
        report = worker.get_report(accepted["job_id"])
        if report["status"] in {"COMPLETED", "FAILED"}:
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return 0 if report["status"] == "COMPLETED" else 1
        time.sleep(max(0.05, float(getattr(args, "poll_seconds", 0.25))))


if __name__ == "__main__":
    raise SystemExit(main())

