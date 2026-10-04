# -*- coding: utf-8 -*-
"""CVAT 球场边界四边形任务：b1 全帧率抽 1/3 → 每帧预放绿色四边形（用户参考图样式）。

复用历史 S3 任务机制（cvat_s3_filter.py cmd_upload 的 court_poly #00ff88 polygon 预标注），
放大到 b1 规模：2500 帧 × 每帧 1 个绿色 polygon（健康自动边界优先，退化/缺失用默认四边形），
队员只需拖四角贴住球场边线。

用法:
  python cvat_quad_task.py build    # 建 task → 传帧 → 预放四边形 → 分配 job → 接管⭐
  python cvat_quad_task.py status   # 查任务状态/进度
"""
import io
import json
import sys
import time
import zipfile
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
IMG_DIR = TOOLS / "fast_data" / "b1" / "img"
POSE_DIR = TOOLS / "fast_data" / "b1" / "pose"
TMP = TOOLS / "_cvat_upload"

BASE = "https://buge.charlesliuzc.cloud:8443/api"


def _creds():
    import os
    pw = os.environ.get("CVAT_ADMIN_PW")
    if not pw:
        f = TOOLS / "cloud" / "cvat_pw.json"
        pw = json.loads(f.read_text(encoding="utf-8"))["nba_admin"]
    return "nba_admin", pw


USER, PWD = _creds()

TASK_NAME = "[⭐当前唯一任务]球场边界·绿色四边形｜拖四角贴边线｜手册→buge.charlesliuzc.cloud/annot/guide"
OLD_STAR = "[⭐当前唯一任务]球场48点边界锚点｜手册→buge.charlesliuzc.cloud/annot/guide"
OLD_NEW = "[⏸已暂停·先做边界]球场48点锚点｜手册→buge.charlesliuzc.cloud/annot/guide"

STRIDE = 3                 # 每 3 帧取 1（≈8.3fps，与自研 R 模式 rStep=3 同密度）
SEGMENT = 250              # 2500 帧 → 10 job → 5 人 × 2
ZIPS = 5                   # 上传分 5 个 zip（每个 500 帧）
LABEL = {"name": "court_poly", "type": "polygon", "color": "#00ff88",
         "attributes": []}
DEFAULT_QUAD = [[153.6, 972.0], [1766.4, 972.0], [1766.4, 259.2], [153.6, 259.2]]  # 近角在下(cNL,cNR)，语义正序
# 健康边界判定：bbox 面积 ≥5% 画面且两轴跨度 ≥80px（b1 实测 3129 帧退化点云必须过滤）


def login():
    s = requests.Session()
    r = s.post(f"{BASE}/auth/login", json={"username": USER, "password": PWD},
               timeout=30)
    r.raise_for_status()
    return s, {"Authorization": f"Token {r.json()['key']}"}


def load_boundaries():
    """pose 块 → {帧名: 四边形}；退化/缺失 → 默认四边形。"""
    bmap, n_auto, n_def = {}, 0, 0
    for f in sorted(POSE_DIR.glob("chunk_*.json")):
        for k, v in json.load(open(f, encoding="utf-8")).items():
            b = v.get("boundary")
            if b:
                xs = [p[0] for p in b]
                ys = [p[1] for p in b]
                if ((max(xs) - min(xs)) * (max(ys) - min(ys)) >= 0.05 * 1920 * 1080
                        and max(xs) - min(xs) >= 80 and max(ys) - min(ys) >= 80):
                    bmap[k] = [[round(p[0], 1), round(p[1], 1)] for p in b]
                    n_auto += 1
                    continue
            bmap[k] = DEFAULT_QUAD
            n_def += 1
    return bmap, n_auto, n_def


def pick_frames():
    files = sorted(p.name for p in IMG_DIR.glob("s*.jpg"))
    sel = files[::STRIDE]
    return sel


