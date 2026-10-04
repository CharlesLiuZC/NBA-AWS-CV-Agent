# -*- coding: utf-8 -*-
"""地标快速定位（landmark anchor）：手定边界 → 单应 → 官方几何全地标投影。

机制（spec §2.6 用途链的落地）：
  B0 手定边界多边形（≈全场矩形像素四角）↔ court_spec 世界四角 (0,0)(94,0)(94,50)(0,50)
  → 8 假设（4 旋转 × 2 镜像）解 H → "近半场梯度>远半场"选朝向
  → 投影全部官方地标：内漆×2 / 罚球圈×2 / 篮筐×2 / 三分弧顶×2 / 中圈
  → 内漆颜色验证（投影区 vs 场地均色的差异 = 锚定质量自检）

输出: tools/landmarks.json（每帧 H + 各地标像素坐标 + 置信）+ verify 表
"""
import json
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(r"D:\Desktop\NBA AWS")
TOOLS = ROOT / "tools"
FRAMES = TOOLS / "annot_frames"
BOUNDARY = json.load(open(TOOLS / "pred_pose17" / "boundary.json", encoding="utf-8"))
OUT = TOOLS / "landmarks.json"
VER = TOOLS / "pred_pose17" / "verify_paint"
VER.mkdir(exist_ok=True)

# court_spec 坐标（X 沿长 0-94，Y 沿宽 0-50）
COURT_RECT = [(0, 0), (94, 0), (94, 50), (0, 50)]
LANDMARKS = {
    "paint_near": ("rect", (0, 17), (19, 33)),
    "paint_far": ("rect", (75, 17), (94, 33)),
    "ft_circle_near": ("circle", (19, 25), 6.0),
    "ft_circle_far": ("circle", (75, 25), 6.0),
    "basket_near": ("point", (5.25, 25)),
    "basket_far": ("point", (88.75, 25)),
    "three_apex_near": ("point", (29.0, 25)),
    "three_apex_far": ("point", (65.0, 25)),
    "center_circle": ("circle", (47, 25), 6.0),
    "midcourt_l": ("point", (47, 0)),
    "midcourt_r": ("point", (47, 50)),
}

# ---- 用户锚点词汇表（2026-10-03，掘金球场(定位点).png）----
# 白 8 点：全场边界骨架（4 角 + 4 边中点）
# 红 8 点：每端 4 个弧线交界（罚球圈∩罚球线 ×2 + 冲撞区弧起止 ×2）
ANCHOR_POINTS = {
    "w_corner_00": (0, 0), "w_corner_94_0": (94, 0),
    "w_corner_94_50": (94, 50), "w_corner_0_50": (0, 50),
    "w_mid_top": (47, 0), "w_mid_bottom": (47, 50),
    "w_mid_left": (0, 25), "w_mid_right": (94, 25),
    "r_ftc_near_up": (19, 19), "r_ftc_near_dn": (19, 31),
    "r_ftc_far_up": (75, 19), "r_ftc_far_dn": (75, 31),
    "r_ra_near_up": (5.25, 21), "r_ra_near_dn": (5.25, 29),
    "r_ra_far_up": (88.75, 21), "r_ra_far_dn": (88.75, 29),
}


def proj_pt(H, p):
    return cv2.perspectiveTransform(
        np.array([[list(p)]], np.float32), H).reshape(2)


def grad_margin(img, H, poly):
    """近半场(X<47)与远半场(X>47)的平均梯度差——近处纹理更大更清晰。"""
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.float32)
    gx = cv2.Sobel(g, cv2.CV_32F, 1, 0)
    gy = cv2.Sobel(g, cv2.CV_32F, 0, 1)
    mag = np.sqrt(gx * gx + gy * gy)
    h, w = mag.shape
    near = np.zeros((h, w), np.uint8)
    far = np.zeros((h, w), np.uint8)
    # 世界半场四角投影
    near_rect = proj_pt(H, (0, 0)), proj_pt(H, (0, 50)), proj_pt(H, (47, 50)), proj_pt(H, (47, 0))
    far_rect = proj_pt(H, (47, 0)), proj_pt(H, (47, 50)), proj_pt(H, (94, 50)), proj_pt(H, (94, 0))
    cv2.fillPoly(near, [np.array(near_rect, np.int32)], 1)
    cv2.fillPoly(far, [np.array(far_rect, np.int32)], 1)
    mn, mf = mag[near > 0].mean(), mag[far > 0].mean()
    return float(mn - mf)


def colorfulness_at(img, H, rect_w):
    """投影矩形区域的 BGR 均色 vs 全场均色的距离（内漆验证用）。"""
    a = proj_pt(H, rect_w[0]), proj_pt(H, rect_w[1]), proj_pt(H, (rect_w[1][0], rect_w[0][1])), proj_pt(H, (rect_w[0][0], rect_w[1][1]))
    m = np.zeros(img.shape[:2], np.uint8)
    cv2.fillPoly(m, [np.array(a, np.int32)], 255)
    if m.sum() == 0:
        return 0.0
    region = img[m > 0].mean(0)
    court = img.mean(0)
    return float(np.linalg.norm(region - court))


