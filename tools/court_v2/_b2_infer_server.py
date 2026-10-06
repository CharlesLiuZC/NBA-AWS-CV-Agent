# 服务器端 b2 推理（H800 GPU）→ b2_v2.csv
import sys
from pathlib import Path
from ultralytics import YOLO
IMG = Path('/root/autodl-tmp/b2')
OUT = Path('/root/autodl-tmp/b2_v2.csv')
files = sorted(IMG.glob('s*.jpg'))
print('frames:', len(files), flush=True)
m = YOLO('/root/autodl-tmp/nba/_annot/spatial/court_v2.pt')
with open(OUT, 'w') as f:
    f.write('frame,pt_idx,x,y,conf\n')
    for i, n in enumerate(files):
        r = m(str(n), conf=0.3, imgsz=1280, device=0, verbose=False)[0]
        if r.keypoints is not None and len(r.keypoints):
            k = r.keypoints.data[0].cpu().numpy()
            for pi in range(min(len(k), 27)):
                if k[pi, 2] > 0.3:
                    f.write(f'{n.name},{pi},{k[pi,0]:.1f},{k[pi,1]:.1f},{k[pi,2]:.3f}\n')
        if (i + 1) % 500 == 0:
            print(f'{i+1}/{len(files)}', flush=True)
print('CSV ->', OUT)
