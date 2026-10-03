# -*- coding: utf-8 -*-
"""S3 骨骼过滤 v2：球场边界锁定（官方映射表）→ 界内 10 名球员。

v2 变更（2026-10-03，用户指令：用现成开源方案，勿手写识别）：
  - 关键点→世界坐标映射采用 **basketball-court-detection-2 官方表**
    （来源：github Ahmed-M0hamed/Basketball-Scoring-Analysis visualizations/homography.py
    的 points_mapping，全场 50×94ft，与我们 court_kpt.pt 同数据集训练——实证 93/102 帧通过）
  - 旧版自制映射（p27/29/31/38"可信四点"）已废弃：四点实际全在底线附近，远场外推病态
  - 白线拟合启发式已删除
  边界多边形 = 全场矩形四角经 H⁻¹ 投影像素并裁剪到画面（主镜头只看到部分球场）。
"""
import csv, json, sys, time
from pathlib import Path

import cv2
import numpy as np
import requests

ROOT = Path(r"D:\Desktop\NBA AWS")
TOOLS = ROOT / "tools"
POSE_IN = TOOLS / "pred_pose17" / "pose17.json"
COURT_CSV = TOOLS / "pred_court" / "pred_court.csv"
OUT_DIR = TOOLS / "pred_pose17"
FILTERED = OUT_DIR / "pose17_filtered.json"
STATS = OUT_DIR / "filter_stats.json"
VER_DIR = OUT_DIR / "verify"
BOUNDARY_JSON = OUT_DIR / "boundary.json"

BASE = "http://localhost:8080/api"
def _local_creds():
    import os, pathlib
    u = os.environ.get("CVAT_LOCAL_USER", "charles")
    env = pathlib.Path(__file__).resolve().parents[1] / "tools" / "cloud_env.local"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if line.startswith("CVAT_LOCAL_PW="):
                return u, line.split("=", 1)[1].strip()
    return u, os.environ.get("CVAT_LOCAL_PW", "")

USER, PWD = _local_creds()
S3_NAME = "S3-pose-17-137frames"

COCO17 = ["nose", "left_eye", "right_eye", "left_ear", "right_ear",
          "left_shoulder", "right_shoulder", "left_elbow", "right_elbow",
          "left_wrist", "right_wrist", "left_hip", "right_hip",
          "left_knee", "right_knee", "left_ankle", "right_ankle"]

# ---- 官方关键点表（basketball-court-detection-2，全场英尺 X∈[0,50] Y∈[0,94]）----
W48 = {
    27: (0, 0), 32: (50, 0), 5: (50, 94), 0: (0, 94),           # 四角
    28: (3, 0), 31: (47, 0), 24: (3, 14), 25: (47, 14), 19: (25, 29),   # 近端三分
    1: (3, 94), 4: (47, 94), 7: (3, 80), 8: (47, 80), 13: (25, 65),     # 远端三分
    29: (17, 0), 30: (33, 0), 21: (17, 19), 23: (33, 19), 22: (25, 19),  # 近端禁区
    9: (17, 94), 11: (33, 94), 2: (17, 75), 3: (33, 75), 10: (25, 75),   # 远端禁区
    15: (0, 47), 14: (50, 47), 16: (25, 47),                    # 中线三点
}

COURT_RECT_W = [(0, 0), (50, 0), (50, 94), (0, 94)]  # 全场边界四角
MARGIN = 2.0
KEEP_N = 10


def load_court():
    frames = {}
    for r in csv.DictReader(open(COURT_CSV)):
        d = frames.setdefault(r["frame"], [])
        d.append((int(r["pt_idx"]), float(r["x"]), float(r["y"]), float(r["conf"])))
    return frames


