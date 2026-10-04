# -*- coding: utf-8 -*-
"""离线预标注 v2：FTv3+ByteTrack 轨迹 + 逐帧球场单应（镜头移动适配）。

v2 变更（用户裁定 2026-10-03）：
  1. 边界不再固定——每帧跑 court_kpt + 官方映射表 RANSAC 求 H，
     投影全场矩形（本地 2D 球场平面计算→逐帧投影）；失败才时间就近借 B0。
  2. ByteTrack 轨迹 ID（persist 跨帧）→ 删一个误标=删整条轨迹（CVAT 插值同构）。
输出: fast_data/<batch>/pose/chunk_XXXX.json（每帧 {t,boundary,boundary_src,kept[{kpts,scores,tid}]}）
"""
import csv
import json
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(r"D:\Desktop\NBA AWS")
TOOLS = ROOT / "tools"
FTV3 = ROOT / "_annot" / "runs" / "pose_finetune" / "weights" / "best.pt"
COURT_KPT = ROOT / "_annot" / "spatial" / "court_kpt.pt"
B0 = TOOLS / "boundary_annot"
PRED_COURT_137 = TOOLS / "pred_court" / "pred_court.csv"

CHUNK = 200
KEEP_N = 10
MARGIN_FT = 6.0    # 3D 边界界外裕量（救球探身 0-6ft 属实，看台远超）
INTERP_MAX_GAP = 8  # 轨迹插值上限（帧）：≤0.32s 的快速运动漏检间隙线性补全

W48 = {  # basketball-court-detection-2 官方表（全场 50×94ft，X 沿短轴 0-50，Y 纵深 0-94）
    27: (0, 0), 32: (50, 0), 5: (50, 94), 0: (0, 94),
    28: (3, 0), 31: (47, 0), 24: (3, 14), 25: (47, 14), 19: (25, 29),
    1: (3, 94), 4: (47, 94), 7: (3, 80), 8: (47, 80), 13: (25, 65),
    29: (17, 0), 30: (33, 0), 21: (17, 19), 23: (33, 19), 22: (25, 19),
    9: (17, 94), 11: (33, 94), 2: (17, 75), 3: (33, 75), 10: (25, 75),
    15: (0, 47), 14: (50, 47), 16: (25, 47),
}
COURT_RECT = [(0, 0), (50, 0), (50, 94), (0, 94)]


def frame_homography(court_model, path):
    """该帧 court 检测 → 官方表 RANSAC → (H 像素→世界 | None)。"""
    r = court_model(str(path), conf=0.3, imgsz=1280, device="cpu",
                    verbose=False)[0]
    if r.keypoints is None or len(r.keypoints) == 0:
        return None
    k = r.keypoints.data[0].cpu().numpy()
    pairs = [(W48[i], (float(k[i, 0]), float(k[i, 1])))
             for i in W48 if k[i, 2] > 0.3]
    if len(pairs) < 4:
        return None
    src = np.array([p[1] for p in pairs], np.float32).reshape(-1, 1, 2)
    dst = np.array([[p[0][0] * 20, p[0][1] * 20] for p in pairs],
                   np.float32).reshape(-1, 1, 2)
    H, mask = cv2.findHomography(src, dst, cv2.RANSAC, 15.0)
    if H is None or mask is None or abs(np.linalg.det(H)) < 1e-7:
        return None
    inl = mask.ravel() == 1
    if inl.sum() < 4:
        return None
    w = dst.reshape(-1, 2)[inl]
    if (w[:, 1].max() - w[:, 1].min()) / 20.0 < 15:
        return None
    return np.linalg.inv(np.diag([20, 20, 1]) @ H)  # 世界→像素


def clip_poly(poly, w, h):
    pts = [list(p) for p in poly]

    def clip_edge(pts, inside, inter):
        out = []
        for i, cur in enumerate(pts):
            prev = pts[i - 1]
            ci, pi = inside(cur), inside(prev)
            if ci:
                if not pi:
                    out.append(inter(prev, cur))
                out.append(cur)
            elif pi:
                out.append(inter(prev, cur))
        return out

    def ix(x0):
        return lambda a, b: [x0, a[1] + (x0 - a[0]) / (b[0] - a[0]) * (b[1] - a[1])]
    def iy(y0):
        return lambda a, b: [a[0] + (y0 - a[0]) / (b[1] - a[1]) * (b[0] - a[0]), y0]
    for fn, ins in [(ix(0), lambda p: p[0] >= 0), (ix(w), lambda p: p[0] <= w),
                    (iy(0), lambda p: p[1] >= 0), (iy(h), lambda p: p[1] <= h)]:
        pts = clip_edge(pts, ins, fn)
        if not pts:
            return None
    return np.array(pts, np.float32)


