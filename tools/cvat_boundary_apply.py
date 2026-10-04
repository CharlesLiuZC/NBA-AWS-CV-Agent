# -*- coding: utf-8 -*-
"""人工边界传播：clicks.json → 每个标注簇的多边形 → S3 全帧过滤+上传。

用法: python cvat_boundary_apply.py apply|upload
  apply : S3 137 帧 → 分配到点选簇（dhash 最近）→ 点在多边形过滤 → 覆写
          pred_pose17/{pose17_filtered.json, boundary.json} + verify 表
  upload: 复用 cvat_s3_filter.cmd_upload 上传（骨骼+court_poly）
"""
import csv, json, sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(r"D:\Desktop\NBA AWS")
TOOLS = ROOT / "tools"
AN = TOOLS / "boundary_annot"
FRAMES137 = TOOLS / "annot_frames"
POSE = TOOLS / "pred_pose17" / "pose17.json"
OUT_DIR = TOOLS / "pred_pose17"
VER = OUT_DIR / "verify"
KEEP_N = 10
HAM_THRESH = 30  # dhash 汉明距离上限（超过视为不同画面→回退模型边界）


def dhash_path(path, hash_size=8):
    img = cv2.imread(str(path))
    if img is None:
        return None
    g = cv2.cvtColor(cv2.resize(img, (hash_size + 1, hash_size)), cv2.COLOR_BGR2GRAY)
    return sum(int(b) << i for i, b in enumerate((g[:, 1:] > g[:, :-1]).flatten()))


def foot_of(person):
    k, s = person["kpts"], person["scores"]
    ok = lambda i: s[i] >= 0.3
    if ok(15) and ok(16):
        return ((k[15][0] + k[16][0]) / 2, (k[15][1] + k[16][1]) / 2)
    if ok(11) and ok(12):
        return ((k[11][0] + k[12][0]) / 2, (k[11][1] + k[12][1]) / 2)
    vis = [k[i] for i in range(17) if ok(i)]
    if not vis:
        return None
    return (sum(p[0] for p in vis) / len(vis), max(p[1] for p in vis))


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
        return 0.5
    if S > 70:
        return 0.6
    return 0.05


def clip_poly(poly, w, h):
    """Sutherland–Hodgman 裁剪到画面矩形（线段模式角点可能在画外）。"""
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

    def inter_x(x0):
        def f(a, b):
            t = (x0 - a[0]) / (b[0] - a[0])
            return [x0, a[1] + t * (b[1] - a[1])]
        return f

    def inter_y(y0):
        def f(a, b):
            t = (y0 - a[1]) / (b[1] - a[1])
            return [a[0] + t * (b[0] - a[0]), y0]
        return f

    for fn, inside in [
        (inter_x(0), lambda p: p[0] >= 0), (inter_x(w), lambda p: p[0] <= w),
        (inter_y(0), lambda p: p[1] >= 0), (inter_y(h), lambda p: p[1] <= h),
    ]:
        pts = clip_edge(pts, inside, fn)
        if not pts:
            return None
    return np.array(pts, np.float32)