def homography(pts):
    """官方表 + RANSAC。参数经扫描标定：模板空间 15px(0.75ft，转播 JPEG 质量下的
    实际点位误差) + 深度展布 ≥15ft（防内点共线退化）。扫据见会话记录：
    0.25ft 只有 16 帧通过；0.75ft 98/102 且 span p50=94ft（远端地标正确纳入）。"""
    pairs = [(W48[i], (x, y)) for i, x, y, c in pts if i in W48 and c > 0.3]
    if len(pairs) < 4:
        return None, 0
    src = np.array([p[1] for p in pairs], np.float32).reshape(-1, 1, 2)  # 像素
    dst = np.array([[p[0][0] * 20.0, p[0][1] * 20.0] for p in pairs],
                   np.float32).reshape(-1, 1, 2)  # 模板像素（20px/ft）
    H, mask = cv2.findHomography(src, dst, cv2.RANSAC, 15.0)
    if H is None or mask is None or abs(np.linalg.det(H)) < 1e-7:
        return None, 0
    inl = mask.ravel() == 1
    n = int(inl.sum())
    if n < 4:
        return None, n
    wdst = dst.reshape(-1, 2)[inl]
    if (wdst[:, 1].max() - wdst[:, 1].min()) / 20.0 < 15:  # 深度展布 ≥15ft
        return None, n
    S = np.diag([1 / 20.0, 1 / 20.0, 1.0])
    return S @ H, n


