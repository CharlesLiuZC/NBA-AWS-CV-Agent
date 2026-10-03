# -*- coding: utf-8 -*-
"""learning/ 自迭代三环——命令行入口：
  python -m learning mine                      # 环②：从最新评测产出提案
  python -m learning apply <md> [--yes]        # 环③：人审后应用
"""
import sys
from pathlib import Path

from . import apply, mine

if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "apply":
        apply(Path(sys.argv[2]), yes="--yes" in sys.argv)
    else:
        mine()
