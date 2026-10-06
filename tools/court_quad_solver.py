# -*- coding: utf-8 -*-
"""task10 球场边界四边形科学求解：court_kpt 检测 → 两级单应 → 全场矩形四角外推（不裁剪）。

方法（复活并强化 S3 时代实证 93/102 帧的机制，cvat_s3_filter.py）：
  1. 逐帧 court_kpt 推理（官方 W48 映射表，与 court_kpt.pt 同数据集）
  2. 机位聚类（近端底线四特征 27/29/31/32 归一化 sig，距离<0.05）
  3. 簇内池化紧阈值 RANSAC(10px=0.5ft, ≥8 内点, 深度展布≥15ft)
  4. 逐帧 LSQ 精化（池化 H 预测一致 <25px 的点，≥6 点，X/Y 展布各≥15ft，
     中位重投影 ≤6px，与池化 H 四角投影差 <80px）
  5. 全场矩形 (0,0)(50,0)(50,94)(0,94) 四角经 H⁻¹ 投影——不裁剪，允许画布外
     （2026-10-04 实证：CVAT 2.77 API+UI 均接受并渲染画外坐标）
  6. 兜底链：精化 H → 池化 H → 同簇/近时借用(≤5s) → pose 块健康边界 → 默认四边形

用法（D:/anaconda3/python.exe，有 torch/cv2）:
  python court_quad_solver.py infer   # 2500 帧 court_kpt 推理 → pred_court/task10.csv
  python court_quad_solver.py solve   # quads.json + 统计 + 抽检可视化
  python court_quad_solver.py upload  # 更新 task10 预标注（保留人工已改帧）
"""
import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
IMG_DIR = TOOLS / "fast_data" / "b1" / "img"
OUT_DIR = TOOLS / "pred_court"
CSV = OUT_DIR / "task10.csv"
QUADS = OUT_DIR / "task10_quads.json"
VIZ = OUT_DIR / "task10_viz"
COURT_KPT = ROOT / "_annot" / "spatial" / "court_kpt.pt"
STRIDE = 3
IMG_W, IMG_H = 1920.0, 1080.0

W48 = {
    27: (0, 0), 32: (50, 0), 5: (50, 94), 0: (0, 94),
    28: (3, 0), 31: (47, 0), 24: (3, 14), 25: (47, 14), 19: (25, 29),
    1: (3, 94), 4: (47, 94), 7: (3, 80), 8: (47, 80), 13: (25, 65),
    29: (17, 0), 30: (33, 0), 21: (17, 19), 23: (33, 19), 22: (25, 19),
    9: (17, 94), 11: (33, 94), 2: (17, 75), 3: (33, 75), 10: (25, 75),
    15: (0, 47), 14: (50, 47), 16: (25, 47),
}

# 索引→世界坐标经验表（ALS 自标定，2026-10-04 由 19 帧人工线交点四角反推）：
# court_kpt.pt 的索引语义与 basketball-court-detection-2 官方表不一致（实测 (0,0) 类
# 点出现在远端等系统矛盾，fastprep 41.7% 退化根源）；且点集含界外固定结构
# （篮架/记录台，如 p16=(61.8,78.2) 出界但跨帧自洽<1ft）。相对几何可靠，绝对
# 标定 ~5-10ft（受人工 poly 初始化质量限制），队员拖正结果可反哺精化。
import os as _os0
BATCH = _os0.environ.get("COURT_BATCH", "b1")
IMG_DIR = TOOLS / "fast_data" / BATCH / "img"
T0_FALLBACK = 3300.0 if BATCH == "b1" else 3600.0

_tmap = None

# COURT_MODEL=v2 → court_v2.pt（27 语义点，A 预训练+B 微调，GOLD p50=52.6px）
import os as _os
if _os.environ.get("COURT_MODEL") == "v2":
    COURT_KPT = ROOT / "_annot" / "spatial" / "court_v2.pt"
    CSV = OUT_DIR / ("task10_v2.csv" if BATCH == "b1" else f"{BATCH}_v2.csv")
    QUADS = OUT_DIR / ("task10_quads_v2.json" if BATCH == "b1" else f"{BATCH}_quads_v2.json")
    _t = json.loads((ROOT / "_annot" / "spatial" / "court_v2_table.json")
                    .read_text(encoding="utf-8"))
    WMAP = {i: tuple(v) for i, v in enumerate(_t["world_nba_ft"])}
