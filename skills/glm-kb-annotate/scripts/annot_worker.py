# -*- coding: utf-8 -*-
"""双端标注 worker(--side cloud|local): 同一份代码保证口径一致 kb.annotate.v1。
流程: 取本侧任务 -> OSS 拉 frames.zip -> 解压抽帧 -> GLM-5.3-flash Teacher JSON(带帧时间戳) ->
结果传 OSS results/<bvid>/ -> 更新 progress_<side>.json -> 删本地临时。
本端 3 线程并发; 429 退避; 单视频失败跳过并记 results/<bvid>/_error.json。
"""
import sys, os, json, time, zipfile, pathlib, threading, queue as q, shutil
BASE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
sys.path.insert(0, r"D:/Desktop/NBA AWS/knowledge_base/scripts")
from glm_client import chat, extract_json

SIDE = "cloud" if "--side" in sys.argv and sys.argv[sys.argv.index("--side")+1] == "cloud" else "local"
IS_SERVER = "--server" in sys.argv
LIMIT = int(sys.argv[sys.argv.index("--limit")+1]) if "--limit" in sys.argv else 999

if IS_SERVER:
    B = pathlib.Path("/root/autodl-tmp/nba_dl")
    TMP = B / "annot_tmp"
    import requests as rq
    class _S:  # 服务器: requests(国内直连 bigmodel/oss)
        def get(self, url, **kw): return rq.get(url, timeout=60, **kw)
    import oss2
    env = dict(l.split("=", 1) for l in (B / "oss_env.local").read_text().splitlines() if "=" in l)
    bucket = oss2.Bucket(oss2.Auth(env["OSS_AK"].strip(), env["OSS_SK"].strip()),
                         env["OSS_ENDPOINT"].strip(), env["OSS_BUCKET"].strip())
    KEY = (B / "glm.env").read_text(encoding="utf-8")
else:
    ROOT = pathlib.Path(r"D:/Desktop/NBA AWS")
    TMP = ROOT / "videos" / "annot_tmp"
    from oss_upload import get_bucket
    bucket = get_bucket()
    KEY = (ROOT / "knowledge_base" / ".env").read_text(encoding="utf-8")

Q_PREFIX = "kb/annotate"
MODEL = "glm-5.3-flash"
TEACHER_SYSTEM = ("你是 NBA 战术 Teacher。只依据帧内可见事实(球衣号码/球队颜色/站位/球位置/记分牌), 不臆测。"
                  "输出严格 JSON 八字段: event, key_players, space_creator, gravity_creator, "
                  "actual_action, alternatives(数组[{option,probability}]), why, counterfactual。")

def log(*a):
    print(f"[{SIDE} {time.strftime('%H:%M:%S')}]", *a, flush=True)

def oss_put(key, data_or_path):
    if isinstance(data_or_path, (bytes, bytearray)):
        bucket.put_object(key, bytes(data_or_path))
    else:
        bucket.put_object_from_file(key, str(data_or_path))

def progress(update):
    key = f"{Q_PREFIX}/progress_{SIDE}.json"
    try:
        p = json.loads(bucket.get_object(key).read())
    except Exception:
        p = {"done": 0, "total": 0, "current": "", "ts": 0}
    p.update(update); p["ts"] = time.time()
    oss_put(key, json.dumps(p).encode())

