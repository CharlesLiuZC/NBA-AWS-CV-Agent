# -*- coding: utf-8 -*-
"""learning/ 自迭代三环——包说明见 __init__.py；命令行入口：
  python -m learning mine            # 环②：从最新评测产出提案
  python -m learning apply <md> [--yes]
"""
from . import mine, apply  # noqa: F401

if __name__ == "__main__":
    import sys
    if len(sys.argv) > 2 and sys.argv[1] == "apply":
        from pathlib import Path
        apply(Path(sys.argv[2]), yes="--yes" in sys.argv)
    else:
        mine()