def anchor(name):
    poly = BOUNDARY.get(name)
    if not poly or len(poly) < 4:
        return None
    img = cv2.imread(str(FRAMES / name))
    if img is None:
        return None
    P = np.array(poly[:4], np.float32)
    best = None
    W = np.array(COURT_RECT, np.float32)
    Wm = W[[3, 2, 1, 0]]  # 镜像
    for seq in (W, Wm):
        for start in range(4):
            px4 = np.roll(seq, -start, axis=0)
            H = cv2.findHomography(px4.reshape(-1, 1, 2), P.reshape(-1, 1, 2), 0)[0]
            if H is None or abs(np.linalg.det(H)) < 1e-9:
                continue
            # 有效性：地标投影须落回多边形附近
            for wpt in ((5.25, 25), (88.75, 25), (47, 25)):
                p = proj_pt(H, wpt)
                if cv2.pointPolygonTest(P, (float(p[0]), float(p[1])), False) < 0:
                    H = None
                    break
            if H is None:
                continue
            m = grad_margin(img, H, P)
            if best is None or m > best[0]:
                best = (m, H)
    if best is None:
        return None
    margin, H = best
    res = {"H": [[round(float(v), 6) for v in r] for r in H],
           "orientation_margin": round(margin, 2),
           "ok": margin > 0}
    out_lm = {}
    for k, spec in LANDMARKS.items():
        if spec[0] == "point":
            p = proj_pt(H, spec[1])
            out_lm[k] = [round(float(p[0]), 1), round(float(p[1]), 1)]
        elif spec[0] == "circle":
            c = proj_pt(H, spec[1])
            # 半径按局部尺度（投影两点估像素/英尺）
            q = proj_pt(H, (spec[1][0] + spec[2], spec[1][1]))
            r = float(np.linalg.norm(q - c))
            out_lm[k] = {"c": [round(float(c[0]), 1), round(float(c[1]), 1)],
                         "r_px": round(r, 1)}
        elif spec[0] == "rect":
            a, b = proj_pt(H, spec[1]), proj_pt(H, spec[2])
            out_lm[k] = [[round(float(v), 1) for v in a], [round(float(v), 1) for v in b]]
    res["landmarks_px"] = out_lm
    res["anchors_px"] = {k: [round(float(v), 1) for v in proj_pt(H, w)]
                         for k, w in ANCHOR_POINTS.items()}
    res["paint_color_score_near"] = round(
        colorfulness_at(img, H, LANDMARKS["paint_near"][1:]), 1)
    res["paint_color_score_far"] = round(
        colorfulness_at(img, H, LANDMARKS["paint_far"][1:]), 1)
    return res


def main():
    out, stats = {}, {"anchored": 0, "oriented": 0, "total": 0}
    for name in sorted(BOUNDARY):
        if not (FRAMES / name).exists():
            continue
        stats["total"] += 1
        r = anchor(name)
        if r:
            out[name] = r
            stats["anchored"] += 1
            stats["oriented"] += r["ok"]
    json.dump(out, open(OUT, "w"))
    print(json.dumps(stats))
    # 可视化抽检：橙=手定边界 黄=重投影边界 红矩形=内漆 绿点=篮筐 蓝圈=罚球圈
    sample = sorted(out)[:100:12][:8]
    for name in sample:
        img = cv2.imread(str(FRAMES / name))
        r = out[name]
        H = np.array(r["H"], np.float32)
        cv2.polylines(img, [np.array(BOUNDARY[name], np.int32)], True, (0, 165, 255), 3)
        proj = cv2.perspectiveTransform(
            np.array([COURT_RECT], np.float32), H).reshape(-1, 2).astype(int)
        cv2.polylines(img, [proj], True, (0, 255, 255), 2)
        lm = r["landmarks_px"]
        for pk in ("paint_near", "paint_far"):
            a = proj_pt(H, LANDMARKS[pk][1])
            b = proj_pt(H, LANDMARKS[pk][2])
            cv2.rectangle(img, tuple(a.astype(int)), tuple(b.astype(int)), (0, 0, 255), 3)
        for bk in ("basket_near", "basket_far"):
            p = lm[bk]
            cv2.circle(img, (int(p[0]), int(p[1])), 10, (0, 255, 0), 3)
        for fk in ("ft_circle_near", "center_circle"):
            c = lm[fk]
            cv2.circle(img, (int(c["c"][0]), int(c["c"][1])), int(c["r_px"]), (255, 200, 0), 2)
        for k, p in r.get("anchors_px", {}).items():
            color = (255, 255, 255) if k.startswith("w_") else (0, 0, 255)
            cv2.circle(img, (int(p[0]), int(p[1])), 7, color, 2)
            cv2.circle(img, (int(p[0]), int(p[1])), 2, (0, 0, 0), -1)
        cv2.putText(img, f"margin={r['orientation_margin']}",
                    (12, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)
        cv2.imwrite(str(VER / f"viz_{name}"), img)
    print("verify ->", VER)


if __name__ == "__main__":
    main()
