# -*- coding: utf-8 -*-
"""YouTube 英文解说字幕收割 -> processed/yt_commentary/*.md
整场英文转播的自动字幕 = 真实英文解说语料(带时间戳, 与事件标注体系可对齐)。
需要 TUN/代理; 只取字幕不下载视频; json3 解析, 滤 [Music] 等标签。
"""
import sys, re, json, time, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import log, save_md

SEEN_F = pathlib.Path(__file__).parent.parent / "logs" / "yt_seen.txt"
QUERIES = [
    "NBA full game broadcast english commentary",
    "NBA Finals full game",
    "NBA playoff full game broadcast",
    "NBA classic full game commentary",
    "NBA Christmas game full broadcast",
    "NBA Eastern Conference Finals full game",
    "NBA Western Conference Finals full game",
    "MLK day NBA full broadcast",
    "NBA Finals Game 7 full broadcast",
    "NBA play-in tournament full game",
    "NBA opening night full game broadcast",
    "NBA All-Star Game full broadcast",
]
MAX_PER_QUERY = 8
MAX_DOCS = 100
MIN_CAP_LINES = 400  # 少于400行字幕的大概率不是整场解说

def ydl():
    import yt_dlp
    return {"quiet": True, "no_warnings": True}

def search_videos(query, n):
    import yt_dlp
    o = {**ydl(), "extract_flat": True}
    with yt_dlp.YoutubeDL(o) as y:
        r = y.extract_info(f"ytsearch{n}:{query}", download=False)
    return [(e.get("id"), (e.get("title") or "")[:90], e.get("duration") or 0)
            for e in (r or {}).get("entries", []) if e.get("id")]

def cap_url(vid):
    """取英文自动字幕的 json3 URL"""
    import yt_dlp
    o = {**ydl(), "skip_download": True, "writesubtitles": True,
         "writeautomaticsub": True, "subtitleslangs": ["en"]}
    with yt_dlp.YoutubeDL(o) as y:
        info = y.extract_info(f"https://www.youtube.com/watch?v={vid}", download=False)
    autos = info.get("automatic_captions") or {}
    for f in autos.get("en", []):
        if f.get("ext") == "json3":
            return f["url"], info.get("title", ""), info.get("duration", 0)
    return None, info.get("title", ""), info.get("duration", 0)

def fetch_json3(url):
    import yt_dlp
    o = {**ydl()}
    with yt_dlp.YoutubeDL(o) as y:
        data = y.urlopen(url).read().decode("utf-8", "replace")
    return json.loads(data)

def parse_events(d):
    out = []
    for ev in d.get("events", []):
        segs = ev.get("segs") or []
        txt = "".join(s.get("utf8", "") for s in segs).strip()
        if not txt or txt in ("\n", "[Music]", "[Applause]", "[laughter]"):
            continue
        t = ev.get("tStartMs", 0) // 1000
        out.append((t, txt))
    return out

def fmt_t(s):
    return f"{s//3600:02d}:{(s%3600)//60:02d}:{s%60:02d}"

def main():
    seen = set(SEEN_F.read_text(encoding="utf-8").split()) if SEEN_F.exists() else set()
    n_docs = sum(1 for _ in (pathlib.Path(__file__).parent.parent / "processed" / "yt_commentary").glob("*.md")) \
        if (pathlib.Path(__file__).parent.parent / "processed" / "yt_commentary").exists() else 0
    cand = []
    for q in QUERIES:
        for vid, title, dur in search_videos(q, MAX_PER_QUERY):
            if vid in seen or vid in {c[0] for c in cand}:
                continue
            if dur and dur > 5400:  # 只收 90 分钟以上(整场)
                cand.append((vid, title, dur))
    log(f"cand={len(cand)}")
    for vid, title, dur in cand:
        if n_docs >= MAX_DOCS:
            break
        try:
            url, t2, _ = cap_url(vid)
            if not url:
                seen.add(vid)
                continue
            lines = parse_events(fetch_json3(url))
        except Exception as e:
            log(f"[fail] {vid}: {repr(e)[:80]}")
            seen.add(vid)
            time.sleep(2)
            continue
        seen.add(vid)
        if len(lines) < MIN_CAP_LINES:
            log(f"[thin] {vid} {len(lines)} lines")
            continue
        body = [f"# {title}", "", f"- YouTube: https://www.youtube.com/watch?v={vid}",
                f"- 时长: {fmt_t(dur)} | 字幕行: {len(lines)} (英文自动字幕=解说转写)", ""]
        body += [f"[{fmt_t(t)}] {txt}" for t, txt in lines]
        save_md("yt_commentary", f"yt_{vid}",
                {"domain": "D_commentary_en", "source": "YouTube 整场转播英文字幕(自动生成)",
                 "url": f"https://www.youtube.com/watch?v={vid}", "license": "内部研究引用",
                 "title": title[:90]}, "\n".join(body))
        n_docs += 1
        log(f"[ok] {vid} {title[:40]} lines={len(n_docs)}" if False else f"[ok] {vid} lines={len(lines)} total={n_docs}")
        SEEN_F.write_text("\n".join(seen), encoding="utf-8")
        time.sleep(1.5)
    SEEN_F.write_text("\n".join(seen), encoding="utf-8")
    log(f"[DONE] yt_commentary total={n_docs}")

if __name__ == "__main__":
    main()