def compute_hmap(pose, court):
    """机位聚类 + 跨帧池化 H。
    依据：转播主机位长静态 → 同机位各帧的角点像素构型几乎不变（sig 距离 <0.05）。
    单帧 4-6 个噪声点拟合不稳（松阈值外扩/紧阈值退化）；把同簇所有帧的对应点
    池化后用紧阈值 RANSAC（10px=0.5ft）求一个稳健 H，簇内共享。"""
    IMG_W, IMG_H = 1920.0, 1080.0
    SIG_PTS = (27, 29, 31, 32)  # 近端底线四特征（常检出、构型稳定）

    sig = {}
    for name, pts in court.items():
        v = [[x / IMG_W, y / IMG_H] for i, x, y, c in pts
             if i in SIG_PTS and c > 0.4]
        if len(v) >= 3:
            sig[name] = np.mean(np.array(v), axis=0)

    names = sorted(sig, key=lambda n: int(n[1:7]))
    clusters = []
    for n in names:
        hit = None
        for cl in clusters:
            if np.linalg.norm(sig[n] - cl["sig"]) < 0.05:
                hit = cl
                break
        if hit:
            hit["members"].append(n)
        else:
            clusters.append({"members": [n], "sig": sig[n].copy()})

    def pooled_H(members):
        pairs = []
        for n in members:
            for i, x, y, c in court[n]:
                if i in W48 and c > 0.35:
                    pairs.append((W48[i], (x, y)))
        if len(pairs) < 8:
            return None, 0
        src = np.array([p[1] for p in pairs], np.float32).reshape(-1, 1, 2)
        dst = np.array([[p[0][0] * 20.0, p[0][1] * 20.0] for p in pairs],
                       np.float32).reshape(-1, 1, 2)
        H, mask = cv2.findHomography(src, dst, cv2.RANSAC, 10.0)
        if H is None or mask is None or abs(np.linalg.det(H)) < 1e-7:
            return None, 0
        inl = mask.ravel() == 1
        n_in = int(inl.sum())
        if n_in < 8:
            return None, n_in
        w = dst.reshape(-1, 2)[inl]
        if (w[:, 1].max() - w[:, 1].min()) / 20.0 < 15:
            return None, n_in
        S = np.diag([1 / 20.0, 1 / 20.0, 1.0])
        return S @ H, n_in

    Hmap = {name: (None, 0) for name in pose}
    borrowed = []

    def per_frame_refine(H_pool, pts):
        """二级精化：池化 H 为种子，取该帧与预测一致的官方点（<25px）做 LSQ。
        吃掉簇内微小机位漂移；点不足或拟合差则回退池化 H。"""
        try:
            Hinv = np.linalg.inv(H_pool)
        except np.linalg.LinAlgError:
            return None
        pairs = [(W48[i], (x, y)) for i, x, y, c in pts if i in W48 and c > 0.3]
        if len(pairs) < 5:
            return None
        world = np.array([p[0] for p in pairs], np.float32).reshape(-1, 1, 2)
        pred_px = cv2.perspectiveTransform(world, Hinv).reshape(-1, 2)
        keep = [k for k, (p, pr) in enumerate(zip(pairs, pred_px))
                if np.linalg.norm(np.array(p[1]) - pr) < 25]
        if len(keep) < 6:
            return None
        wk = np.array([pairs[k][0] for k in keep], np.float32)
        if (wk[:, 1].max() - wk[:, 1].min()) < 15 or \
                (wk[:, 0].max() - wk[:, 0].min()) < 15:
            return None  # 精化点聚簇 → LSQ 会精确过拟合出退化 H
        src = np.array([pairs[k][1] for k in keep], np.float32).reshape(-1, 1, 2)
        dst = np.array([[pairs[k][0][0] * 20.0, pairs[k][0][1] * 20.0]
                        for k in keep], np.float32).reshape(-1, 1, 2)
        H = cv2.findHomography(src, dst, 0)[0]
        if H is None or abs(np.linalg.det(H)) < 1e-7:
            return None
        proj = cv2.perspectiveTransform(src, H).reshape(-1, 2)
        err = np.median(np.linalg.norm(proj - dst.reshape(-1, 2), axis=1))
        if err > 6:  # 0.3ft（模板像素）
            return None
        S = np.diag([1 / 20.0, 1 / 20.0, 1.0])
        Hf = S @ H
        # 角点一致性：精化 H 与池化 H 对全场四角的投影差须 <80px（防几何突变）
        try:
            rect = np.array([COURT_RECT_W], np.float32)
            c_pool = cv2.perspectiveTransform(rect, np.linalg.inv(H_pool)).reshape(-1, 2)
            c_ref = cv2.perspectiveTransform(rect, np.linalg.inv(Hf)).reshape(-1, 2)
        except np.linalg.LinAlgError:
            return None
        if np.linalg.norm(c_pool - c_ref, axis=1).max() > 80:
            return None
        return Hf

    for cl in clusters:
        H, n_in = pooled_H(cl["members"])
        if H is None:
            continue
        for m in cl["members"]:
            Hr = per_frame_refine(H, court.get(m) or [])
            Hmap[m] = (Hr or H, n_in)

    # 无检测帧：±60s 内最近的有 H 帧（同机位段内），官方点/人数分布无法验证时保守接受
    ok_names = [n for n, (H, _) in Hmap.items() if H is not None]
    for name in sorted(pose):
        if Hmap[name][0] is not None:
            continue
        t = int(name[1:7])
        near = min(ok_names, key=lambda n: abs(int(n[1:7]) - t), default=None)
        if near and abs(int(near[1:7]) - t) <= 60:
            Hmap[name] = (Hmap[near][0], -1)
            borrowed.append(name)
    return Hmap, borrowed


def _clip_seg(a, b, w, h, pad=5):
    d = b - a
    ts = [0.0, 1.0]
    for axis in range(2):
        if abs(d[axis]) < 1e-9:
            continue
        for bound in ((-pad, w + pad) if axis == 0 else (-pad, h + pad)):
            t = (bound - a[axis]) / d[axis]
            if 0 < t < 1:
                ts.append(t)
    ts.sort()
    if ts[-1] - ts[0] < 1e-6:
        return None
    return a + ts[0] * d, a + ts[-1] * d


