# -*- coding: utf-8 -*-
"""训练数据量产·密集抽帧：17fps 批次抽取。

用法: python fastprep_extract.py <batch_id> <t0> <t1>
  例: python fastprep_extract.py b1 3300 3600
输出: fast_data/<batch>/img/s%08d.jpg + manifest.json（帧→源视频秒映射）
"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(r"D:\Desktop\NBA AWS")
VIDEO = ROOT / "videos" / "NBA常规赛_独行侠vs火箭中文解说全场回放_1080P.mp4"
FPS = 25
Q = 4  # jpeg 质量（4≈训练够用，体积省）

batch, t0, t1 = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
out = ROOT / "tools" / "fast_data" / batch / "img"
out.mkdir(parents=True, exist_ok=True)

r = subprocess.run(
    ["ffmpeg", "-y", "-loglevel", "error", "-ss", str(t0), "-to", str(t1),
     "-i", str(VIDEO), "-vf", f"fps={FPS}", "-q:v", str(Q),
     str(out / "s%08d.jpg")],
    capture_output=True, text=True)
if r.returncode != 0:
    print(r.stderr[-500:])
    sys.exit(1)

files = sorted(out.glob("s*.jpg"))
manifest = {"batch": batch, "fps": FPS, "t0": t0, "t1": t1,
            "frames": [{"file": f.name, "t": round(t0 + i / FPS, 3)}
                       for i, f in enumerate(files)]}
(ROOT / "tools" / "fast_data" / batch / "manifest.json").write_text(
    json.dumps(manifest), encoding="utf-8")
print(f"batch {batch}: {len(files)} frames -> {out}")