def apply():
    clicks = json.load(open(AN / "clicks.json", encoding="utf-8"))
    reps = json.load(open(AN / "representatives.json", encoding="utf-8"))
    member_sigs = json.load(open(AN / "member_sigs.json", encoding="utf-8"))

    manual = [r for r in reps
              if clicks.get(r["file"], {}).get("mode") in ("pts", "lines")]
    print(f"人工点选簇: {len(manual)}/{len(reps)}")
    if not manual:
        raise SystemExit("clicks.json 无 pts 模式条目，先完成点选")

    model_boundary = json.load(open(OUT_DIR / "boundary.json", encoding="utf-8"))
    model_filtered = json.load(open(OUT_DIR / "pose17_filtered.json", encoding="utf-8"))

    # S3 帧的机位签名（与代表帧同源：pred_court.csv 底线四点）
    SIG = (27, 29, 31, 32)
    s3_frames = {}
    for r in csv.DictReader(open(TOOLS / "pred_court" / "pred_court.csv")):
        s3_frames.setdefault(r["frame"], []).append(
            (int(r["pt_idx"]), float(r["x"]), float(r["y"]), float(r["conf"]),
             float(r["W"]), float(r["H"])))

    def s3_sig(name):
        pts = s3_frames.get(name)
        if not pts:
            return None
        v = [[x / pts[0][4], y / pts[0][5]] for i, x, y, c, _, _ in pts
             if i in SIG and c > 0.4]
        return np.mean(np.array(v), axis=0) if len(v) >= 3 else None

    pose = json.load(open(POSE, encoding="utf-8"))
    result, boundary = {}, {}
    img_cache = {}
    stats = {"manual": 0, "fallback_model": 0, "empty": 0, "assign_by_time": 0}
    for name in sorted(pose):
        persons = pose[name]
        fp = FRAMES137 / name
        t_frame = int(name[1:7])
        sg = s3_sig(name)
        best, best_d = None, 1e9
        for r in manual:
            if sg is not None:
                d = float(np.linalg.norm(sg - np.array(r["sig"])))
            else:
                d = 1e9
            if d < best_d:
                best_d, best = d, r
        # 签名不可用或太远 → 时间就近（±150s）
        if best is None or best_d > 0.08:
            near = min(manual, key=lambda r: min(
                abs(t - t_frame) for t in r["member_ts"]), default=None)
            if near and min(abs(t - t_frame) for t in near["member_ts"]) <= 150:
                best, stats["assign_by_time"] = near, stats["assign_by_time"] + 1
        poly = None
        if best is not None:
            cdata = clicks[best["file"]]
            if cdata.get("poly"):  # v2：线段/四角模式均预存 poly
                raw = np.array(cdata["poly"], np.float32)
            elif cdata.get("pts"):
                raw = cv2.convexHull(
                    np.array(cdata["pts"][:4], np.float32)).reshape(-1, 2)
            else:
                raw = None
            if raw is not None:
                img0 = cv2.imread(str(FRAMES137 / name))
                h0, w0 = (img0.shape[:2] if img0 is not None else (1080, 1920))
                poly = clip_poly(raw, w0, h0)
        if poly is not None and len(poly) >= 3:
            stats["manual"] += 1
            if name not in img_cache:
                img_cache[name] = cv2.imread(str(fp))
            img = img_cache.get(name)
            if len(img_cache) > 6:
                img_cache.pop(next(iter(img_cache)))
            cands = []
            for p in persons:
                f2 = foot_of(p)
                if f2 is None:
                    continue
                ph = person_h(p)
                if not (110 <= ph <= 340):
                    continue
                d = cv2.pointPolygonTest(poly, (float(f2[0]), float(f2[1])), True)
                if d >= -8.0:
                    ins = max(0.0, min(d, 60.0)) / 60.0
                    cands.append((0.6 * ins + 0.4 * torso_bonus(img, p), p))
            cands.sort(key=lambda c: -c[0])
            kept = [c[1] for c in cands[:KEEP_N]]
            result[name] = kept
            boundary[name] = poly.tolist()
            if not kept:
                stats["empty"] += 1
        else:
            stats["fallback_model"] += 1
            result[name] = json.load(open(OUT_DIR / "pose17_filtered.json",
                                          encoding="utf-8")).get(name, [])
            boundary[name] = model_boundary.get(name)

    json.dump(result, open(OUT_DIR / "pose17_filtered.json", "w"))
    json.dump(boundary, open(OUT_DIR / "boundary.json", "w"))
    print(json.dumps(stats, ensure_ascii=False))

    # verify 表（人工绿线 / 模型灰线 / 无）
    names = sorted(pose)
    sample = names[::max(1, len(names) // 12)][:12]
    VER.mkdir(exist_ok=True)
    for name in sample:
        img = cv2.imread(str(FRAMES137 / name))
        if img is None:
            continue
        poly = boundary.get(name)
        if poly:
            cv2.polylines(img, [np.array(poly, np.int32)], True, (0, 255, 136), 3)
        cands = []
        for p in pose[name]:
            f2 = foot_of(p)
            if f2 is None or poly is None:
                continue
            d = cv2.pointPolygonTest(np.array(poly, np.float32),
                                     (float(f2[0]), float(f2[1])), True)
            if d >= -8:
                cands.append((d, p, f2))
        cands.sort(key=lambda c: -c[0])
        for _, p, f2 in cands[:KEEP_N]:
            cv2.circle(img, (int(f2[0]), int(f2[1])), 7, (0, 220, 0), -1)
        for _, p, f2 in cands[KEEP_N:]:
            cv2.circle(img, (int(f2[0]), int(f2[1])), 7, (0, 140, 255), -1)
        cv2.putText(img, f"{name} [MANUAL] green=keep orange=rank-drop",
                    (12, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
        cv2.imwrite(str(VER / f"viz_{name}"), img)
    print("verify ->", VER)


if __name__ == "__main__":
    if sys.argv[1:2] == ["upload"]:
        import importlib.util
        spec = importlib.util.spec_from_file_location("f", TOOLS / "cvat_s3_filter.py")
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        m.cmd_upload()
    else:
        apply()
