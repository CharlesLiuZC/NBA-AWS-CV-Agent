"""Run pytest and the repository's two assertion-based offline entry points."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import runpy
import sys


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--junit", required=True)
    parser.add_argument("--hero-output", type=Path, default=Path("artifacts/quality/hero/hero_gate.json"))
    args = parser.parse_args()
    junit_path = Path(args.junit).resolve()
    root = Path(__file__).resolve().parents[2]
    os.chdir(root)
    sys.path.insert(0, str(root))
    import pytest

    code = int(pytest.main([
        "tests", "agent/tests", "aws/tests", "cv/tests", "-q", "-rs",
        "-p", "no:cacheprovider", "--junitxml", args.junit,
    ]))
    sys.path.insert(0, str(root / "agent"))
    for relative in ("agent/tests/test_offline.py", "agent/tests/test_hero.py"):
        print(f"\nStandalone assertions: {relative}", flush=True)
        try:
            old_argv = sys.argv
            sys.argv = [str(root / relative)]
            if relative.endswith("test_hero.py"):
                hero_output = junit_path.parent / "hero" / "hero_gate.json"
                sys.argv += ["--offline", "--output", str(hero_output)]
            try:
                runpy.run_path(str(root / relative), run_name="__main__")
            finally:
                sys.argv = old_argv
        except SystemExit as exc:
            if exc.code not in (None, 0):
                code = 1
        except Exception:
            import traceback
            traceback.print_exc()
            code = 1
    return code


if __name__ == "__main__":
    raise SystemExit(main())
