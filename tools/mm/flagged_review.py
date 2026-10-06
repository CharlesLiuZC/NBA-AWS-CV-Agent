# -*- coding: utf-8 -*-
"""flagged 复核臂(卡3 P0-C①) — Teacher(GLM-5.3-flash) 复核 framefeat flagged 项
模式: 图像复核(源=锁定场mp4, 帧号≈秒) + JSON上下文复核(源缺失时)
判定 action: keep(flag误报) | discard_as_replay_or_studio(回放/演播室,game域无效) |
             fix(给出修正读数) | needs_image
输出: <dir>/_qa_review.jsonl + logs/flagged_review_status.json
用法: python flagged_review.py [dirs...]   (默认 sample+1207)
"""
import base64
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import urllib.request

ROOT = Path(r"D:\Desktop\NBA AWS")
FF = ROOT / "knowledge_base" / "processed" / "frame_feats"
LOCKED_MP4 = ROOT / "videos" / "NBA常规赛_独行侠vs火箭中文解说全场回放_1080P.mp4"
STATUS = ROOT / "tools" / "mm" / "logs" / "flagged_review_status.json"
API = "https://open.bigmodel.cn/api/anthropic/v1/messages"
KEY = os.environ.get("ZHIPU_API_KEY", "")
CONC = 4

PROMPT = """你是 NBA 数据质检员。这是转播视频第 {sec} 秒的画面，此前自动质检 flag 了该帧的记分牌读取:
flag: {check} | {detail}
帧的原读取: quarter={q} clock={c} score={s}

看图判定(不确定就选 needs_image, 禁猜):
A) discard_as_replay_or_studio: 该帧是回放/演播室/赛前/横幅特写——比分牌非实时, game 域数据不能进训练集
B) keep: 画面是正常比赛且原读取自洽(flag 误报, 例如节间比分重置/加时)
C) fix: 正常比赛但读错了, 给出正确读数
只输出 JSON: {{"action":"A|B|C|needs_image","reason":"≤30字","fix":{{"quarter":"...","clock":"...","score":"..."}}|null}}"""


def beat(**kw):
    STATUS.parent.mkdir(exist_ok=True)
    STATUS.write_text(json.dumps({"track": "flagged_review", "ts": time.time(), **kw},
                                 ensure_ascii=False))


def call53(image_b64: str | None, prompt: str):
    content = []
    if image_b64:
        content.append({"type": "image", "source": {"type": "base64",
                       "media_type": "image/jpeg", "data": image_b64}})
    content.append({"type": "text", "text": prompt})
    body = json.dumps({"model": "glm-5.3-flash", "max_tokens": 2048,
                       "messages": [{"role": "user", "content": content}]}).encode()
    for i in range(4):
        try:
            req = urllib.request.Request(API, data=body, headers={
                "x-api-key": KEY, "anthropic-version": "2023-06-01",
                "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=120) as r:
                blocks = json.loads(r.read()).get("content", [])
            txt = next((b.get("text", "") for b in blocks if b.get("type") == "text"), "")
            txt = txt.removeprefix("```json").removesuffix("```").strip()
            return json.loads(txt)
        except Exception as e:
            if i == 3:
                return {"action": "needs_image", "reason": f"api_err:{str(e)[:40]}", "fix": None}
            time.sleep(10 * (i + 1))


def grab_frame(sec: int) -> str | None:
    out = FF / "_tmp_review" / f"f{sec}.jpg"
    out.parent.mkdir(exist_ok=True)
    if not out.exists():
        r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", str(sec),
                            "-i", str(LOCKED_MP4), "-frames:v", "1", "-q:v", "4", str(out)],
                           capture_output=True, timeout=60)
        if r.returncode != 0:
            return None
    return base64.b64encode(out.read_bytes()).decode()


def review_item(d: Path, item: dict):
    fj = d / item["frame"].replace(".jpg", ".json")
    frame = json.loads(fj.read_text(encoding="utf-8")) if fj.exists() else {}
    g = frame.get("game") or {}
    prompt = PROMPT.format(sec=int(item["frame"][6:12]), check=item["check"],
                           detail=item["detail"], q=g.get("quarter"), c=g.get("game_clock"),
                           s=g.get("score"))
    b64 = None
    if d.name == "houdal_0201_sample" and LOCKED_MP4.exists():
        b64 = grab_frame(int(item["frame"][6:12]))
    res = call53(b64, prompt)
    return {"frame": item["frame"], "check": item["check"], "detail": item["detail"],
            "mode": "image" if b64 else "json_ctx", **{k: res.get(k) for k in ("action", "reason", "fix")}}


def main():
    if not KEY:
        sys.exit("缺 ZHIPU_API_KEY")
    dirs = sys.argv[1:] or ["houdal_0201_sample", "gameday_20251207_full"]
    jobs = []
    for name in dirs:
        d = FF / name
        for it in json.loads((d / "_qa_flagged.json").read_text(encoding="utf-8")):
            jobs.append((d, it))
    beat(stage="start", total=len(jobs))
    print(f"复核 {len(jobs)} 条(图像={sum(1 for d,_ in jobs if d.name=='houdal_0201_sample')} JSON={sum(1 for d,_ in jobs if d.name!='houdal_0201_sample')})")
    n = 0
    outs = {name: (FF / name / "_qa_review.jsonl").open("w", encoding="utf-8") for name in dirs}
    with ThreadPoolExecutor(max_workers=CONC) as pool:
        futs = {pool.submit(review_item, d, it): d.name for d, it in jobs}
        for fut in as_completed(futs):
            rec = fut.result()
            outs[futs[fut]].write(json.dumps(rec, ensure_ascii=False) + "\n")
            n += 1
            beat(stage="running", done=n, total=len(jobs))
    for f in outs.values():
        f.close()
    beat(stage="done", done=n)
    from collections import Counter
    cnt = Counter()
    for name in dirs:
        for line in (FF / name / "_qa_review.jsonl").open(encoding="utf-8"):
            cnt[json.loads(line)["action"]] += 1
    print("DONE", dict(cnt))


if __name__ == "__main__":
    main()
