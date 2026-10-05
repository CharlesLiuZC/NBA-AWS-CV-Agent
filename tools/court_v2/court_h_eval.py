# -*- coding: utf-8 -*-
"""court_h_eval.py — V2 几何三指标分报评估器（BP-1，DISPATCH 卡4）。

三指标（对齐冠军方案 §13-V2："reprojection ≤8px(edge≤15px)、foot ≤0.60m 三指标分报
且 gold/分母冻结"——本文产出的是分报框架与真实数字，预注册线由 Gate 冻结，不追认）：

  ① corner_err_px : solver 离线解(court_v2.pt→滑窗H) 投影世界四角 vs GOLD-200 人工四角
                    分母 = GOLD-200 帧（gold.json 锁定键）；另有 07 推理口径并列引用。
  ② line_dist     : B0 人工线点(每簇8点,分属4条边线) 经模型推理H 反投世界后
                    到所属边线的垂直距离(ft) 与像素回投残差(px)
                    分母 = B0 有效簇线点（4 坏簇已剔除）。
  ③ foot_err_m    : 槽位 N/A——需脚点世界真值，等卡1 V2 几何 held-out 金标。

用法（CPU）:
  python court_h_eval.py            # 全量三指标 → court_h_eval.json + GATEREPORT 追加
  python court_h_eval.py --metric corner|line
"""
import argparse
import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
from kpt_spec import FIBA_W  # noqa: E402

TOOLS = ROOT / "tools"
GOLD_JSON = HERE / "datasets" / "GOLD" / "gold.json"
QUADS_V2 = TOOLS / "pred_court" / "task10_quads_v2.json"
B0 = TOOLS / "boundary_annot"
B0_FRAMES = TOOLS / "boundary_frames"
MODEL = ROOT / "_annot" / "spatial" / "court_v2.pt"
OUT_JSON = HERE / "court_h_eval.json"
REPORT = HERE / "GATEREPORT_court.md"
BAD_B0 = {"t003420.jpg", "t005070.jpg", "t008985.jpg", "t003870.jpg"}
# 边线世界方程（FIBA 米，中心系 x∈[-7.5,7.5] y∈[-14,14]）：近底 y=-14 / 远 y=+14 / 左 x=-7.5 / 右 x=+7.5
LINES_WORLD = [  # pts 顺序: 近底2 → 左2 → 远2 → 右2
    ("near_baseline", lambda x, y: abs(y + 14.0)),
    ("left_sideline", lambda x, y: abs(x + 7.5)),
    ("far_baseline", lambda x, y: abs(y - 14.0)),
    ("right_sideline", lambda x, y: abs(x - 7.5)),
]