else:
    _KPT_MAP = TOOLS / "pred_court" / "kpt_world_map.json"
    if _KPT_MAP.exists():
        _d = json.loads(_KPT_MAP.read_text(encoding="utf-8"))
        WMAP = {int(i): tuple(v) for i, v in _d["world"].items()}
    else:
        WMAP = dict(W48)
COURT_RECT = np.array([[(0, 0), (50, 0), (50, 94), (0, 94)]], np.float32)
SIG_PTS = (27, 29, 31, 32)
DEFAULT_QUAD = [[153.6, 972.0], [1766.4, 972.0], [1766.4, 259.2], [153.6, 259.2]]  # 近角在下(cNL,cNR)，语义正序
# 四角合理性带：超出视为病态 H（主镜头最多半个球场出画，投影不至于跑几千 px 之外）
SAN_X, SAN_Y = 4500.0, 3500.0


def frames_sel():
    files = sorted(p.name for p in IMG_DIR.glob("s*.jpg"))
    return files[::STRIDE]




def t_of(name):
    """帧名 → 视频秒（pose 块的精确 t 优先；b1 起于 3300s，25fps）。"""
    global _tmap
    if _tmap is None:
        _tmap = {}
        for f in (TOOLS / "fast_data" / BATCH / "pose").glob("chunk_*.json"):
            try:
                for k, v in json.load(open(f, encoding="utf-8")).items():
                    if isinstance(v, dict) and v.get("t") is not None:
                        _tmap[k] = float(v["t"])
            except Exception:
                pass
    return _tmap.get(name, T0_FALLBACK + (int(name[1:9]) - 1) / 25.0)


def cmd_infer():
    from ultralytics import YOLO
    files = frames_sel()
    model = YOLO(str(COURT_KPT))
    OUT_DIR.mkdir(exist_ok=True)
    with open(CSV, "w", encoding="utf-8", newline="") as f:
        f.write("frame,pt_idx,x,y,conf\n")
        t0 = time.time()
        for i, name in enumerate(files):
            try:
                r = model(str(IMG_DIR / name), conf=0.3, imgsz=1280,
                          device="cpu", verbose=False)[0]
                if r.keypoints is not None and len(r.keypoints):
                    k = r.keypoints.data[0].cpu().numpy()
                    for pi in range(min(len(k), 48)):
                        if k[pi, 2] > 0.3:
                            f.write(f"{name},{pi},{k[pi,0]:.1f},{k[pi,1]:.1f},"
                                    f"{k[pi,2]:.3f}\n")
            except Exception as e:  # 单帧失败不阻断
                print(f"[{name}] {e}", flush=True)
            if (i + 1) % 100 == 0:
                el = time.time() - t0
                print(f"{i+1}/{len(files)} {el:.0f}s "
                      f"({el/(i+1):.2f}s/帧 ETA {(len(files)-i-1)*el/(i+1)/60:.0f}m)",
                      flush=True)
    print("CSV ->", CSV)


def load_court():
    import csv
    frames = {}
    if not CSV.exists():
        raise SystemExit("先跑 infer")
    for r in csv.DictReader(open(CSV)):
        frames.setdefault(r["frame"], []).append(
            (int(r["pt_idx"]), float(r["x"]), float(r["y"]), float(r["conf"])))
    return frames


def _fit(pairs, thresh, min_in, min_span=15.0):
    import cv2
    src = np.array([p[1] for p in pairs], np.float32).reshape(-1, 1, 2)
    dst = np.array([[p[0][0] * 20.0, p[0][1] * 20.0] for p in pairs],
                   np.float32).reshape(-1, 1, 2)
    H, mask = cv2.findHomography(src, dst, cv2.RANSAC, thresh)
    if H is None or mask is None or abs(np.linalg.det(H)) < 1e-7:
        return None, 0
    inl = mask.ravel() == 1
    n = int(inl.sum())
    if n < min_in:
        return None, n
    w = dst.reshape(-1, 2)[inl]
    if (w[:, 1].max() - w[:, 1].min()) / 20.0 < min_span:
        return None, n
    return np.diag([1 / 20.0, 1 / 20.0, 1.0]) @ H, n


