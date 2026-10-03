# -*- coding: utf-8 -*-
"""创建 CVAT court 标注任务并上传 137 帧。

用法: python cvat_setup_task.py create|upload_annot
- create:       建任务(48点 skeleton) + 上传帧 zip + 轮询到 ready
- upload_annot: 把 pred_court.csv 转 CVAT for images 1.1 XML 上传为预标注
"""
import io, json, sys, time, csv, zipfile
from pathlib import Path
import requests

ROOT = Path(r"D:\Desktop\NBA AWS")
BASE = "http://localhost:8080/api"  # 新版 CVAT 无 v1 前缀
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
FRAMES = ROOT / "tools" / "annot_frames"
PRED = ROOT / "tools" / "pred_court" / "pred_court.csv"
TASK_NAME = "court-kpt48-137frames"

# 48 点 skeleton（索引名与 court_kpt.pt/keypoint_map.py 对齐）
# 关键：svg 模板必须带 48 个 circle 节点（data-label-name 引用子标签，
# server 创建时替换为 data-label-id）。svg 为空 → 前端 addSkeleton undefined.attr 崩溃。
COURT_SVG = "".join(
    f'<circle r="10" cx="{80 + (i % 12) * 30}" cy="{60 + (i // 12) * 40}" '
    f'data-node-id="p{i}" data-element-id="{i}" data-label-name="p{i}" '
    f'fill="#%06x" fill-opacity="0.8"/>' % ((0x3a * i + 0x7bc275) & 0xffffff)
    for i in range(48)
)
COURT_LABEL = {
    "name": "court", "type": "skeleton", "color": "#33cc33",
    "svg": COURT_SVG,
    "sublabels": [
        {"name": f"p{i}", "type": "points",
         "color": "#%06x" % ((0x3a * i + 0x7bc275) & 0xffffff)}
        for i in range(48)
    ],
}


def login(s):
    r = s.post(f"{BASE}/auth/login", json={"username": USER, "password": PWD})
    r.raise_for_status()
    return r.json()["key"]


def create_task():
    s = requests.Session()
    key = login(s)
    h = {"Authorization": f"Token {key}"}
    r = s.post(f"{BASE}/tasks", headers={**h, "Accept": "application/vnd.cvat+json"}, json={
        "name": TASK_NAME,
        "labels": [COURT_LABEL],
        "segment_size": 20,
        "image_quality": 95,
    })
    if r.status_code == 400 and "name" in str(r.json()):
        # 任务已存在 → 找回来
        r2 = s.get(f"{BASE}/tasks", headers=h, params={"name": TASK_NAME})
        tid = r2.json()["results"][0]["id"]
        print("task exists:", tid)
        return tid, s, h
    r.raise_for_status()
    tid = r.json()["id"]
    print("task created:", tid)

    # 打包帧
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for jpg in sorted(FRAMES.glob("t*.jpg")):
            z.write(jpg, jpg.name)
        z.writestr("manifest.csv", (FRAMES / "manifest.csv").read_bytes())
    buf.seek(0)
    r = s.post(f"{BASE}/tasks/{tid}/data", headers=h,
               files={"client_files[0]": ("frames.zip", buf, "application/zip")},
               data={"image_quality": 95, "use_zip_chunks": "true"})
    r.raise_for_status()
    # 轮询（图片任务 ready 后 status == "annotation"）
    for _ in range(120):
        st = s.get(f"{BASE}/tasks/{tid}", headers=h).json()
        if st["status"] == "annotation":
            print("task ready:", tid, "size:", st["size"])
            return tid, s, h
        if st["status"] == "failed":
            raise RuntimeError("task creation failed: " + json.dumps(st.get("error_report", st)))
        time.sleep(5)
    raise TimeoutError("task not ready in 10min")


