# -*- coding: utf-8 -*-
"""S3-pose-17：rtmlib 17 点骨骼预标注 → CVAT 任务。

步骤:
  1. rtmlib Body(RTMPose) 推理 tools/annot_frames 137 帧（CPU，onnxruntime）
  2. 建 S3-pose-17 任务（skeleton 17 点，svg 模板 data-label-name 引用——防 addSkeleton 崩溃坑）
  3. 生成 LabeledData JSON 逐 job PUT（每人一个 skeleton，v=outside 映射 score）
"""
import json, sys, time, io, zipfile
from pathlib import Path
import requests

ROOT = Path(r"D:\Desktop\NBA AWS")
FRAMES = ROOT / "tools" / "annot_frames"
PRED_OUT = ROOT / "tools" / "pred_pose17"
PRED_OUT.mkdir(exist_ok=True)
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


def infer():
    import cv2
    from rtmlib import Body
    imgs = sorted(FRAMES.glob("t*.jpg"))
    body = Body(mode="balanced", device="cpu")
    out = {}
    for i, jpg in enumerate(imgs):
        img = cv2.imread(str(jpg))
        pts, scores = body(img)
        persons = []
        if pts is not None:
            for p in range(pts.shape[0]):
                persons.append({"kpts": pts[p].tolist(), "scores": scores[p].tolist()})
        out[jpg.name] = persons
        print(f"[{i+1}/{len(imgs)}] {jpg.name}: {len(persons)} persons", flush=True)
    json.dump(out, open(PRED_OUT / "pose17.json", "w"))
    print("saved:", PRED_OUT / "pose17.json")
    return out


def _login(s):
    key = s.post(f"{BASE}/auth/login", json={"username": USER, "password": PWD}).json()["key"]
    return {"Authorization": f"Token {key}"}


def create_task(s, h):
    r = s.get(f"{BASE}/tasks", headers=h, params={"name": S3_NAME}).json()
    if r["results"]:
        return r["results"][0]["id"]
    svg = "".join(
        f'<circle r="8" cx="{60 + (i % 6) * 25}" cy="{50 + (i // 6) * 35}" '
        f'data-node-id="{n}" data-element-id="{i}" data-label-name="{n}" '
        f'fill="#%06x" fill-opacity="0.85"/>' % ((0x2f * (i + 3) + 0x6a41c7) & 0xffffff)
        for i, n in enumerate(COCO17))
    label = {
        "name": "person", "type": "skeleton", "color": "#3388ff", "svg": svg,
        "sublabels": [{"name": n, "type": "points", "color": "#%06x" % ((0x2f * (i + 3) + 0x6a41c7) & 0xffffff)}
                      for i, n in enumerate(COCO17)],
    }
    r = s.post(f"{BASE}/tasks", headers={**h, "Accept": "application/vnd.cvat+json"},
               json={"name": S3_NAME, "labels": [label], "segment_size": 20, "image_quality": 95})
    r.raise_for_status()
    tid = r.json()["id"]
    print("S3 task created:", tid)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for jpg in sorted(FRAMES.glob("t*.jpg")):
            z.write(jpg, jpg.name)
    buf.seek(0)
    r = s.post(f"{BASE}/tasks/{tid}/data", headers=h,
               files={"client_files[0]": ("frames.zip", buf, "application/zip")},
               data={"image_quality": 95, "use_zip_chunks": "true"})
    r.raise_for_status()
    for _ in range(120):
        st = s.get(f"{BASE}/tasks/{tid}", headers=h).json()
        if st["status"] == "annotation" and st["size"] > 0:
            print("S3 task ready:", tid, "size:", st["size"])
            return tid
        if st["status"] == "failed":
            raise RuntimeError(json.dumps(st.get("error_report", st)))
        time.sleep(5)
    raise TimeoutError("S3 not ready")


def upload_pred(s, h, tid, pred):
    lab_url = s.get(f"{BASE}/tasks/{tid}", headers=h).json()["labels"]["url"]
    main = s.get(lab_url, headers=h).json()["results"][0]
    sub_ids = {sl["name"]: sl["id"] for sl in main["sublabels"]}
    main_id = main["id"]

    meta = s.get(f"{BASE}/tasks/{tid}/data/meta", headers=h).json()
    frames_field = meta["frames"] if isinstance(meta, dict) and "frames" in meta else meta
    frame_names = [f["name"] if isinstance(f, dict) else str(f) for f in frames_field]

    jobs = s.get(f"{BASE}/jobs", headers=h, params={"task_id": tid}).json()["results"]
    n_ok = 0
    for j in sorted(jobs, key=lambda x: x["start_frame"]):
        shapes = []
        for fid in range(j["start_frame"], j["stop_frame"] + 1):
            fname = frame_names[fid] if fid < len(frame_names) else None
            persons = sorted((pred.get(fname) or []),
                             key=lambda p: -sum(p["scores"]) / max(1, len(p["scores"])))[:12]
            for pid, person in enumerate(persons):
                kpts, scs = person["kpts"], person["scores"]
                elements = []
                for i, n in enumerate(COCO17):
                    x, y = float(kpts[i][0]), float(kpts[i][1])
                    outside = float(scs[i]) < 0.3
                    elements.append({
                        "type": "points", "label_id": sub_ids[n], "frame": fid,
                        "points": [round(x, 1), round(y, 1)],
                        "outside": outside, "occluded": False, "source": "manual",
                    })
                shapes.append({
                    "type": "skeleton", "label_id": main_id, "frame": fid,
                    "points": [], "elements": elements,
                    "z_order": pid + 2, "outside": False, "occluded": False, "source": "manual",
                })
        payload = {"version": 0, "tags": [], "shapes": shapes, "tracks": []}
        r = s.put(f"{BASE}/jobs/{j['id']}/annotations",
                  headers={**h, "Content-Type": "application/json", "Accept": "application/vnd.cvat+json"},
                  json=payload)
        n_ok += r.status_code == 200
        print(f"job {j['id']}: {r.status_code} shapes={len(shapes)}", flush=True)
    print("done jobs:", n_ok, "/", len(jobs))


if __name__ == "__main__":
    step = sys.argv[1] if len(sys.argv) > 1 else "all"
    pred_file = PRED_OUT / "pose17.json"
    pred = json.load(open(pred_file)) if pred_file.exists() else None
    if step in ("infer", "all") and pred is None:
        pred = infer()
    if step in ("upload", "all"):
        s = requests.Session()
        h = _login(s)
        tid = create_task(s, h)
        upload_pred(s, h, tid, pred)
