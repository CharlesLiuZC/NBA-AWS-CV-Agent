#!/usr/bin/env python3
"""Run the production no-bypass guard against a permanent isolated fixture."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path


WORKTREE_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(WORKTREE_ROOT))

from world_model import no_bypass_guard as guard  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("fixture", type=Path)
    args = parser.parse_args()
    guard.ROOT = args.fixture.resolve()
    guard.main()


if __name__ == "__main__":
    main()
