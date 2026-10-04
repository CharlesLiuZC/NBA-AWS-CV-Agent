# -*- coding: utf-8 -*-
"""FTv4 微调：FTv3 热启动 + 黄金数据集重训（沿用 FTv3 配方，docs/ANNOTATION_PLAYBOOK.md）。

用法：
  python golden_retrain.py golden_data/b1              # ≥--min 帧才训练，默认50
  python golden_retrain.py golden_data/b1_smoke --epochs 2   # 冒烟（快速验证链路）
输出：_annot/runs/<name>/weights/best.pt + golden_data/LAST_MODEL.txt
"""
import argparse
from pathlib import Path

ROOT = Path(r"D:\Desktop\NBA AWS")
FTV3 = ROOT / "_annot" / "runs" / "pose_finetune" / "weights" / "best.pt"
RUNS = ROOT / "_annot" / "runs"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dataset", help="golden_harvest 输出目录（含 data.yaml）")
    ap.add_argument("--epochs", type=int, default=30)
    ap.add_argument("--min", type=int, default=50, help="黄金帧下限，低于则拒绝训练")
    ap.add_argument("--name", default=None, help="run 名（默认 pose_ftv4_<ds名>）")
    args = ap.parse_args()

    ds = Path(args.dataset)
    if not ds.is_absolute():
        ds = ROOT / "tools" / ds
    n = len(list((ds / "images" / "train").glob("*.jpg"))) + \
        len(list((ds / "images" / "val").glob("*.jpg")))
    if n < args.min:
        raise SystemExit(f"[retrain] 黄金帧 {n} < {args.min}，先继续审阅（或 --min 调低 / 冒烟用 _smoke 数据集）")
    if not FTV3.exists():
        raise SystemExit(f"[retrain] 找不到 FTv3 热启动权重 {FTV3}")

    name = args.name or ("pose_ftv4_" + ds.name)
    from ultralytics import YOLO
    model = YOLO(str(FTV3))
    res = model.train(
        data=str(ds / "data.yaml"), epochs=args.epochs, imgsz=640, batch=16,
        device=0, project=str(RUNS), name=name, exist_ok=True,
        patience=10, cos_lr=True, close_mosaic=10, cache="disk",
        pretrained=True, val=True,
    )
    best = Path(res.save_dir) / "weights" / "best.pt"
    (ds / "LAST_MODEL.txt").write_text(str(best), encoding="utf-8")
    # 共享指针：golden_queue.py 据此自动选最新 FTv4（冒烟数据集除外）
    if not ds.name.endswith("_smoke"):
        (ds.parent / "LAST_MODEL.txt").write_text(str(best), encoding="utf-8")
    print(f"[retrain] done → {best}\n[retrain] 指标: {res.results_dict}")


if __name__ == "__main__":
    main()