def boundary_poly(H, w, h):
    """全场矩形投影像素并裁剪到画面 → 边界多边形（画面内可见部分）。"""
    try:
        Hinv = np.linalg.inv(H)
    except np.linalg.LinAlgError:
        return None
    if not np.all(np.isfinite(Hinv)):
        return None
    rect = cv2.perspectiveTransform(
        np.array([COURT_RECT_W], np.float32), Hinv).reshape(-1, 2)
    pts = []
    for k in range(4):
        seg = _clip_seg(rect[k], rect[(k + 1) % 4], w, h, pad=0)
        if seg is not None:
            pts.append(seg[0])
    if len(pts) < 3:
        return None
    return np.array(pts, np.float32)


def foot_of(person):
    k, s = person["kpts"], person["scores"]
    def ok(i): return s[i] >= 0.3
    if ok(15) and ok(16):
        return ((k[15][0] + k[16][0]) / 2, (k[15][1] + k[16][1]) / 2)
    if ok(11) and ok(12):
        return ((k[11][0] + k[12][0]) / 2, (k[11][1] + k[12][1]) / 2)
    vis = [k[i] for i in range(17) if ok(i)]
    if not vis:
        return None
    xs = [p[0] for p in vis]; ys = [p[1] for p in vis]
    return (sum(xs) / len(xs), max(ys))


def person_h(person):
    s, k = person["scores"], person["kpts"]
    vis = [k[i][1] for i in range(17) if s[i] >= 0.3]
    return (max(vis) - min(vis)) if len(vis) >= 2 else 0


def torso_bonus(img, person):
    k, s = person["kpts"], person["scores"]
    sh = [k[i] for i in (5, 6) if s[i] >= 0.3]
    if not sh or img is None:
        return 0.3
    cx = int(sum(p[0] for p in sh) / len(sh))
    cy = int(sum(p[1] for p in sh) / len(sh) + 0.12 * person_h(person))
    x0, x1 = max(0, cx - 6), min(img.shape[1], cx + 6)
    y0, y1 = max(0, cy - 4), min(img.shape[0], cy + 6)
    if x1 <= x0 or y1 <= y0:
        return 0.3
    patch = cv2.cvtColor(img[y0:y1, x0:x1], cv2.COLOR_BGR2HSV)
    S, V = patch[..., 1].mean(), patch[..., 2].mean()
    if V > 165 and S < 55:
        return 0.5   # 白色球衣
    if S > 70:
        return 0.6   # 彩色球衣
    return 0.05      # 灰/黑 → 裁判嫌疑


def insideness(w):
    x, y = w
    d = min(x + MARGIN, 50 + MARGIN - x, y + MARGIN, 94 + MARGIN - y)
    return max(0.0, min(d, 8.0)) / 8.0