def solve_all():
    import cv2
    court = load_court()
    names = frames_sel()

    # —— 镜头切分：下采样灰度差分（b1 连续视频，相邻帧必同机位，物理上最稳）——
    small = {}
    for n in names:
        im = cv2.imread(str(IMG_DIR / n), cv2.IMREAD_GRAYSCALE)
        small[n] = None if im is None else cv2.resize(im, (96, 54), interpolation=cv2.INTER_AREA).astype(np.int16)
    cut = set()
    for a, b in zip(names, names[1:]):
        if small[a] is None or small[b] is None:
            cut.add(b)
            continue
        if float(np.abs(small[a] - small[b]).mean()) > 25.0:
            cut.add(b)
    # 镜头段
    shots, cur = [], [names[0]]
    for n in names[1:]:
        if n in cut:
            shots.append(cur)
            cur = [n]
        else:
            cur.append(n)
    shots.append(cur)
    print(f"镜头切分: {len(shots)} 段, 长度分布 "
          f"{sorted((len(s) for s in shots), reverse=True)[:8]}")

    def shot_H(members):
        """整段池化（同机位长静态时），10px→15px 两档 RANSAC。"""
        pairs = []
        for m in members:
            for i, x, y, c in court.get(m, []):
                if i in WMAP and c > 0.35:
                    pairs.append((WMAP[i], (x, y)))
        for th in (10.0, 15.0):
            H, n_in = _fit(pairs, th, 8) if len(pairs) >= 8 else (None, 0)
            if H is not None:
                return H, n_in
        # 长段失败 → 对半收缩重试（段内仍可能有子机位切换未被差分捕捉）
        if len(members) >= 40:
            mid = len(members) // 2
            for half in (members[:mid], members[mid:]):
                Hh, ni = shot_H(half)
                if Hh is not None:
                    return Hh, ni
        return None, 0

    def window_H(n):
        """滑窗池化：±1s 相邻帧（0.12s 间隔 ≈ ±8 帧）点云拟合。
        长段 pan/zoom 使整段池化失效（实测 317/420 帧 keep=0）；
        窗内相机位移 ≤ 数 px，池化一致。"""
        sh = frame2shot_w.get(n)
        if sh is None:
            return None
        t = t_of(n)
        pairs = []
        for m in sh:
            if abs(t_of(m) - t) <= 1.0:
                for i, x, y, c in court.get(m, []):
                    if i in WMAP and c > 0.35:
                        pairs.append((WMAP[i], (x, y)))
        if len(pairs) < 8:
            return None
        for th in (10.0, 15.0):
            H, _ = _fit(pairs, th, 6)
            if H is not None:
                return H
        return None

    def refine(H_pool, pts):
        """二级精化（S3 机制）：池化 H 为种子取一致点 LSQ。"""
        try:
            Hinv = np.linalg.inv(H_pool)
        except np.linalg.LinAlgError:
            return None
        pairs = [(WMAP[i], (x, y)) for i, x, y, c in pts if i in WMAP and c > 0.3]
        if len(pairs) < 5:
            return None
        world = np.array([p[0] for p in pairs], np.float32).reshape(-1, 1, 2)
        pred = cv2.perspectiveTransform(world, Hinv).reshape(-1, 2)
        keep = [k for k, (p, pr) in enumerate(zip(pairs, pred))
                if np.linalg.norm(np.array(p[1]) - pr) < 25]
        if len(keep) < 6:
            return None
        wk = np.array([pairs[k][0] for k in keep], np.float32)
        if (wk[:, 1].max() - wk[:, 1].min()) < 15 or \
                (wk[:, 0].max() - wk[:, 0].min()) < 15:
            return None
        src = np.array([pairs[k][1] for k in keep], np.float32).reshape(-1, 1, 2)
        dst = np.array([[pairs[k][0][0] * 20.0, pairs[k][0][1] * 20.0]
                        for k in keep], np.float32).reshape(-1, 1, 2)
        H = cv2.findHomography(src, dst, 0)[0]
        if H is None or abs(np.linalg.det(H)) < 1e-7:
            return None
        proj = cv2.perspectiveTransform(src, H).reshape(-1, 2)
        if np.median(np.linalg.norm(proj - dst.reshape(-1, 2), axis=1)) > 6:
            return None
        Hf = np.diag([1 / 20.0, 1 / 20.0, 1.0]) @ H
        try:
            c_pool = cv2.perspectiveTransform(COURT_RECT, np.linalg.inv(H_pool)).reshape(-1, 2)
            c_ref = cv2.perspectiveTransform(COURT_RECT, np.linalg.inv(Hf)).reshape(-1, 2)
        except np.linalg.LinAlgError:
            return None
        if np.linalg.norm(c_pool - c_ref, axis=1).max() > 80:
            return None
        return Hf

    def quad_of(H):
        """全场四角外推（不裁剪）+ 合理性带校验。"""
        try:
            q = cv2.perspectiveTransform(COURT_RECT, np.linalg.inv(H)).reshape(-1, 2)
        except np.linalg.LinAlgError:
            return None
        if not np.all(np.isfinite(q)):
            return None
        if q[:, 0].max() > SAN_X or q[:, 0].min() < -SAN_X or \
                q[:, 1].max() > SAN_Y or q[:, 1].min() < -SAN_Y:
            return None
        return [[round(float(a), 1), round(float(b), 1)] for a, b in q]

    # pose 块健康边界兜底（与 cvat_quad_task.load_boundaries 同判据）
    pose_ok = {}
    for f in sorted((TOOLS / "fast_data" / BATCH / "pose").glob("chunk_*.json")):
        for k, v in json.load(open(f, encoding="utf-8")).items():
            b = v.get("boundary")
            if b:
                xs = [p[0] for p in b]
                ys = [p[1] for p in b]
                if ((max(xs) - min(xs)) * (max(ys) - min(ys)) >= 0.05 * 1920 * 1080
                        and max(xs) - min(xs) >= 80 and max(ys) - min(ys) >= 80):
                    pose_ok[k] = b

    # B0 人工线段标定簇（33 簇，线交点法算出的含画外角点 poly，高精度）
    B0 = TOOLS / "boundary_annot"
    b0_entries = []
    if (B0 / "clicks.json").exists() and (B0 / "representatives.json").exists():
        clicks = json.load(open(B0 / "clicks.json", encoding="utf-8"))
        for r in json.load(open(B0 / "representatives.json", encoding="utf-8")):
            c = clicks.get(r["file"])
            if c and c.get("mode") in ("pts", "lines") and c.get("poly"):
                b0_entries.append({"ts": r["member_ts"] + [r["t"]],
                                   "poly": c["poly"]})

    def b0_poly(t, max_gap=45.0):
        best, bg = None, 1e9
        for e in b0_entries:
            for m in e["ts"]:
                if abs(m - t) < bg:
                    bg, best = abs(m - t), e["poly"]
        return best if bg <= max_gap else None

    out, stats, obs = {}, {}, {}
    H_cache = {}
    frame2shot_w = {}
    for sh in shots:
        for m in sh:
            frame2shot_w[m] = sh
    seg_name = {}
    seg_list = []
    for si2, sh2 in enumerate(shots):
        nm2 = f"shot{si2:03d}"
        seg_name[id(sh2)] = nm2
        seg_list.append({"seg_id": nm2, "start": sh2[0], "end": sh2[-1],
                         "n": len(sh2), "has_H": None})

    def _mark_seg_H(sh, H):
        nm = seg_name.get(id(sh))
        for e in seg_list:
            if e["seg_id"] == nm and e["has_H"] is None:
                e["has_H"] = H is not None

    # 主循环逐帧：
    for idx, n in enumerate(names):
        pts = court.get(n) or []
        q, src = None, "default"
        mysh = frame2shot_w.get(n)
        # 1) 滑窗池化（±1s 同机位）→ 逐帧精化
        Hw = window_H(n)
        if Hw is not None:
            Hr = refine(Hw, pts)
            H = Hr if Hr is not None else Hw
            q = quad_of(H)
            if q:
                src = "refine" if Hr is not None else "win"
                H_cache[n] = H
        # 2) 整段池化兜底（长静态段）
        if q is None and mysh is not None:
            Hs, _ = shot_H(mysh)
            _mark_seg_H(mysh, Hs)
            if Hs is not None:
                Hr = refine(Hs, pts)
                H = Hr if Hr is not None else Hs
                q = quad_of(H)
                if q:
                    src = "refine_s" if Hr is not None else "pooled"
                    H_cache[n] = H
        # 3) 段内近时借用（≤5s；切镜头不复用）
        if q is None and mysh is not None:
            t = t_of(n)
            cand = [m for m in H_cache
                    if frame2shot_w.get(m) is mysh and abs(t_of(m) - t) <= 5.0]
            if cand:
                m = min(cand, key=lambda x: abs(t_of(x) - t))
                q = quad_of(H_cache[m])
                if q:
                    src = "borrow"
        # 3) B0 人工线段标定 poly（线交点法，含画外角点，≤45s 内最近簇）
        if q is None:
            bp = b0_poly(t_of(n))
            if bp:
                q, src = [[round(a, 1), round(b, 1)] for a, b in bp], "b0"
        # 4) pose 块健康边界（画面内可见部分，仍优于默认）
        if q is None and n in pose_ok:
            q, src = pose_ok[n], "pose"
        # 5) 默认四边形
        if q is None:
            q = DEFAULT_QUAD
        out[n] = {"pts": q, "src": src}
        Hf = H_cache.get(n)
        obs[n] = {"seg_id": seg_name.get(id(frame2shot_w.get(n))) if frame2shot_w.get(n) is not None else None,
                  "H": (np.linalg.inv(np.asarray(Hf, float)).tolist() if Hf is not None else None),  # world_ft(50x94)->px
                  "quad_px": q,
                  "valid": Hf is not None, "src": src,
                  "invalid_reason": None if Hf is not None else ("fallback:" + src)}
        stats[src] = stats.get(src, 0) + 1
        if (idx + 1) % 500 == 0:
            print(f"{idx+1}/{len(names)} {stats}", flush=True)

    import os as _o
    if _o.environ.get("COURT_OBS") == "1":
        obs_path = OUT_DIR / ("court_h_observation.json" if BATCH == "b1" else f"court_h_observation_{BATCH}.json")
        json.dump({"provenance": {"solver": "court_quad_solver solve_all+shotseg",
                                  "H_direction": "world_ft(0-50 x, 0-94 y)->px",
                                  "note": "valid=true 仅当该帧有自动H; b0/pose/default 兜底帧 valid=false+reason; 切镜段表=segs"},
                   "segs": seg_list, "frames": obs},
                  open(obs_path, "w", encoding="utf-8"), ensure_ascii=False)
        nv = sum(1 for v in obs.values() if v["valid"])
        print(f"OBS -> {obs_path} | valid {nv}/{len(obs)} | segs {len(seg_list)}（QUADS 不重写）")
        return
    json.dump(out, open(QUADS, "w", encoding="utf-8"), ensure_ascii=False)
    print("QUADS ->", QUADS, "| stats:", stats)

    # 抽检可视化（每 250 帧 1 张）
    import cv2
    VIZ.mkdir(exist_ok=True)
    for i, n in enumerate(names[::250]):
        img = cv2.imread(str(IMG_DIR / n))
        if img is None:
            continue
        q = np.array(out[n]["pts"], np.int32)
        cv2.polylines(img, [q], True, (0, 224, 112), 4)
        for p in q:
            cv2.circle(img, tuple(p), 7, (0, 224, 112), -1)
        cv2.putText(img, f"{n} src={out[n]['src']}", (12, 34),
                    cv2.FONT_HERSHEY_SIMPLEX, 1.0, (255, 255, 255), 2)
        cv2.imwrite(str(VIZ / f"viz_{n}"), img)
    print("viz ->", VIZ)