def annotate_frame(img_bytes, frame_name, ts_str, context):
    import base64, urllib.request
    key_line = [l for l in KEY.splitlines() if l.startswith("ZHIPU_API_KEY")][0]
    zkey = key_line.split("=", 1)[1].strip()
    b64 = base64.b64encode(img_bytes).decode()
    prompt = (f"帧时间戳 {ts_str}。{context or ''}\n分析这帧篮球画面, 输出 Teacher JSON(只 JSON):")
    body = {"model": MODEL, "max_tokens": 1500, "temperature": 0.1,
            "messages": [{"role": "user", "content": [
                {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": b64}},
                {"type": "text", "text": prompt}]}]}
    req = urllib.request.Request(
        "https://open.bigmodel.cn/api/anthropic/v1/messages",
        data=json.dumps(body).encode(),
        headers={"x-api-key": zkey, "anthropic-version": "2023-06-01", "Content-Type": "application/json"})
    for att in range(4):
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                d = json.loads(r.read().decode())
            txt = "".join(b.get("text", "") for b in d.get("content", []) if b.get("type") == "text")
            return extract_json(txt)
        except Exception as e:
            code = getattr(e, "code", None)
            log(f"  [glm retry {att}] {code or repr(e)[:50]}")
            time.sleep(20 + att * 25)
    return None

def process_task(task):
    bvid = task["bvid"]
    tdir = TMP / bvid
    tdir.mkdir(parents=True, exist_ok=True)
    zpath = tdir / "frames.zip"
    try:
        bucket.get_object_to_file(task["frames_zip"], str(zpath))
        with zipfile.ZipFile(zpath) as z:
            z.extractall(tdir)
        zpath.unlink()
    except Exception as e:
        log(f"[zip fail] {bvid}: {repr(e)[:70]}"); return False
    # 帧时间戳(如有 index)
    ts_map = {}
    try:
        idx = json.loads(bucket.get_object(task.get("index") or "").read())
        for it in (idx if isinstance(idx, list) else idx.get("frames") or []):
            f = it.get("file") or it.get("frame")
            if f:
                ts_map[pathlib.Path(f).name] = it.get("t") or it.get("timestamp") or ""
    except Exception:
        pass
    imgs = sorted(list(tdir.glob("*.jpg")) + list(tdir.glob("*.png")))
    if not imgs:
        log(f"[no frames] {bvid}"); return False
    step = max(1, len(imgs) // 40)          # 每视频最多 40 帧
    picks = imgs[::step][:40]
    # 转写上下文(可选)
    ctx = ""
    try:
        tr = json.loads(bucket.get_object(task.get("transcript") or "").read())
        items = tr if isinstance(tr, list) else tr.get("segments") or []
        if items:
            ctx = "转写参考(时间轴): " + " / ".join(
                (str(x.get("t", "")) + " " + str(x.get("text", ""))[:40]) for x in items[:6])
    except Exception:
        pass
    ok = 0
    for img in picks:
        ts = ts_map.get(img.name, "")
        j = annotate_frame(img.read_bytes(), img.name, ts, ctx)
        if j and j.get("event"):
            j.update({"schema": "kb.annotate.v1", "bvid": bvid, "frame": img.name,
                      "t": ts, "annotator": MODEL, "ts": time.time()})
            oss_put(f"{Q_PREFIX}/results/{bvid}/{img.stem}.json", json.dumps(j, ensure_ascii=False).encode())
            ok += 1
        time.sleep(1)
    marker = {"bvid": bvid, "frames_total": len(picks), "ok": ok,
              "status": "ok" if ok >= len(picks) * 0.5 else "partial", "ts": time.time()}
    oss_put(f"{Q_PREFIX}/results/{bvid}/_complete.json", json.dumps(marker, ensure_ascii=False).encode())
    log(f"[done] {bvid} ok={ok}/{len(picks)} status={marker['status']}")
    return True

def worker(qq, st):
    while True:
        try:
            task = qq.get_nowait()
        except q.Empty:
            return
        bvid = task["bvid"]
        try:
            if process_task(task):
                st["done"] += 1
            progress({"done": st["done"], "current": bvid})
        except Exception as e:
            log(f"[FAIL] {bvid}: {repr(e)[:80]}")
            try:
                oss_put(f"{Q_PREFIX}/results/{bvid}/_error.json",
                        json.dumps({"bvid": bvid, "err": repr(e)[:200], "ts": time.time()}).encode())
            except Exception:
                pass
        finally:
            qq.task_done()
        shutil_free()

def shutil_free():
    if SIDE == "local" and TMP.exists():
        for d in TMP.glob("*"):
            try:
                if d.is_file():
                    d.unlink()
                else:
                    shutil.rmtree(d, ignore_errors=True)
            except Exception:
                pass

def main():
    plan = json.loads(bucket.get_object(f"{Q_PREFIX}/queue.json").read())
    tasks = plan[SIDE]
    todo = [t for t in tasks if t["bvid"] not in done_set()]
    log(f"side={SIDE} todo={len(todo)}/{len(tasks)} limit={LIMIT}")
    qq = q.Queue()
    for t in todo[:LIMIT]:
        qq.put(t)
    st = {"done": 0}
    progress({"total": len(tasks), "current": "start"})
    workers = [threading.Thread(target=worker, args=(qq, st), daemon=True) for _ in range(3)]
    for w in workers:
        w.start()
    qq.join()
    log(f"[ALL DONE] {st['done']}")

def done_set():
    try:
        return {o.key.split("/")[-3] for o in
                __import__("oss2").ObjectIterator(bucket, prefix=f"{Q_PREFIX}/results/")
                if o.key.endswith("/_complete.json")}
    except Exception:
        return set()

if __name__ == "__main__":
    main()
