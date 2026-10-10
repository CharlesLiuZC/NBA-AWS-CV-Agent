# -*- coding: utf-8 -*-
"""跑位分析渲染 — OnceSport 绘图语言(队友 viz 工具箱)× 我方 tracks 数据
产出:
  ① movement_map.png   跑位轨迹图(参考帧+主 要球员轨迹箭头+徽章)
  ② final_clean.mp4    干净版渲染(去掉 1045 锥,只留:徽章+KD轨迹尾迹+聚光+假挡拆传球线)
纪律: chooser"最多6元素/一次只讲一件事"; 轨迹=观测实线(O层),无 homography 不画伪球场坐标。
"""
import json, cv2, numpy as np
from pathlib import Path
from collections import defaultdict

RUN = Path("artifacts/runs/20261010-181725-507d3106bf89")
SRC = r"D:/下载/single.mp4"

# ---------- 1) 轨迹提取 ----------
tracks = defaultdict(list)  # id -> [(t, cx, cy)]
frames_t = []
for line in open(RUN / "tracks.jsonl", encoding="utf-8"):
    d = json.loads(line)
    frames_t.append(d["t"])
    for p in d["players"]:
        x, y, w, h = p["bbox"]
        tracks[p["id"]].append((d["t"], x + w / 2, y + h))  # 脚点

# 主演员判定: 与"持球者"代理=每帧最靠画面中央下方(进攻半场核心区)出现时长
def presence(tid):
    return len(tracks[tid])

# 选出场时间长+移动距离大的前4名
stats = []
for tid, pts in tracks.items():
    if len(pts) < 30:
        continue
    xs = [p[1] for p in pts]; ys = [p[2] for p in pts]
    move = sum(np.hypot(xs[i+1]-xs[i], ys[i+1]-ys[i]) for i in range(len(pts)-1))
    stats.append((tid, len(pts), move))
stats.sort(key=lambda s: -s[2])
main4 = [s[0] for s in stats[:4]] or [max(tracks, key=lambda k: len(tracks[k]))]
print("主要球员 track_id(按移动量):", main4, "| 各自移动px:", [int(s[2]) for s in stats[:4]])

# KD 代理=移动量最大且后期(t>15)仍在场; 队友=与KD距离在 t∈[1,6] 最近者(假挡拆贴身)
kd_tid = main4[0]
kd_pts = tracks[kd_tid]
kd_late = {t: (x, y) for t, x, y in kd_pts if t > 15}
def dist_at(tid, t, win=0.4):
    best = 1e9
    for tt, x, y in tracks[tid]:
        if abs(tt - t) < win:
            for kt, kx, ky in kd_pts:
                if abs(kt - t) < win:
                    best = min(best, np.hypot(x-kx, y-ky))
    return best
mate_tid, mate_d = None, 1e9
for tid in main4[1:]:
    dsum = np.mean([dist_at(tid, t) for t in np.arange(1.5, 5.5, 0.8)])
    if dsum < mate_d:
        mate_tid, mate_d = tid, dsum
print(f"KD={kd_tid}, 假挡拆队友={mate_tid}(早段平均距离{mate_d:.0f}px)")

# ---------- 2) 参考帧+跑位轨迹图 ----------
cap = cv2.VideoCapture(SRC)
cap.set(cv2.CAP_PROP_POS_MSEC, 18000)  # 用 make 前的进攻帧做底
ok, ref = False, None
for _ in range(5):
    ok, ref = cap.read()
    if ok: break
    cap.set(cv2.CAP_PROP_POS_MSEC, 17000 + _ * 300)
if not ok:
    cap.set(cv2.CAP_PROP_POS_MSEC, 0); ok, ref = cap.read()
assert ok, 'reference frame read failed' 
ref = cv2.resize(ref, (1920, 1080))
cap.release()

COLORS = {kd_tid: (0, 200, 255), mate_tid: (255, 200, 0)}  # KD黄/队友青(BGR)
for i, tid in enumerate(main4):
    if tid in COLORS: continue
    COLORS[tid] = [(180, 180, 180), (160, 100, 200), (120, 160, 120)][i % 3]

board = ref.copy()
overlay = np.zeros_like(board)
for tid in main4:
    pts = tracks[tid]
    step = max(1, len(pts) // 60)
    poly = np.array([(int(x), int(y - 40)) for _, x, y in pts[::step]], np.int32)  # 脚点上移40px画线
    cv2.polylines(overlay, [poly], False, COLORS[tid], 6, cv2.LINE_AA)
    # 方向箭头(轨迹中后段)
    if len(poly) > 8:
        a, b = poly[-8], poly[-1]
        cv2.arrowedLine(overlay, tuple(a), tuple(b), COLORS[tid], 8, cv2.LINE_AA, tipLength=0.04)
board = cv2.addWeighted(board, 0.72, overlay, 0.85, 0)
labels = {kd_tid: "KD(7)", mate_tid: "TM(10)"}
for tid in main4:
    pts = tracks[tid]
    _, x, y = pts[len(pts)//2]
    cv2.circle(board, (int(x), int(y-40)), 26, COLORS[tid], -1, cv2.LINE_AA)
    cv2.putText(board, labels.get(tid, f"#{tid}"), (int(x)-34, int(y-48)),
                cv2.FONT_HERSHEY_SIMPLEX, 0.9, (20, 20, 20), 5, cv2.LINE_AA)
    cv2.putText(board, labels.get(tid, f"#{tid}"), (int(x)-34, int(y-48)),
                cv2.FONT_HERSHEY_SIMPLEX, 0.9, (255, 255, 255), 2, cv2.LINE_AA)
cv2.putText(board, "Movement Map  KD off-ball screen fake -> iso drive -> tough finish (t=0-20s)",
            (40, 60), cv2.FONT_HERSHEY_SIMPLEX, 1.05, (255, 255, 255), 2, cv2.LINE_AA)
cv2.imwrite(str(RUN / "movement_map.png"), board)
print("movement_map.png saved")

# ---------- 3) 干净版视频: 徽章+KD尾迹+关键段聚光 ----------
W, H = 1920, 1080
cap = cv2.VideoCapture(SRC)
fps = cap.get(cv2.CAP_PROP_FPS)
out = cv2.VideoWriter(str(RUN / "clean_silent.mp4"), cv2.VideoWriter_fourcc(*"mp4v"), fps, (W, H))
fi = 0
while True:
    ok, frame = cap.read()
    if not ok:
        break
    t = fi / fps
    frame = cv2.resize(frame, (W, H))
    # 该帧 tracks
    ft = frames_t[fi] if fi < len(frames_t) else None
    fdict = {}
    if ft is not None:
        pass
    # 用时间找最近 tracks 帧
    if ft is None:
        out.write(frame); fi += 1; continue
    # players of nearest track line: 重新线性读代价高 -> 预载时保存每帧players
    # (预载: 见下方 frame_players dict)
    fi += 1
cap.release()
print("pass1 done")