def load_b0_boundaries():
    clicks = json.load(open(B0 / "clicks.json", encoding="utf-8"))
    reps = json.load(open(B0 / "representatives.json", encoding="utf-8"))
    entries = []
    for r in reps:
        c = clicks.get(r["file"])
        if c and c.get("mode") in ("pts", "lines") and c.get("poly"):
            entries.append({"ts": r["member_ts"], "poly": c["poly"]})
    return entries


def nearest_poly(entries, t, max_gap=45.0):
    best, bg = None, 1e9
    for e in entries:
        for m in e["ts"]:
            g = abs(m - t)
            if g < bg:
                bg, best = g, e["poly"]
    return best if bg <= max_gap else None


def foot_of(p):
    k, s = p["kpts"], p["scores"]
    ok = lambda i: s[i] >= 0.3
    if ok(15) and ok(16):
        return ((k[15][0] + k[16][0]) / 2, (k[15][1] + k[16][1]) / 2)
    if ok(11) and ok(12):
        return ((k[11][0] + k[12][0]) / 2, (k[11][1] + k[12][1]) / 2)
    vis = [k[i] for i in range(17) if ok(i)]
    if not vis:
        return None
    return (sum(q[0] for q in vis) / len(vis), max(q[1] for q in vis))


def person_h(p):
    s, k = p["scores"], p["kpts"]
    vis = [k[i][1] for i in range(17) if s[i] >= 0.3]
    return (max(vis) - min(vis)) if len(vis) >= 2 else 0


def torso_bonus(img, p):
    k, s = p["kpts"], p["scores"]
    sh = [k[i] for i in (5, 6) if s[i] >= 0.3]
    if not sh or img is None:
        return 0.3
    cx = int(sum(q[0] for q in sh) / len(sh))
    cy = int(sum(q[1] for q in sh) / len(sh) + 0.12 * person_h(p))
    x0, x1 = max(0, cx - 6), min(img.shape[1], cx + 6)
    y0, y1 = max(0, cy - 4), min(img.shape[0], cy + 4)
    if x1 <= x0 or y1 <= y0:
        return 0.3
    patch = cv2.cvtColor(img[y0:y1, x0:x1], cv2.COLOR_BGR2HSV)
    S, V = patch[..., 1].mean(), patch[..., 2].mean()
    if V > 165 and S < 55:
        return 0.5
    if S > 70:
        return 0.6
    return 0.05


def interp_tracks(out, frames_in_chunk):
    """时序补全：对同一 tid 的漏检间隙（≤INTERP_MAX_GAP 帧）线性插值 kpts/scores。

    快速运动/低帧率下的检测器丢帧是 FTv3 已知短板——ByteTrack tid 在间隙两端可见，
    中间帧插补出伪观测（interp=true 标记，下游训练/审阅可区分真检与插补）。
    """
    seq = [fr["file"] for fr in frames_in_chunk]
    by_tid = {}
    for f in seq:
        for p in out.get(f, {}).get("kept", []):
            if p.get("tid") is not None:
                by_tid.setdefault(p["tid"], []).append(f)
    for tid, fs in by_tid.items():
        idx = sorted(seq.index(f) for f in set(fs))
        for a, b in zip(idx, idx[1:]):
            gap = b - a
            if 1 < gap <= INTERP_MAX_GAP:
                pa = next(p for p in out[seq[a]]["kept"] if p["tid"] == tid)
                pb = next(p for p in out[seq[b]]["kept"] if p["tid"] == tid)
                for k in range(a + 1, b):
                    r = (k - a) / gap
                    q = {"kpts": [[round(pa["kpts"][j][0] * (1 - r) + pb["kpts"][j][0] * r, 1),
                                   round(pa["kpts"][j][1] * (1 - r) + pb["kpts"][j][1] * r, 1)]
                                  for j in range(len(pa["kpts"]))],
                         "scores": [round(s * (1 - r) + t * r, 3) for s, t in zip(pa["scores"], pb["scores"])],
                         "tid": tid, "interp": True,
                         "cls": pa.get("cls", "player")}
                    out.setdefault(seq[k], {"t": None, "kept": []})["kept"].append(q)


