# -*- coding: utf-8 -*-
"""04 · 自有数据 GT（金标准=人工，伪标签=solver 解）。

源与优先级：
  gold-task10 : CVAT 任务10 人工拖正帧（与预放值差>0.5px 判人工）
  gold-b0     : B0 线交点 33 簇（19 簇带 poly）
  pseudo      : task10_quads.json 中 src∈{refine,win,b0} 且非人工帧
路径：四角(近左,近右,远右,远左) → H → 27 点投影 → YOLO-pose txt
输出：datasets/ours/{images,labels} + manifest.json（GOLD/伪标签清单+四角真值）

  python 04_gt_ours.py            # 全部源
  python 04_gt_ours.py --only b0
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from kpt_spec import H_from_quad, project_kpts, write_yolo_pose_txt

ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT / "tools"
OUT = Path(__file__).resolve().parent / "datasets" / "ours"
QUADS = TOOLS / "pred_court" / "task10_quads.json"
B0 = TOOLS / "boundary_annot"
B0_FRAMES = TOOLS / "boundary_frames"
IMG_B1 = TOOLS / "fast_data" / "b1" / "img"
CVAT_BASE = "https://buge.charlesliuzc.cloud:8443/api"
TASK_ID = 10
# ALS 标定时四角偏差>30ft 的坏簇（poly 与全局解严重矛盾，入金标准只会教坏模型）
BAD_B0 = {"t003420.jpg", "t005070.jpg", "t008985.jpg", "t003870.jpg"}


def cvat_login():
    import requests
    pw = json.loads((TOOLS / "cloud" / "cvat_pw.json").read_text("utf-8"))["nba_admin"]
    s = requests.Session()
    key = s.post(f"{CVAT_BASE}/auth/login",
                 json={"username": "nba_admin", "password": pw},
                 timeout=30).json()["key"]
    return s, {"Authorization": f"Token {key}", "Accept": "application/vnd.cvat+json"}


def _canon(quad, ref):
    """人工多边形 → 规范四角：先 approxPolyDP 归一（队员可能在 CVAT 加了顶点），
    再以求解器四角（cNL,cNR,cFR,cFL）为参照 8 种置换取最近。"""
    import cv2
    q = np.asarray(quad, float)
    if len(q) != 4:
        pts = q.astype(np.float32).reshape(-1, 1, 2)
        for eps in (0.002, 0.005, 0.01, 0.02, 0.04):
            ap = cv2.approxPolyDP(pts, eps * cv2.arcLength(pts, True), True)
            if len(ap) == 4:
                q = ap.reshape(-1, 2).astype(float)
                break
        else:
            q = q[:4]  # 兜底取前 4 点
    ref = np.asarray(ref, float)
    cyc = list(range(4))
    perms = [cyc[i:] + cyc[:i] for i in range(4)] + \
            [[3, 2, 1, 0][i:] + [3, 2, 1, 0][:i] for i in range(4)]
    return min((q[p] for p in perms), key=lambda x: np.linalg.norm(x - ref).sum())


def fetch_task10_quads():
    """CVAT 任务10 每帧四角 + 人工帧判定（与本地 quads 差>0.5px）。"""
    s, h = cvat_login()
    meta = s.get(f"{CVAT_BASE}/tasks/{TASK_ID}/data/meta", headers=h,
                 timeout=120).json()
    frames_field = meta["frames"] if isinstance(meta, dict) and "frames" in meta else meta
    names = [x["name"] if isinstance(x, dict) else str(x) for x in frames_field]
    remote = {}
    jobs = s.get(f"{CVAT_BASE}/jobs", headers=h, params={"task_id": TASK_ID},
                 timeout=30).json()["results"]
    for j in jobs:
        d = s.get(f"{CVAT_BASE}/jobs/{j['id']}/annotations", headers=h,
                  timeout=120).json()
        for sh in d.get("shapes", []):
            remote[names[sh["frame"]]] = np.array(sh["points"], float).reshape(-1, 2)
    # 部署基线取最新一轮 solve 产物（v2 在则 v2，否则 round-1）
    base = QUADS.parent / "task10_quads_v2.json"
    base = base if base.exists() else QUADS
    local = {k: np.array(v["pts"], float)
             for k, v in json.load(open(base, encoding="utf-8")).items()}
    human, auto = {}, {}
    for k, q in remote.items():
        q = np.asarray(q, float).reshape(-1, 2)
        if k in local and len(q) == 4 and \
                np.linalg.norm(q - local[k], axis=1).max() <= 0.5:
            auto[k] = q
        else:
            human[k] = _canon(q, local[k]) if k in local else q
    return human, auto, json.load(open(QUADS, encoding="utf-8"))


def emit(frame_name, img_dir, quad, tag, manifest, template="nba", margin=32):
    import cv2
    img_p = img_dir / frame_name
    img = cv2.imread(str(img_p))
    if img is None:
        return False
    ih, iw = img.shape[:2]
    H = H_from_quad(quad, template)
    px = project_kpts(H, template)
    vis = ((px[:, 0] > -margin) & (px[:, 0] < iw + margin) &
           (px[:, 1] > -margin) & (px[:, 1] < ih + margin))
    rel = f"{tag}__{frame_name}"
    if not write_yolo_pose_txt(OUT / "labels" / (Path(rel).stem + ".txt"),
                               iw, ih, px, vis):
        return False
    dst = OUT / "images" / rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    if not dst.exists():
        try:
            dst.symlink_to(img_p.resolve())
        except OSError:
            import shutil
            shutil.copy(img_p, dst)
    manifest[rel] = {"tag": tag, "frame": frame_name,
                     "quad": [[round(a, 1), round(b, 1)] for a, b in quad]}
    return True


def run(only=None):
    manifest = {}
    if only in (None, "b0"):
        clicks = json.load(open(B0 / "clicks.json", encoding="utf-8"))
        n = 0
        for f, c in clicks.items():
            if f in BAD_B0:
                continue
            if c.get("poly") and c.get("mode") in ("lines", "pts"):
                n += emit(f, B0_FRAMES, np.array(c["poly"], float),
                          "gold_b0", manifest)
        print(f"B0 金标准: {n} 簇")
    if only in (None, "task10"):
        human, auto, quads = fetch_task10_quads()
        n_g = n_p = 0
        for k, q in human.items():
            n_g += emit(k, IMG_B1, q, "gold_task10", manifest)
        for k, q in auto.items():
            if quads.get(k, {}).get("src") in ("refine", "win", "b0"):
                n_p += emit(k, IMG_B1, q, "pseudo", manifest)
        print(f"task10: 人工帧 {n_g} / 伪标签 {n_p}（remote 总 {len(human)+len(auto)}）")
    mp = OUT / "manifest.json"
    mp.parent.mkdir(parents=True, exist_ok=True)
    json.dump(manifest, open(mp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    n_gold = sum(1 for v in manifest.values() if v["tag"].startswith("gold"))
    print(f"manifest → {mp} ｜ 金标准 {n_gold} / 伪标签 "
          f"{len(manifest) - n_gold}（task2 48点对映另行核后接入）")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=["b0", "task10"], default=None)
    run(ap.parse_args().only)