def jpeg_dims(path):
    with open(path, "rb") as f:
        data = f.read(64 * 1024)
    i = 2
    while i < len(data):
        if data[i] != 0xFF:
            i += 1
            continue
        m = data[i + 1]
        if m in (0xC0, 0xC1, 0xC2, 0xC3):
            h = data[i + 5:i + 7]
            w = data[i + 7:i + 9]
            return int.from_bytes(w, "big"), int.from_bytes(h, "big")
        if m in (0xD8, 0x01) or 0xD0 <= m <= 0xD9:
            i += 2
            continue
        seg = int.from_bytes(data[i + 2:i + 4], "big")
        i += 2 + seg
    return None


def build():
    s, h = login()
    frames = pick_frames()
    print(f"frames: {len(frames)} (stride {STRIDE} of 7500)", flush=True)
    w, hh = jpeg_dims(IMG_DIR / frames[0])
    print(f"frame dims: {w}x{hh}", flush=True)
    assert (w, hh) == (1920, 1080), "默认四边形按 1920x1080 标定，帧尺寸不符请改 DEFAULT_QUAD"

    bmap, n_auto, n_def = load_boundaries()
    print(f"boundaries: auto={n_auto} default={n_def}", flush=True)

    # 已存在则删除重建（幂等重跑）
    r = s.get(f"{BASE}/tasks", headers=h, params={"name": TASK_NAME}).json()
    for x in r["results"]:
        print("delete stale task:", x["id"], flush=True)
        s.delete(f"{BASE}/tasks/{x['id']}", headers=h, timeout=60)

    r = s.post(f"{BASE}/tasks", headers={**h, "Accept": "application/vnd.cvat+json"},
               json={"name": TASK_NAME, "labels": [LABEL],
                     "segment_size": SEGMENT, "image_quality": 95})
    r.raise_for_status()
    tid = r.json()["id"]
    print("task created:", tid, flush=True)

    # 分 zip 打包
    TMP.mkdir(exist_ok=True)
    per = (len(frames) + ZIPS - 1) // ZIPS
    zpaths = []
    for zi in range(ZIPS):
        part = frames[zi * per:(zi + 1) * per]
        if not part:
            break
        zp = TMP / f"quad_{zi}.zip"
        with zipfile.ZipFile(zp, "w", zipfile.ZIP_STORED) as z:
            for name in part:
                z.write(IMG_DIR / name, name)
        zpaths.append(zp)
        print(f"zip {zi}: {len(part)} frames {zp.stat().st_size//1024//1024}MB",
              flush=True)

    files = {f"client_files[{i}]": (zp.name, open(zp, "rb"), "application/zip")
             for i, zp in enumerate(zpaths)}
    for attempt in (1, 2):
        try:
            r = s.post(f"{BASE}/tasks/{tid}/data", headers=h, files=files,
                       data={"image_quality": 95, "use_zip_chunks": "true",
                             "sorting_method": "lexicographical"},
                       timeout=3600)
            print("upload POST:", r.status_code, flush=True)
            r.raise_for_status()
            break
        except Exception as e:
            print(f"upload attempt {attempt} failed: {e}", flush=True)
            if attempt == 2:
                raise
            for zp in zpaths:  # 重开文件句柄
                pass
            files = {f"client_files[{i}]": (zp.name, open(zp, "rb"), "application/zip")
                     for i, zp in enumerate(zpaths)}
    for _ in range(180):
        st = s.get(f"{BASE}/tasks/{tid}", headers=h, timeout=30).json()
        if st["status"] == "annotation":
            print("task ready, size:", st["size"], flush=True)
            break
        if st["status"] == "failed":
            raise RuntimeError("task failed: " + json.dumps(st)[:500])
        time.sleep(10)
    else:
        raise TimeoutError("task not ready in 30min")

    # 帧名 → 预放四边形
    annotate(s, h, tid, bmap)

    for zp in zpaths:
        zp.unlink()
    print("DONE task:", tid, flush=True)