def main(batch):
    from ultralytics import YOLO
    bd = ROOT / "tools" / "fast_data" / batch
    manifest = json.load(open(bd / "manifest.json", encoding="utf-8"))
    posedir = bd / "pose"
    posedir.mkdir(exist_ok=True)
    entries = load_b0_boundaries()

    pose_model = YOLO(str(FTV3))
    court_model = YOLO(str(COURT_KPT))
    frames = manifest["frames"]
    done = {p.stem for p in posedir.glob("chunk_*.json")}

    for ci in range(0, len(frames), CHUNK):
        if f"chunk_{ci:04d}" in done:
            continue
        out = {}
        results = pose_model.track(
            [str(bd / "img" / fr["file"]) for fr in frames[ci:ci + CHUNK]],
            conf=0.25, imgsz=1280, device="cpu", persist=True,
            tracker="bytetrack.yaml", verbose=False)
        for fr, r in zip(frames[ci:ci + CHUNK], results):
            path = bd / "img" / fr["file"]
            persons = []
            if r.keypoints is not None and r.boxes is not None and \
                    r.boxes.id is not None:
                kps = r.keypoints.data.cpu().numpy()
                tids = r.boxes.id.cpu().numpy().astype(int)
                for kp, tid in zip(kps, tids):
                    persons.append({"kpts": [[float(x), float(y)] for x, y in kp[:, :2]],
                                    "scores": [float(s) for s in kp[:, 2]],
                                    "tid": int(tid)})
            # 逐帧球场平面（镜头移动适配）
            H = frame_homography(court_model, path)
            if H is not None:
                img = cv2.imread(str(path))
                h, w = img.shape[:2]
                raw = cv2.perspectiveTransform(
                    np.array([COURT_RECT], np.float32), H).reshape(-1, 2)
                poly = clip_poly(raw, w, h)
                bsrc = "frame"
            else:
                poly_b = nearest_poly(entries, fr["t"])
                poly = np.array(poly_b, np.float32) if poly_b else None
                bsrc = "borrowed" if poly is not None else "none"
            kept = []
            img = cv2.imread(str(path))
            if poly is not None:
                cands = []
                for p in persons:
                    f2 = foot_of(p)
                    if f2 is None or not (110 <= person_h(p) <= 340):
                        continue
                    # 3D 边界判定（脚点世界投影）：边界=竖直平面（带 Z 轴纵深）——只看脚点落点，
                    # 头部越线不误杀（探身救球）。有 H 用世界域判定（真 3D），无 H 回退 2D 多边形。
                    if H is not None:
                        wpt = H @ np.array([f2[0], f2[1], 1.0])
                        wx, wy = wpt[0] / wpt[2], wpt[1] / wpt[2]
                        inside3d = (-MARGIN_FT <= wx <= 50 + MARGIN_FT) and (-MARGIN_FT <= wy <= 94 + MARGIN_FT)
                        d = 30.0 if inside3d else -30.0
                    else:
                        d = cv2.pointPolygonTest(poly, (float(f2[0]), float(f2[1])), True)
                    if d >= -8:
                        ins = max(0.0, min(d, 60.0)) / 60.0
                        tb = torso_bonus(img, p)
                        cands.append((0.6 * ins + 0.4 * tb, p, tb))
                cands.sort(key=lambda c: -c[0])
                kept = []
                for rank, (_, p, tb) in enumerate(cands[:KEEP_N + 4]):  # 多留灰衣候选供裁判后处理/负类采样
                    p2 = dict(p)
                    p2["cls"] = "referee?" if tb < 0.5 else "player"  # 灰衣证据，最终由离线聚类定判
                    p2["torso_score"] = round(float(tb), 3)
                    if rank < KEEP_N or tb < 0.5:
                        kept.append(p2)
            else:
                kept = []
                for p in persons:
                    if 110 <= person_h(p) <= 340:
                        q = dict(p); q.setdefault("cls", "player")
                        kept.append(q)
                kept = kept[:KEEP_N]
            out[fr["file"]] = {"t": fr["t"], "boundary": poly.tolist() if poly is not None else None,
                               "boundary_src": bsrc, "n_raw": len(persons), "kept": kept}
        interp_tracks(out, frames[ci:ci + CHUNK])
        (posedir / f"chunk_{ci:04d}.json").write_text(json.dumps(out))
        print(f"chunk {ci} done ({min(ci+CHUNK,len(frames))}/{len(frames)})", flush=True)
    (posedir / "DONE").write_text("ok")
    print("ALL DONE")


if __name__ == "__main__":
    main(sys.argv[1])
