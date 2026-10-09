# -*- coding: utf-8 -*-
"""court48_coco(COCO keypoints) -> YOLO detect 标签（bbox 归一化; keypoints 保留待 pose 用）。"""
import os, json, shutil

RF = "/root/autodl-tmp/mig4090/rf"
ds = os.path.join(RF, "court48_ds")
shutil.rmtree(ds, ignore_errors=True)
tot = 0
for sub in ["train", "valid"]:
    os.makedirs(f"{ds}/{sub}/labels", exist_ok=True)
    os.makedirs(f"{ds}/{sub}/images", exist_ok=True)
    coco = json.load(open(f"{RF}/court48_coco/{sub}/_annotations.coco.json", encoding="utf-8"))
    imgs = {}
    for im in coco.get("images", []):
        fn = im.get("file_name")
        if isinstance(fn, str) and im.get("width") and im.get("height"):
            imgs[im["id"]] = (fn, im["width"], im["height"])
    per = {}
    for a in coco.get("annotations", []):
        meta = imgs.get(a.get("image_id"))
        bbox = a.get("bbox")
        if not meta or not isinstance(bbox, list) or len(bbox) != 4:
            continue
        fn, w, h = meta
        x, y, bw, bh = (float(v) for v in bbox)
        xc, yc = (x + bw/2)/w, (y + bh/2)/h
        per.setdefault(fn, []).append(f"0 {xc:.6f} {yc:.6f} {bw/w:.6f} {bh/h:.6f}")
    n = 0
    for fn, lines in per.items():
        with open(f"{ds}/{sub}/labels/{os.path.splitext(fn)[0]}.txt", "w") as f:
            f.write("\n".join(lines))
        n += 1
    ni = 0
    for _iid, meta in imgs.items():
        fn = meta[0]
        try:
            src = os.path.join(RF, "court48_coco", sub, fn)
            dst = f"{ds}/{sub}/images/{fn}"
            if os.path.exists(src) and not os.path.exists(dst):
                try:
                    os.symlink(src, dst); ni += 1
                except OSError:
                    shutil.copy(src, dst); ni += 1
            elif os.path.exists(dst):
                ni += 1
        except Exception as e:
            print("SKIP_IMG", repr(fn)[:60], repr(e)[:60], flush=True)
    print(sub, "labels:", n, "images:", ni, flush=True)
    tot += n
print("CONVERT_DONE total", tot)