def annotate(s, h, tid, bmap):
    meta = s.get(f"{BASE}/tasks/{tid}/data/meta", headers=h, timeout=120)
    meta.raise_for_status()
    meta = meta.json()
    frames_field = meta["frames"] if isinstance(meta, dict) and "frames" in meta else meta
    names = [f["name"] if isinstance(f, dict) else str(f) for f in frames_field]
    lab = s.get(f"{BASE}/labels", headers=h,
                params={"task_id": tid}, timeout=30).json()
    lab = lab["results"] if isinstance(lab, dict) else lab
    poly_id = next(x["id"] for x in lab if x["name"] == "court_poly")

    jobs = s.get(f"{BASE}/jobs", headers=h, params={"task_id": tid},
                 timeout=30).json()["results"]
    users = s.get(f"{BASE}/users", headers=h, timeout=30).json()
    users = users["results"] if isinstance(users, dict) else users
    ann = {u["username"]: u["id"] for u in users if u["username"].startswith("annotator")}
    ann_ids = [ann[f"annotator0{i}"] for i in range(1, 6)]

    for ji, j in enumerate(sorted(jobs, key=lambda x: x["start_frame"])):
        shapes = []
        for fid in range(j["start_frame"], j["stop_frame"] + 1):
            nm = names[fid]
            shapes.append({"type": "polygon", "label_id": poly_id, "frame": fid,
                           "points": [v for pt in bmap[nm] for v in pt],
                           "z_order": 0, "outside": False, "occluded": False,
                           "source": "auto"})
        r = s.put(f"{BASE}/jobs/{j['id']}/annotations",
                  headers={**h, "Content-Type": "application/json",
                           "Accept": "application/vnd.cvat+json"},
                  json={"version": 0, "tags": [], "shapes": shapes, "tracks": []},
                  timeout=300)
        print(f"job {j['id']} shapes={len(shapes)}: {r.status_code}", flush=True)
        # 分配：每 2 个连续 job 给同一人
        uid = ann_ids[ji // 2] if ji // 2 < len(ann_ids) else ann_ids[ji % 5]
        ra = s.patch(f"{BASE}/jobs/{j['id']}",
                     headers={**h, "Content-Type": "application/json"},
                     json={"assignee": uid}, timeout=30)
        if ra.status_code >= 300:
            ra = s.patch(f"{BASE}/jobs/{j['id']}",
                         headers={**h, "Content-Type": "application/json"},
                         json={"assignee": f"{BASE}/users/{uid}"}, timeout=30)
        print(f"  assign annotator uid={uid}: {ra.status_code}", flush=True)

    # 旧⭐任务降级
    r = s.get(f"{BASE}/tasks", headers=h, params={"name": OLD_STAR}).json()
    for x in r["results"]:
        rr = s.patch(f"{BASE}/tasks/{x['id']}",
                     headers={**h, "Content-Type": "application/json"},
                     json={"name": OLD_NEW}, timeout=30)
        print(f"demote task {x['id']}: {rr.status_code}", flush=True)


def resume():
    """断点续跑：任务已存在（帧已传好）→ 直接预放四边形+分配+降级旧任务。"""
    s, h = login()
    r = s.get(f"{BASE}/tasks", headers=h, params={"name": TASK_NAME}).json()
    if not r["results"]:
        raise SystemExit("task not found: " + TASK_NAME)
    tid = r["results"][0]["id"]
    t = s.get(f"{BASE}/tasks/{tid}", headers=h, timeout=30).json()
    print("task:", tid, "size:", t["size"])
    assert t["size"] == 2500
    bmap, _, _ = load_boundaries()
    annotate(s, h, tid, bmap)
    print("DONE task:", tid)


def status():
    s, h = login()
    r = s.get(f"{BASE}/tasks", headers=h, params={"page_size": 50}).json()
    for x in r["results"]:
        if "四边形" not in x["name"]:
            continue
        print(f"task {x['id']}: {x['name']} size={x['size']} status={x['status']}")
        jobs = s.get(f"{BASE}/jobs", headers=h,
                     params={"task_id": x["id"]}, timeout=30).json()["results"]
        for j in jobs:
            asg = (j.get("assignee") or {}).get("username", "-")
            print(f"  job {j['id']} frames {j['start_frame']}-{j['stop_frame']}"
                  f" state={j['state']} assignee={asg}")


if __name__ == "__main__":
    {"build": build, "resume": resume, "status": status}[
        sys.argv[1] if len(sys.argv) > 1 else "status"]()