def upload_annot():
    s = requests.Session()
    key = login(s)
    h = {"Authorization": f"Token {key}"}
    r = s.get(f"{BASE}/tasks", headers=h, params={"name": TASK_NAME})
    tid = r.json()["results"][0]["id"]
    print("task:", tid)

    # 取 label id（court 主 label + p0..p47 sublabels）
    lab_url = s.get(f"{BASE}/tasks/{tid}", headers=h).json()["labels"]["url"]
    lab_page = s.get(lab_url, headers=h).json()
    main_label = lab_page["results"][0]
    sub_ids = {sl["name"]: sl["id"] for sl in main_label["sublabels"]}
    main_id = main_label["id"]

    # 任务内真实帧名列表（帧号 = 列表序号）
    meta_url = s.get(f"{BASE}/tasks/{tid}/data/meta", headers=h).json()
    frame_names = [f["name"] for f in meta_url["frames"]] if "frames" in meta_url else None
    if frame_names is None:
        # 兜底：按上传的 zip 名字典序重建（与 CVAT 导入一致）
        frame_names = [p.name for p in sorted(FRAMES.glob("t*.jpg"))]
    name2fid = {n: i for i, n in enumerate(frame_names)}

    # 读预标注: frame -> {"W":..,"H":..,"pts":[(idx,x,y,conf)]}
    pred = {}
    for row in csv.DictReader(open(PRED)):
        d = pred.setdefault(row["frame"], {"W": row["W"], "H": row["H"], "pts": []})
        d["pts"].append((int(row["pt_idx"]), float(row["x"]), float(row["y"]), float(row["conf"])))

    def mk_shape(fid, pts):
        ptmap = {p[0]: p for p in (pts or [])}
        elements = []
        for i in range(48):
            if i in ptmap:
                _, x, y, c = ptmap[i]
                elements.append({
                    "type": "points", "label_id": sub_ids[f"p{i}"], "frame": fid,
                    "points": [round(x, 1), round(y, 1)],
                    "outside": c <= 0.3, "occluded": False, "source": "manual",
                })
            else:
                elements.append({
                    "type": "points", "label_id": sub_ids[f"p{i}"], "frame": fid,
                    "points": [0.0, 0.0],
                    "outside": True, "occluded": False, "source": "manual",
                })
        return {
            "type": "skeleton", "label_id": main_id, "frame": fid,
            "points": [], "elements": elements,
            "z_order": 1, "outside": False, "occluded": False, "source": "manual",
        }

    # 全部 137 帧都建 skeleton；按 job 分组逐个 PUT（绝对帧号）
    jobs = s.get(f"{BASE}/jobs", headers=h, params={"task_id": tid}).json()["results"]
    n_done = 0
    for j in sorted(jobs, key=lambda x: x["start_frame"]):
        a, b = j["start_frame"], j["stop_frame"]
        shapes = []
        for fid in range(a, b + 1):
            fname = frame_names[fid] if fid < len(frame_names) else None
            pts = pred.get(fname, {}).get("pts") if fname else None
            shapes.append(mk_shape(fid, pts))
        payload = {"version": 0, "tags": [], "shapes": shapes, "tracks": []}
        r = s.put(f"{BASE}/jobs/{j['id']}/annotations",
                  headers={**h, "Content-Type": "application/json",
                           "Accept": "application/vnd.cvat+json"},
                  json=payload)
        n_done += r.status_code == 200
        print(f"job {j['id']} frames {a}-{b}: {r.status_code}")
    print("done jobs:", n_done, "/", len(jobs))
    return 0 if n_done == len(jobs) else 1


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "create"
    if cmd == "create":
        create_task()
    elif cmd == "upload_annot":
        upload_annot()
    elif cmd == "delete":
        s = requests.Session()
        key = login(s)
        h = {"Authorization": f"Token {key}"}
        r = s.get(f"{BASE}/tasks", headers=h, params={"name": TASK_NAME})
        for t in r.json()["results"]:
            d = s.delete(f"{BASE}/tasks/{t['id']}", headers=h)
            print("delete task", t["id"], ":", d.status_code)
