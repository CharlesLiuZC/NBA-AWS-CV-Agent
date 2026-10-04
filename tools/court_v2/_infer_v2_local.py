import sys, time
sys.path.insert(0, r'D:\Desktop\NBA AWS\tools')
from pathlib import Path
from ultralytics import YOLO
ROOT = Path(r'D:\Desktop\NBA AWS')
IMG = ROOT/'tools'/'fast_data'/'b1'/'img'
OUT = ROOT/'tools'/'pred_court'/'task10_v2.csv'
files = sorted(IMG.glob('s*.jpg'))[::3]
m = YOLO(str(ROOT/'_annot'/'spatial'/'court_v2.pt'))
t0=time.time()
with open(OUT,'w',encoding='utf-8') as f:
    f.write('frame,pt_idx,x,y,conf\n')
    for i,n in enumerate(files):
        r = m(str(n), conf=0.3, imgsz=1280, device='cpu', verbose=False)[0]
        if r.keypoints is not None and len(r.keypoints):
            k = r.keypoints.data[0].cpu().numpy()
            for pi in range(min(len(k),27)):
                if k[pi,2] > 0.3:
                    f.write(f'{n.name},{pi},{k[pi,0]:.1f},{k[pi,1]:.1f},{k[pi,2]:.3f}\n')
        if (i+1)%250==0:
            el=time.time()-t0
            print(f'{i+1}/{len(files)} {el:.0f}s ETA {(len(files)-i-1)*el/(i+1)/60:.0f}m',flush=True)
print('CSV ->',OUT)
