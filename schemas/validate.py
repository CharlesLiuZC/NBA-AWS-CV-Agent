# -*- coding: utf-8 -*-
"""契约校验 CLI。

用法：
  python schemas/validate.py artifacts/runs/<run_id>/tracks.jsonl --schema frame_record
  python schemas/validate.py some_annotation.json --schema annotation
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def validate_jsonl(path: Path, schema: dict) -> tuple:
    ok, errs = 0, []
    with open(path, encoding="utf-8") as f:
        for i, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                import jsonschema
                jsonschema.validate(json.loads(line), schema)
                ok += 1
            except Exception as e:
                errs.append(f"line {i}: {e}")
    return ok, errs


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("target", help="tracks.jsonl 或 annotation.json")
    ap.add_argument("--schema", default="frame_record",
                    choices=["frame_record", "annotation"])
    args = ap.parse_args()

    try:
        import jsonschema  # noqa: F401
    except ImportError:
        sys.exit("需要 jsonschema：pip install jsonschema")

    schema = json.loads((ROOT / f"{args.schema}.schema.json").read_text(encoding="utf-8"))
    target = Path(args.target)
    if args.schema == "frame_record":
        ok, errs = validate_jsonl(target, schema)
        print(f"frame_record 校验：{ok} 行通过，{len(errs)} 行失败")
        for e in errs[:10]:
            print("  -", e)
        sys.exit(1 if errs else 0)
    else:
        data = json.loads(target.read_text(encoding="utf-8"))
        jsonschema.validate(data, schema)
        print(f"annotation 校验通过：{target}")


if __name__ == "__main__":
    main()