def _quad4(q):
    """任意多边形 → 4 角（队员在 CVAT 可能加顶点；approxPolyDP 归一）。"""
    if len(q) == 4:
        return q
    import cv2
    pts = q.astype(np.float32).reshape(-1, 1, 2)
    for eps in (0.002, 0.005, 0.01, 0.02, 0.04):
        ap = cv2.approxPolyDP(pts, eps * cv2.arcLength(pts, True), True)
        if len(ap) == 4:
            return ap.reshape(-1, 2).astype(float)
    return q[:4]


def cmd_upload():
    """更新 task10 预标注：仅替换未被人工改动的帧。
    「已部署值」参考 = 上一轮 solve 产物 task10_quads.json（若存在），
    否则回退到最初预放逻辑（pose 健康/默认）——与远端实际内容一致才能识别人工帧。"""
    import requests
    quads = json.load(open(QUADS, encoding="utf-8"))
    prev_file = OUT_DIR / "task10_quads.json"
    if prev_file.exists():
        bmap0 = {k: v["pts"] for k, v in
                 json.load(open(prev_file, encoding="utf-8")).items()}
    else:
        bmap0 = {}
        for f in sorted((TOOLS / "fast_data" / BATCH / "pose").glob("chunk_*.json")):
            for k, v in json.load(open(f, encoding="utf-8")).items():
                b = v.get("boundary")
                if b:
                    xs = [p[0] for p in b]
                    ys = [p[1] for p in b]
                    if ((max(xs) - min(xs)) * (max(ys) - min(ys)) >= 0.05 * 1920 * 1080
                            and max(xs) - min(xs) >= 80 and max(ys) - min(ys) >= 80):
                        bmap0[k] = [[round(p[0], 1), round(p[1], 1)] for p in b]
                        continue
                bmap0[k] = DEFAULT_QUAD

    # 人工帧判定优先用收割清单（gold_task10=人工拖过→保留；pseudo=自动→替换），
    # 值比对仅作无清单时兜底（部署基线文件可能被新 solve 覆盖而失真）
    manifest_f = TOOLS / "court_v2" / "datasets" / "ours" / "manifest.json"
    human_set = set()
    if manifest_f.exists():
        _m = json.load(open(manifest_f, encoding="utf-8"))
        human_set = {k.replace("gold_task10__", "").replace("gold_b0__", "")
                     for k, v in _m.items() if v["tag"].startswith("gold_task10")}

    BASE = "https://buge.charlesliuzc.cloud:8443/api"
    pw = json.loads((TOOLS / "cloud" / "cvat_pw.json").read_text("utf-8"))["nba_admin"]
    s = requests.Session()
    key = s.post(f"{BASE}/auth/login",
                 json={"username": "nba_admin", "password": pw},
                 timeout=30).json()["key"]
    h = {"Authorization": f"Token {key}", "Accept": "application/vnd.cvat+json"}
    meta = s.get(f"{BASE}/tasks/10/data/meta", headers=h, timeout=120).json()
    frames_field = meta["frames"] if isinstance(meta, dict) and "frames" in meta else meta
    names = [x["name"] if isinstance(x, dict) else str(x) for x in frames_field]
    lab = s.get(f"{BASE}/labels", headers=h, params={"task_id": 10},
                timeout=30).json()
    lab = lab["results"] if isinstance(lab, dict) else lab
    poly_id = next(x["id"] for x in lab if x["name"] == "court_poly")

    jobs = s.get(f"{BASE}/jobs", headers=h, params={"task_id": 10},
                 timeout=30).json()["results"]
    tot_rep = tot_keep = 0
    for j in sorted(jobs, key=lambda x: x["start_frame"]):
        d = s.get(f"{BASE}/jobs/{j['id']}/annotations", headers=h,
                  timeout=120).json()
        shapes = d["shapes"]
        if not shapes:
            print(f"job {j['id']}: 空，跳过")
            continue
        n_rep = n_keep = 0
        for sh in shapes:
            nm = names[sh["frame"]]
            cur = _quad4(np.array(sh["points"], float).reshape(-1, 2))
            orig = _quad4(np.array(
                sum(bmap0[nm], []) if isinstance(bmap0[nm][0], list) else bmap0[nm],
                float).reshape(-1, 2))
            # 归一四角后逐点比对（队员可能在 CVAT 加过顶点）
            is_auto = (nm not in human_set) if human_set else \
                np.linalg.norm(cur - orig, axis=1).max() <= 0.8
            if is_auto:
                sh["points"] = [v for p in quads[nm]["pts"] for v in p]
                n_rep += 1
            else:
                n_keep += 1  # 人工已改 → 保留
        shapes = [{k: v for k, v in x.items() if k != "id"} for x in shapes]
        r = s.put(f"{BASE}/jobs/{j['id']}/annotations",
                  headers={**h, "Content-Type": "application/json"},
                  json={"version": 0, "tags": [], "shapes": shapes, "tracks": []},
                  timeout=300)
        tot_rep += n_rep
        tot_keep += n_keep
        print(f"job {j['id']}: {r.status_code} 替换{n_rep} 保留{n_keep}",
              flush=True)
    print(f"DONE 替换={tot_rep} 保留(人工)={tot_keep}")


if __name__ == "__main__":
    {"infer": cmd_infer, "solve": solve_all, "upload": cmd_upload}[
        sys.argv[1] if len(sys.argv) > 1 else "solve"]()
