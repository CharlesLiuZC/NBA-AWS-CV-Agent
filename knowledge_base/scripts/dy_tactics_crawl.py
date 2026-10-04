# -*- coding: utf-8 -*-
"""[AutoDL] 抖音篮球战术视频采集 (DouYin_Spider venv_dy)
搜索(篮球战术系关键词)→按时长过滤→下载 mp4(CDN 直链)→meta jsonl(aweme_id/标题/作者/时长/播放地址)
Cookie: /root/autodl-tmp/nba_dl/douyin_cookie.txt (浏览器复制整串, 2483 风控=需登录态)
用法: ./venv_dy/bin/python dy_tactics_crawl.py [--max N]
落盘: /root/autodl-tmp/nba_dl/douyin_raw/<aweme_id>.mp4 + douyin_meta.jsonl (断点=done 文件)
"""
import sys, os, json, time, pathlib, argparse, datetime
sys.path.insert(0, "/root/autodl-tmp/nba_dl/DouYin_Spider")
from builder.auth import DouyinAuth
from dy_apis.douyin_api import DouyinAPI

BASE = pathlib.Path("/root/autodl-tmp/nba_dl")
RAW = BASE / "douyin_raw"
META = BASE / "douyin_meta.jsonl"
DONE = BASE / "logs" / "douyin_done.txt"
COOKIE_F = BASE / "douyin_cookie.txt"
QUERIES = ["篮球战术", "篮球战术分析", "篮球教学 战术板", "NBA战术", "篮球跑位教学"]
DUR_MIN, DUR_MAX = 60, 1200  # 秒; 战术教学多在 1-20min
MAX_PER_QUERY = 30

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--max", type=int, default=0)
    a = ap.parse_args()
    if not COOKIE_F.exists():
        raise SystemExit(f"缺少 {COOKIE_F} — 浏览器登录抖音后复制 Cookie 整串存入该文件")
    cookie = COOKIE_F.read_text(encoding="utf-8").strip()
    auth = DouyinAuth.from_cookie(cookie)
    api = DouyinAPI()
    RAW.mkdir(parents=True, exist_ok=True)
    done = set(DONE.read_text().split()) if DONE.exists() else set()
    pool = {}
    for q in QUERIES:
        try:
            works = api.search_some_general_work(auth, q, num=MAX_PER_QUERY, sort_type="0",
                                                 publish_time="0")
        except Exception as e:
            print(f"[search fail] {q}: {repr(e)[:90]}", flush=True)
            continue
        got = 0
        for w in works:
            aw = w.get("aweme_info") or (w.get("aweme_detail") if isinstance(w, dict) else None) or w
            aid = aw.get("aweme_id") or aw.get("awemeId")
            dur = int(aw.get("duration") or (aw.get("video") or {}).get("timedelta") or 0) // 1000 \
                  if int(aw.get("duration") or 0) > 10000 else int(aw.get("duration") or 0)
            if not aid or aid in done or aid in pool:
                continue
            if dur and not (DUR_MIN <= dur <= DUR_MAX):
                continue
            pool[aid] = {"aweme_id": aid, "desc": (aw.get("desc") or "")[:120],
                         "author": ((aw.get("author") or {}).get("nickname") or ""),
                         "duration": dur, "query": q}
            got += 1
        print(f"[search] '{q}' +{got} pool={len(pool)}", flush=True)
        time.sleep(6)
    n = 0
    import requests as rq
    for aid, meta in pool.items():
        if a.max and n >= a.max:
            break
        out = RAW / f"{aid}.mp4"
        if out.exists() and out.stat().st_size > 1e6:
            done.add(aid)
            continue
        try:
            info = api.get_work_info(auth, f"https://www.douyin.com/video/{aid}")
            aw = info.get("aweme_detail") or {}
            v = aw.get("video") or {}
            urls = ((v.get("play_addr") or {}).get("url_list")) or []
            if not urls:
                urls = ((v.get("download_addr") or {}).get("url_list")) or []
            if not urls:
                print(f"[no url] {aid}", flush=True)
                continue
            r = rq.get(urls[0], timeout=120, stream=True,
                       headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
                                "Referer": "https://www.douyin.com/"})
            with open(out, "wb") as f:
                for chunk in r.iter_content(1 << 20):
                    f.write(chunk)
            size = out.stat().st_size
            if size < 1e6:
                out.unlink()
                print(f"[tiny] {aid} {size}B", flush=True)
                continue
            meta.update({"file": str(out), "size": size,
                         "crawl_time": datetime.datetime.now().isoformat()})
            with open(META, "a", encoding="utf-8") as f:
                f.write(json.dumps(meta, ensure_ascii=False) + "\n")
            done.add(aid)
            DONE.write_text("\n".join(done))
            n += 1
            print(f"[ok] {aid} {size/1e6:.1f}MB {meta['desc'][:30]}", flush=True)
        except Exception as e:
            print(f"[dl fail] {aid}: {repr(e)[:90]}", flush=True)
        time.sleep(8)
    print(f"[DONE] downloaded={n}", flush=True)

if __name__ == "__main__":
    main()
