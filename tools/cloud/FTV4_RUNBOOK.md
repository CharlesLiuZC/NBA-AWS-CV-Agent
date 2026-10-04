# FTv4 三类训练 Runbook（AutoDL，2026-10-04 打包）

## 包内容
- `pose_v4/` 数据集：player 17782 + referee 1741 实例（1899 train / 362 val 帧，703MB）
- `ftv3_best.pt` 热启动权重（mAP 0.837）
- `golden_retrain.py`（本地路径版，AutoDL 上用下方 CLI 替代）

## AutoDL 上 5 条命令（机器开机后）
```bash
# 0. 上传 ftv4.tar.gz 到 /root/autodl-tmp（网盘/scp 均可），然后：
cd /root/autodl-tmp && tar xzf ftv4.tar.gz
pip install ultralytics -q          # 镜像里已有则跳过

# 1. 训练（FTv3 热启动，二类 pose）
yolo pose train model=/root/autodl-tmp/ftv3_best.pt \
  data=/root/autodl-tmp/pose_v4/data.yaml \
  epochs=50 imgsz=640 batch=32 device=0 \
  project=/root/autodl-tmp/runs name=ftv4_cls cos_lr=True patience=12

# 2. 验收门槛：val Box mAP50 ≥ 0.85（FTv3 基线 0.847）且 referee 类 mAP50 ≥ 0.70
yolo pose val model=/root/autodl-tmp/runs/ftv4_cls/weights/best.pt \
  data=/root/autodl-tmp/pose_v4/data.yaml imgsz=640

# 3. 回传
scp /root/autodl-tmp/runs/ftv4_cls/weights/best.pt 本地:./_annot/runs/pose_ftv4_cls/
```

## 验收后本地接线（tools/fastprep_pose.py 已就绪）
1. `FTV3 = .../pose_ftv4_cls/weights/best.pt` 换路径
2. kept 过滤链自动生效：YOLO 原生 cls(player/referee) + 3D 脚点世界投影 + 轨迹插值(≤8帧)
3. 云端 golden_queue 换 FTv4 权重（LAST_MODEL.txt 指向新 best.pt 即可）
