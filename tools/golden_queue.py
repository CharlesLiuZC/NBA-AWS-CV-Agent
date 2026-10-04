# -*- coding: utf-8 -*-
"""置信度分层审阅队列：新权重给未审帧打分 → 低置信/漏检帧排前 → queue.json 上云。

排序规则（人工时间花在最需要的地方）：
  1档 漏检疑似帧（0人检出——最需要人眼/X补人）
  2档 低置信帧（最低单人 conf 升序）
  3档 其余未审帧（conf 降序，靠后的正常帧继续自然顺序）
输出 fast_data/<batch>/queue.json：{"frames": [file, ...] 前 limit 个}，标注器加载后 ⚡队列 优先。

用法：
  python golden_queue.py b1                                   # FTv4(有则)/FTv3 打分全部未审帧
  python golden_queue.py b1 --stride 5 --limit 1500           # 每5帧抽1帧打分，队列上限1500
  python golden_queue.py b1 --deploy                          # 生成后直接 scp 上云
"""
import argparse
import json
from pathlib import Path

ROOT = Path(r"D:\Desktop\NBA AWS")
TOOLS = ROOT / "tools"
FAST = TOOLS / "fast_data"
FTV3 = ROOT / "_annot" / "runs" / "pose_finetune" / "weights" / "best.pt"
LAST = TOOLS / "golden_data" / "LAST_MODEL.txt"


def pick_weights():
    if LAST.exists():
        p = Path(LAST.read_text(encoding="utf-8").strip())
        if p.exists():
            return p, "FTv4"
    return FTV3, "FTv3"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("batch")
    ap.add_argument("--stride", type=int, default=1)
    ap.add_argument("--limit", type=int, default=2000)
    ap.add_argument("--deploy", action="store_true", help="scp queue.json 上云")
    args = ap.parse_args()

    import cv2
    from ultralytics import YOLO

    weights, tag = pick_weights()
    model = YOLO(str(weights))
    bd = FAST / args.batch
    manifest = json.loads((bd / "manifest.json").read_text(encoding="utf-8"))
    labels = json.loads((bd / "labels.json").read_text(encoding="utf-8")) \
        if (bd / "labels.json").exists() else {"frames": {}}
    reviewed = set(labels.get("frames", {}))

    zero, low, rest = [], [], []
    for i, f in enumerate(manifest["frames"]):
        if f["file"] in reviewed or i % args.stride:
            continue
        imgp = bd / "img" / f["file"]
        r = model(imgp, conf=0.25, imgsz=640, device=0, verbose=False)[0]
        confs = (r.boxes.conf.tolist() if r.boxes is not None else [])
        if not confs:
            zero.append((f["file"], 0.0))
        elif min(confs) < 0.55:
            low.append((f["file"], min(confs)))
        else:
            rest.append((f["file"], sum(confs) / len(confs)))

    order = [x[0] for x in zero] + [x[0] for x in sorted(low, key=lambda t: t[1])] \
        + [x[0] for x in sorted(rest, key=lambda t: -t[1])]
    queue = {"frames": order[:args.limit],
             "meta": {"weights": str(weights), "tag": tag,
                      "zero": len(zero), "low": len(low), "rest": len(rest),
                      "stride": args.stride}}
    out = bd / "queue.json"
    out.write_text(json.dumps(queue, ensure_ascii=False), encoding="utf-8")
    print(f"[queue] 权重={tag} 漏检帧={len(zero)} 低置信={len(low)} 其余={len(rest)}"
          f" → {out} (取前{min(args.limit, len(order))})")
    if args.deploy:
        import subprocess
        key = r"D:\下载\yuexiu.pem"
        subprocess.run(["scp", "-i", key, str(out),
                        "ubuntu@1.14.209.83:/tmp/queue.json"], check=True)
        subprocess.run(["ssh", "-i", key, "ubuntu@1.14.209.83",
                        f"sudo cp /tmp/queue.json /opt/nba/fast_data/{args.batch}/queue.json"],
                       check=True)
        print("[queue] 已上云，标注器刷新即进入 ⚡队列 模式")


if __name__ == "__main__":
    main()
