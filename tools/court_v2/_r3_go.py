import sys
sys.path.insert(0, r'D:\Desktop\NBA AWS\tools\court_v2')
from _remote import cli, run
c = cli()
s = c.open_sftp()
s.put('datasets/GOLD/gold.json', '/root/autodl-tmp/nba/tools/court_v2/datasets/GOLD/gold.json')
s.close()
code, o, e = run(c, "cd /root/autodl-tmp/nba/tools/court_v2 && rm -rf datasets/B && "
                    "/root/miniconda3/bin/python 05_make_splits.py 2>&1 | tail -2")
print(o)
code, o, e = run(c, "cd /root/autodl-tmp/nba/tools/court_v2 && "
                    "sed -i '1s|.*|path: /root/autodl-tmp/nba/tools/court_v2/datasets/B|' datasets/data_B.yaml && "
                    "screen -dmS r3 bash -c 'cd /root/autodl-tmp/nba/tools/court_v2 && "
                    "/root/miniconda3/bin/yolo pose train model=runs/pose/runs/court_v2/A/weights/best.pt "
                    "data=datasets/data_B.yaml imgsz=1280 batch=48 workers=12 epochs=150 optimizer=auto "
                    "lrf=0.002 cos_lr=True warmup_epochs=2 mosaic=0.8 close_mosaic=20 fliplr=0.5 flipud=0.0 "
                    "hsv_h=0.015 hsv_s=0.7 hsv_v=0.4 degrees=3.0 translate=0.10 scale=0.5 shear=2.0 "
                    "copy_paste=0.1 erasing=0.2 patience=40 save_period=25 val=True "
                    "project=runs/court_v2 name=R3 exist_ok=True > /tmp/trainR3.log 2>&1' && sleep 200 && "
                    "nvidia-smi --query-gpu=utilization.gpu,memory.used --format=csv,noheader; tail -c 200 /tmp/trainR3.log | tr '\r' '\n' | tail -1")
print(o, e[:200])
c.close()
