# -*- coding: utf-8 -*-
"""干净版渲染 pass2: 徽章+KD尾迹+假挡拆传球线+make聚光 — 替代1045锥的克制呈现(chooser纪律≤6元素)"""
import json, cv2, numpy as np
from pathlib import Path
from collections import defaultdict

RUN = Path("artifacts/runs/20261010-181725-507d3106bf89")
SRC = r"D:/下载/single.mp4"
W, H = 1920, 1080

# 预载
tracks = defaultdict(list)
frame_players = []
frames_t = []
for line in open(RUN / "tracks.jsonl", encoding="utf-8"):
    d = json.loads(line)
    frames_t.append(d["t"])
    arr = []
    for p in d["players"]:
        x, y, w, h = p["bbox"]
        cx, cy = x + w / 2, y + h / 2
        arr.append((p["id"], cx, cy, h))
        tracks[p["id"]].append((d["t"], x + w / 2, y + h))
    frame_players.append(arr)

stats = []
for tid, pts in tracks.items():
    if len(pts) < 30: continue
    xs = [p[1] for p in pts]; ys = [p[2] for p in pts]
    move = sum(np.hypot(xs[i+1]-xs[i], ys[i+1]-ys[i]) for i in range(len(pts)-1))
    stats.append((tid, move))
stats.sort(key=lambda s: -s[1])
main4 = [s[0] for s in stats[:4]]
kd_tid = main4[0]
kd_pts = tracks[kd_tid]
def dist_mean(tid, t0, t1):
    ds = []
    for t in np.arange(t0, t1, 0.8):
        a = [(x, y) for tt, x, y in tracks[tid] if abs(tt-t) < 0.4]
        b = [(x, y) for tt, x, y in kd_pts if abs(tt-t) < 0.4]
        if a and b: ds.append(np.hypot(a[0][0]-b[0][0], a[0][1]-b[0][1]))
    return np.mean(ds) if ds else 1e9
mate_tid = min(main4[1:], key=lambda tid: dist_mean(tid, 1.5, 5.5))
COLORS = {kd_tid: (30, 200, 255), mate_tid: (0, 200, 0)}  # BGR: KD黄/队友绿
palette = [(180, 180, 180), (200, 100, 160)]
ci = 0
for tid in main4:
    if tid not in COLORS:
        COLORS[tid] = palette[ci % 2]; ci += 1
LABELS = {kd_tid: "KD", mate_tid: "TM10"}

cap = cv2.VideoCapture(SRC)
fps = cap.get(cv2.CAP_PROP_FPS)
out = cv2.VideoWriter(str(RUN / "clean_silent.mp4"), cv2.VideoWriter_fourcc(*"mp4v"), fps, (W, H))
fi = 0
kd_hist = []
while True:
    ok, frame = cap.read()
    if not ok: break
    t = frames_t[fi] if fi < len(frames_t) else fi / fps
    frame = cv2.resize(frame, (W, H))
    players = frame_players[fi] if fi < len(frame_players) else []
    # 1) 徽章(所有在场球员)
    for pid, cx, cy, ph in players:
        col = COLORS.get(pid, (200, 200, 200))
        r = max(16, int(ph * 0.10))
        cv2.circle(frame, (int(cx), int(cy - ph * 0.42)), r, col, -1, cv2.LINE_AA)
        cv2.putText(frame, LABELS.get(pid, str(pid)), (int(cx) - r, int(cy - ph * 0.42) + r // 2),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.62, (15, 15, 15), 3, cv2.LINE_AA)
    # 2) KD 尾迹(近2.5s, 渐隐)
    cur = [(tt, x, y) for tt, x, y in kd_pts if 0 <= t - tt <= 2.5]
    if cur:
        for i in range(1, len(cur)):
            a, b = cur[i-1], cur[i]
            alpha = i / len(cur)
            cv2.line(frame, (int(a[1]), int(a[2]-40)), (int(b[1]), int(b[2]-40)),
                     COLORS[kd_tid], max(2, int(9*alpha)), cv2.LINE_AA)
    # 3) 假挡拆段(t 1.5-5.5): KD↔TM10 虚线传球/掩护沟通线
    if 1.5 <= t <= 5.5:
        a = [(x, y) for tt, x, y in tracks[kd_tid] if abs(tt-t) < 0.3]
        b = [(x, y) for tt, x, y in tracks[mate_tid] if abs(tt-t) < 0.3]
        if a and b:
            pa = (int(a[0][0]), int(a[0][1]-60)); pb = (int(b[0][0]), int(b[0][1]-60))
            for k in range(0, 100, 18):
                p1 = (pa[0] + (pb[0]-pa[0])*k//100, pa[1] + (pb[1]-pa[1])*k//100)
                p2 = (pa[0] + (pb[0]-pa[0])*min(k+9, 100)//100, pa[1] + (pb[1]-pa[1])*min(k+9, 100)//100)
                cv2.line(frame, p1, p2, (0, 200, 0), 4, cv2.LINE_AA)
            cv2.putText(frame, "fake PnR", (min(pa[0], pb[0]), min(pa[1], pb[1]) - 24),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.85, (0, 230, 0), 2, cv2.LINE_AA)
    # 4) make 聚光(t 18.8-20.4): KD 位置脉冲圈
    if 18.8 <= t <= 20.4:
        cur = [(x, y) for tt, x, y in kd_pts if abs(tt-t) < 0.3]
        if cur:
            x, y = cur[0]
            pulse = 40 + int(26 * np.sin(t * 9))
            cv2.circle(frame, (int(x), int(y-70)), pulse, (30, 200, 255), 5, cv2.LINE_AA)
            cv2.putText(frame, "TOUGH FINISH", (int(x)-120, int(y-140)),
                        cv2.FONT_HERSHEY_SIMPLEX, 1.0, (30, 220, 255), 3, cv2.LINE_AA)
    cv2.putText(frame, f"t={t:05.2f}s", (W-190, 52), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (255,255,255), 2, cv2.LINE_AA)
    out.write(frame)
    fi += 1
cap.release(); out.release()
print("clean_silent.mp4 done, frames:", fi)
