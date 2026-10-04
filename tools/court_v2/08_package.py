# -*- coding: utf-8 -*-
"""08 · 打包：court_v2.pt + 语义表 → _annot/spatial/，生成切换说明。

  python 08_package.py runs/court_v2/B/weights/best.pt
产物：
  _annot/spatial/court_v2.pt
  _annot/spatial/court_v2_table.json  # 27 点 NBA 世界表（solver 求解用）
  package_report.md（solver 切换命令 + 回滚）
"""
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import kpt_spec

ROOT = HERE.parents[1]
DEST = ROOT / "_annot" / "spatial"


def package(weight):
    w = Path(weight)
    assert w.exists(), w
    DEST.mkdir(parents=True, exist_ok=True)
    shutil.copy(w, DEST / "court_v2.pt")
    table = {
        "kpt_shape": [kpt_spec.N_KPT, 3],
        "names": kpt_spec.NAMES,
        "world_nba_ft": [list(map(float, p)) for p in kpt_spec.NBA_W],
        "flip_idx": kpt_spec.FLIP_IDX,
        "old_w48_to_new": {str(o): n for n, _, o, _ in kpt_spec.SPEC},
        "note": "27 语义点，训练见 docs/TRAIN_PLAN_球场边界模型v2.md；验收 GOLD-200",
    }
    (DEST / "court_v2_table.json").write_text(
        json.dumps(table, ensure_ascii=False, indent=1), encoding="utf-8")
    report = f"""# court_v2 打包报告
权重: {w} → {DEST / 'court_v2.pt'} ({w.stat().st_size // 1024 // 1024}MB)
语义表: {DEST / 'court_v2_table.json'}

## solver 切换（b1 全量重算，保留人工帧）
    cd tools && D:/anaconda3/python.exe court_quad_solver.py solve   # 编辑 WMAP 来源为 court_v2_table 后
    # 或临时验证：07_eval_gold.py 已含新旧对比

## 回滚
保留原 court_kpt.pt 未动；solver WMAP 默认仍读 kpt_world_map.json（ALS 旧表）。
"""
    (DEST / "package_report.md").write_text(report, encoding="utf-8")
    print(report)


if __name__ == "__main__":
    package(sys.argv[1] if len(sys.argv) > 1 else "runs/court_v2/B/weights/best.pt")