def sha256_of(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()[:16]


def pct(a, q):
    return round(float(np.percentile(np.asarray(a), q)), 1) if len(a) else None


def metric_corner():
    gold = {k: np.array(v, float) for k, v in
            json.load(open(GOLD_JSON, encoding="utf-8")).items()}
    quads = json.load(open(QUADS_V2, encoding="utf-8"))
    errs, covered = [], 0
    for k, truth in gold.items():
        auto = quads.get(k.replace("gold_task10__", "").replace("gold_b0__", ""))
        if not auto:
            continue
        pts = np.array(auto["pts"], float)
        if len(pts) != 4:
            continue
        # 角序规范化（人工真值角序可能置换——沿用 04 的 8 置换对齐）
        perms = ([0, 1, 2, 3][i:] + [0, 1, 2, 3][:i] for i in range(4)) if False else None
        cyc = list(range(4))
        best = None
        for p in ([cyc[i:] + cyc[:i] for i in range(4)] +
                  [[3, 2, 1, 0][i:] + [3, 2, 1, 0][:i] for i in range(4)]):
            d = float(np.linalg.norm(pts[p] - truth).sum())
            if best is None or d < best[0]:
                best = (d, pts[p])
        errs.append(float(np.linalg.norm(best[1] - truth, axis=1).mean()))
        covered += 1
    return {
        "metric": "corner_err_px",
        "definition": "solver离线解(court_v2滑窗H)世界四角投影 vs GOLD-200人工四角(8置换对齐后逐帧均值)",
        "denominator": f"{covered}/{len(gold)} GOLD-200 帧(gold键strip前缀对齐quads_v2;B0帧天然不在b1段=自动剔除)",
        "p50_px": pct(errs, 50), "p90_px": pct(errs, 90), "mean_px": round(float(np.mean(errs)), 1),
        "note": "07 推理口径(单帧RANSAC)历史值 p50=54.2/p90=124.9——口径不同并列引用,不互换",
        "gold_sha": sha256_of(GOLD_JSON),
        "quads_sha": sha256_of(QUADS_V2),
    }


def metric_line():
    from ultralytics import YOLO
    import cv2
    clicks = json.load(open(B0 / "clicks.json", encoding="utf-8"))
    model = YOLO(str(MODEL))
    table = json.loads((ROOT / "_annot" / "spatial" / "court_v2_table.json")
                       .read_text(encoding="utf-8"))["world_nba_ft"]
    # B0 是 FIBA 业余场地 → 用 FIBA 中心系表
    wc = np.array(FIBA_W, np.float64)
    wc = np.stack([wc[:, 0] - 7.5, wc[:, 1] - 14.0], 1)
    dists_ft, reproj_px, n_clus = [], [], 0
    for f, c in clicks.items():
        if f in BAD_B0 or c.get("mode") != "lines" or not c.get("pts"):
            continue
        img_p = B0_FRAMES / f
        if not img_p.exists():
            continue
        r = model(str(img_p), conf=0.3, imgsz=1280, device="cpu", verbose=False)[0]
        if r.keypoints is None or not len(r.keypoints):
            continue
        k = r.keypoints.data[0].cpu().numpy()
        pairs = [(wc[i], (float(k[i, 0]), float(k[i, 1])))
                 for i in range(min(len(k), 27)) if k[i, 2] > 0.3]
        if len(pairs) < 6:
            continue
        src = np.array([p[1] for p in pairs], np.float32).reshape(-1, 1, 2)
        dst = np.array([p[0] for p in pairs], np.float32).reshape(-1, 1, 2)
        H, _ = cv2.findHomography(src, dst, cv2.RANSAC, 3.0)  # px→world
        if H is None:
            continue
        n_clus += 1
        Hi = np.linalg.inv(H)
        pts = c["pts"]
        for li in range(4):  # 每条线 2 个人工点
            for pt in pts[li * 2:li * 2 + 2]:
                w = cv2.perspectiveTransform(
                    np.array([[[pt[0], pt[1]]]], np.float32), H).reshape(2)
                dists_ft.append(LINES_WORLD[li][1](w[0], w[1]))
                pass  # 像素回投=浮点往返误差平凡(恒0)已删——dist_ft 即拟合质量
    return {
        "metric": "line_dist",
"definition": "B0人工线点(有效簇×8点)经模型推理H反投世界后,到所属边线垂直距离(ft);往返像素误差平凡已删",
        "denominator": f"{n_clus} 簇 × 8 线点" if n_clus else "0",
        "dist_p50_ft": pct(dists_ft, 50), "dist_p90_ft": pct(dists_ft, 90),
        "dist_mean_ft": round(float(np.mean(dists_ft)), 2) if dists_ft else None,

        "note": "待预注册(无冻结线,本文只分报真实数字);BAD_B0 4 簇已剔除",
        "model_sha": sha256_of(MODEL),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--metric", default="all", choices=["all", "corner", "line"])
    a = ap.parse_args()
    out = {"generated": datetime.now().isoformat(timespec="seconds"),
           "line": "court几何线 BP-1 · V2 三指标分报 (DISPATCH 卡4)"}
    if a.metric in ("all", "corner"):
        out["corner_err_px"] = metric_corner()
        print("① corner:", out["corner_err_px"]["p50_px"], "/",
              out["corner_err_px"]["p90_px"], "px  分母",
              out["corner_err_px"]["denominator"])
    if a.metric in ("all", "line"):
        out["line_dist"] = metric_line()
        ld = out["line_dist"]
        print("② line_dist:", ld["dist_p50_ft"], "ft / p90", ld["dist_p90_ft"],
              "ft  分母", ld["denominator"])
    out["foot_err_m"] = {
        "metric": "foot_err_m", "value": None,
        "missing_reason": "需脚点世界真值——等卡1(T1 小金标线)的 V2 几何 held-out 金标",
    }
    json.dump(out, open(OUT_JSON, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    # GATEREPORT 追加（BP-1 节）
    with open(REPORT, "a", encoding="utf-8") as f:
        f.write(f"\n## BP-1 V2 三指标分报 · {out['generated']}\n\n")
        c = out.get("corner_err_px", {})
        l = out.get("line_dist", {})
        f.write(f"- ① corner_err_px: p50={c.get('p50_px')} / p90={c.get('p90_px')}"
                f" / mean={c.get('mean_px')} ｜ 分母 {c.get('denominator')}"
                f" ｜ gold sha={c.get('gold_sha')} quads sha={c.get('quads_sha')}\n")
        f.write(f"- ② line_dist: p50={l.get('dist_p50_ft')}ft / p90={l.get('dist_p90_ft')}ft"
                f"｜ 分母 {l.get('denominator')}"
                f" ｜ model sha={l.get('model_sha')} ｜ 待预注册\n")
        f.write(f"- ③ foot_err_m: N/A（{out['foot_err_m']['missing_reason']}）\n")
    print("→", OUT_JSON, "＆ GATEREPORT 追加完成")


if __name__ == "__main__":
    main()