def cmd_filter():
    pose = json.load(open(POSE_IN))
    court = load_court()
    frames_dir = TOOLS / "annot_frames"
    img_cache = {}
    result, stats = {}, {"frames": {}, "dropped_outside": 0, "dropped_rank": 0,
                         "fallback_roi": [], "H_borrowed": [], "kept_total": 0,
                         "persons_total": 0}
    VER_DIR.mkdir(exist_ok=True)

    Hmap, borrowed = compute_hmap(pose, court)
    stats["H_borrowed"] = borrowed

    boundary = {}
    for name in sorted(pose):
        H, n_inl = Hmap[name]
        if H is None:
            continue
        img = cv2.imread(str(frames_dir / name))
        if img is None:
            continue
        poly = boundary_poly(H, img.shape[1], img.shape[0])
        boundary[name] = poly.tolist() if poly is not None else None
    stats["poly_ok"] = sum(1 for v in boundary.values() if v)
    json.dump(boundary, open(BOUNDARY_JSON, "w"))

    for name in sorted(pose):
        persons = pose[name]
        stats["persons_total"] += len(persons)
        H, n_inl = Hmap[name]
        kept, dropped_out, dropped_rank = [], [], []
        jpg = frames_dir / name
        if jpg.exists() and name not in img_cache:
            img_cache[name] = cv2.imread(str(jpg))
            if len(img_cache) > 6:
                img_cache.pop(next(iter(img_cache)))
        ctx_img = img_cache.get(name)

        if H is not None:
            cands = []
            for p in persons:
                f = foot_of(p)
                if f is None:
                    continue
                # 确定性球员尺寸门（features_all 先验 ph≈130-190@1080p）：
                # 远端 H 误差可致观众漏入，身高门独立于几何兜底
                ph = person_h(p)
                if not (110 <= ph <= 340):
                    dropped_out.append(p)
                    continue
                w = cv2.perspectiveTransform(
                    np.array([[[f[0], f[1]]]], np.float32), H).reshape(2)
                inside = (-MARGIN <= w[0] <= 50 + MARGIN and
                          -MARGIN <= w[1] <= 94 + MARGIN)
                if inside:
                    cands.append((0.6 * insideness(w) + 0.4 * torso_bonus(ctx_img, p), p))
                else:
                    dropped_out.append(p)
            cands.sort(key=lambda c: -c[0])
            kept = [c[1] for c in cands[:KEEP_N]]
            dropped_rank = [c[1] for c in cands[KEEP_N:]]
        else:
            stats["fallback_roi"].append(name)
            f_of = [(p, foot_of(p)) for p in persons]
            gamey = [p for p, f in f_of
                     if f is not None and 110 <= person_h(p) <= 340
                     and 240 <= f[1] <= 1040]
            kept = sorted(gamey, key=lambda p: -person_h(p))[:KEEP_N] \
                if len(gamey) >= 6 else []

        result[name] = kept
        stats["kept_total"] += len(kept)
        stats["dropped_outside"] += len(dropped_out)
        stats["dropped_rank"] += len(dropped_rank)
        stats["frames"][name] = {"H_ok": H is not None, "inliers": n_inl,
                                 "persons": len(persons), "kept": len(kept),
                                 "dropped_out": len(dropped_out),
                                 "dropped_rank_ref_suspect": len(dropped_rank)}

    json.dump(result, open(FILTERED, "w"))
    json.dump(stats, open(STATS, "w"), ensure_ascii=False, indent=1)
    print(json.dumps({k: v for k, v in stats.items() if k != "frames"},
                     ensure_ascii=False)[:600])
    print("fallback frames:", len(stats["fallback_roi"]))

    # ---- 可视化抽检 ----
    names_sorted = sorted(pose)
    sample = names_sorted[::max(1, len(names_sorted) // 12)][:12]
    for name in sample:
        img = cv2.imread(str(frames_dir / name))
        if img is None:
            continue
        poly = boundary.get(name)
        if poly:
            cv2.polylines(img, [np.array(poly, np.int32)], True, (0, 255, 136), 3)
        Hs = Hmap.get(name, (None, 0))[0]
        cands, outs = [], []
        for p in pose[name]:
            f = foot_of(p)
            if f is None or Hs is None:
                if f is not None:
                    outs.append(f)
                continue
            w = cv2.perspectiveTransform(
                np.array([[[f[0], f[1]]]], np.float32), Hs).reshape(2)
            if -MARGIN <= w[0] <= 50 + MARGIN and -MARGIN <= w[1] <= 94 + MARGIN:
                cands.append((0.6 * insideness(w) + 0.3, p, f))
            else:
                outs.append(f)
        cands.sort(key=lambda c: -c[0])
        for _, p, f in cands[:KEEP_N]:
            cv2.circle(img, (int(f[0]), int(f[1])), 7, (0, 220, 0), -1)
        for _, p, f in cands[KEEP_N:]:
            cv2.circle(img, (int(f[0]), int(f[1])), 7, (0, 140, 255), -1)
        for f in outs:
            cv2.circle(img, (int(f[0]), int(f[1])), 5, (0, 0, 255), -1)
        tag = "OFFICIAL-MAP" if Hs is not None else "ROI"
        cv2.putText(img, f"{name} [{tag}] green=keep orange=rank-drop red=outside",
                    (12, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
        cv2.imwrite(str(VER_DIR / f"viz_{name}"), img)
    print("verify sheets ->", VER_DIR)


def cmd_upload():
    s = requests.Session()
    key = s.post(f"{BASE}/auth/login", json={"username": USER, "password": PWD}).json()["key"]
    h = {"Authorization": f"Token {key}"}
    r = s.get(f"{BASE}/tasks", headers=h, params={"name": S3_NAME}).json()
    tid = r["results"][0]["id"]
    lab_url = s.get(f"{BASE}/tasks/{tid}", headers=h).json()["labels"]["url"]
    labels = []
    page = 1
    while True:
        d = s.get(lab_url, headers=h, params={"page": page}).json()
        labels += d["results"]
        if not d.get("next"):
            break
        page += 1
    main = next(l for l in labels if l["name"] == "person")
    sub_ids = {sl["name"]: sl["id"] for sl in main["sublabels"]}
    main_id = main["id"]

    if not any(l["name"] == "court_poly" for l in labels):
        r = s.patch(f"{BASE}/tasks/{tid}", headers={**h, "Content-Type": "application/json"},
                    json={"labels": [{"name": "court_poly", "type": "polygon",
                                      "color": "#00ff88", "attributes": []}]})
        print("add court_poly label:", r.status_code)
        labels = s.get(lab_url, headers=h).json()["results"]
    poly_id = next(l["id"] for l in labels if l["name"] == "court_poly")

    meta = s.get(f"{BASE}/tasks/{tid}/data/meta", headers=h).json()
    frames_field = meta["frames"] if isinstance(meta, dict) and "frames" in meta else meta
    frame_names = [f["name"] if isinstance(f, dict) else str(f) for f in frames_field]

    pred = json.load(open(FILTERED))
    boundary = json.load(open(BOUNDARY_JSON))
    jobs = s.get(f"{BASE}/jobs", headers=h, params={"task_id": tid}).json()["results"]
    n_ok = 0
    for j in sorted(jobs, key=lambda x: x["start_frame"]):
        shapes = []
        for fid in range(j["start_frame"], j["stop_frame"] + 1):
            fname = frame_names[fid] if fid < len(frame_names) else None
            if fname:
                poly = boundary.get(fname)
                if poly:
                    shapes.append({
                        "type": "polygon", "label_id": poly_id, "frame": fid,
                        "points": [round(float(v), 1) for pt in poly for v in pt],
                        "z_order": 0, "outside": False, "occluded": False,
                        "source": "auto",
                    })
            for pid, person in enumerate(pred.get(fname) or []):
                elements = []
                for i, n in enumerate(COCO17):
                    x, y = float(person["kpts"][i][0]), float(person["kpts"][i][1])
                    elements.append({
                        "type": "points", "label_id": sub_ids[n], "frame": fid,
                        "points": [round(x, 1), round(y, 1)],
                        "outside": float(person["scores"][i]) < 0.3,
                        "occluded": False, "source": "manual",
                    })
                shapes.append({
                    "type": "skeleton", "label_id": main_id, "frame": fid,
                    "points": [], "elements": elements,
                    "z_order": pid + 2, "outside": False, "occluded": False,
                    "source": "manual",
                })
        payload = {"version": 0, "tags": [], "shapes": shapes, "tracks": []}
        r = s.put(f"{BASE}/jobs/{j['id']}/annotations",
                  headers={**h, "Content-Type": "application/json",
                           "Accept": "application/vnd.cvat+json"},
                  json=payload)
        n_ok += r.status_code == 200
        print(f"job {j['id']}: {r.status_code} shapes={len(shapes)}", flush=True)
    print("done jobs:", n_ok, "/", len(jobs))


if __name__ == "__main__":
    {"filter": cmd_filter, "upload": cmd_upload}[
        sys.argv[1] if len(sys.argv) > 1 else "filter"]()
