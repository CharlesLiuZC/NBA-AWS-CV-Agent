# -*- coding: utf-8 -*-
"""用户索引包收割: 25-26 中文解说视频
1) idx1 YouTube -> 中文自动字幕 = 解说词文本 (processed/yt_commentary_zh/)
2) idx1 Bilibili -> 页面元数据(标题/简介/播放/弹幕数) (processed/bili_catalog/)
3) idx2 1231场官方元数据 -> kg/game_id_map.csv (ESPN date+teams <-> NBA official gameId)
"""
import sys, json, csv, time, pathlib, re
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import ROOT, log, save_md

IDX = ROOT.parent / "tools" / "video_indexes"

def yt_captions(url):
    import yt_dlp
    o = {"quiet": True, "no_warnings": True, "skip_download": True,
         "writeautomaticsub": True, "subtitleslangs": ["zh-Hans", "zh", "zh-CN"]}
    with yt_dlp.YoutubeDL(o) as y:
        info = y.extract_info(url, download=False)
    autos = info.get("automatic_captions") or {}
    manual = info.get("subtitles") or {}
    for lang in ("zh-Hans", "zh", "zh-CN", "zh-TW", "zh-Hant"):
        for src in (manual, autos):
            for f in src.get(lang, []):
                if f.get("ext") == "json3":
                    data = json.loads(y.urlopen(f["url"]).read().decode("utf-8", "replace"))
                    lines = []
                    for ev in data.get("events", []):
                        segs = ev.get("segs") or []
                        txt = "".join(s.get("utf8", "") for s in segs).strip()
                        if txt and txt not in ("[音乐]", "[Music]", "[掌声]"):
                            t = ev.get("tStartMs", 0) // 1000
                            lines.append(f"[{t//3600:02d}:{(t%3600)//60:02d}:{t%60:02d}] {txt}")
                    return lines, info.get("title", "")
    return [], info.get("title", "")

def bili_meta(url):
    from curl_cffi import requests as cr
    r = cr.get(url, impersonate="chrome", timeout=20, headers={"Referer": "https://www.bilibili.com/"})
    if r.status_code != 200:
        return None
    m = re.search(r'window\.__INITIAL_STATE__\s*=\s*(\{.+?\});\(function', r.text, re.S)
    if not m:
        return None
    try:
        vd = (json.loads(m.group(1)).get("videoData") or {})
    except Exception:
        return None
    return {"title": vd.get("title", ""), "desc": vd.get("desc", ""),
            "view": (vd.get("stat") or {}).get("view"), "danmaku": (vd.get("stat") or {}).get("danmaku"),
            "reply": (vd.get("stat") or {}).get("reply"), "published": time.strftime("%Y-%m-%d", time.localtime(vd.get("pubdate", 0))),
            "owner": (vd.get("owner") or {}).get("name", ""), "duration": vd.get("duration")}

def game_id_map():
    n = 0
    rows = []
    for f in (IDX / "idx2" / "by-date").rglob("*.json"):
        try:
            g = json.loads(f.read_text(encoding="utf-8-sig"))
        except Exception:
            continue
        d = (g.get("dateEst") or "")[:10]
        a, h = (g.get("away") or {}).get("tricode"), (g.get("home") or {}).get("tricode")
        if d and a and h:
            rows.append({"date": d, "away": a, "home": h,
                         "gameId": g.get("gameId", ""), "score": f"{(g.get('away') or {}).get('score','')}-{(g.get('home') or {}).get('score','')}"})
            n += 1
    out = ROOT / "kg" / "game_id_map.csv"
    with out.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["date", "away", "home", "gameId", "score"])
        w.writeheader()
        w.writerows(rows)
    log(f"[map] games={n} -> {out.name}")

def main():
    vids = json.loads((IDX / "idx1" / "videos.json").read_text(encoding="utf-8-sig"))
    n_yt = n_bili = 0
    for v in vids:
        url, plat = v.get("url", ""), v.get("platform", "")
        title = v.get("title", "")
        if plat == "YouTube" and "youtu" in url:
            try:
                lines, t2 = yt_captions(url)
            except Exception as e:
                log(f"[yt fail] {url[:50]}: {repr(e)[:70]}")
                continue
            if len(lines) < 30:
                log(f"[yt thin] {title[:30]} {len(lines)}")
                continue
            body = [f"# {t2 or title}", "", f"- 平台: YouTube | 25-26赛季中文解说 | {url}", ""]
            body += lines
            save_md("yt_commentary_zh", f"ytcn_{abs(hash(url))%10**10}",
                    {"domain": "D_commentary_zh", "source": "YouTube 25-26 中文解说(自动字幕)",
                     "url": url, "license": "内部研究引用", "title": (t2 or title)[:90]}, "\n".join(body))
            n_yt += 1
            log(f"[yt ok] {title[:36]} lines={len(lines)}")
            time.sleep(1)
        elif plat == "Bilibili" and "bilibili.com" in url:
            meta = bili_meta(url)
            time.sleep(1)
            if not meta:
                log(f"[bili fail] {url[:50]}")
                continue
            body = (f"# {meta['title']}\n\n"
                    f"- 平台: Bilibili | UP主: {meta['owner']} | 发布: {meta['published']}\n"
                    f"- 播放 {meta['view']} | 弹幕 {meta['danmaku']} | 评论 {meta['reply']} | 时长 {meta['duration']}s\n"
                    f"- 链接: {url}\n\n## 简介\n\n{meta['desc']}\n\n"
                    f"> 注: 25-26赛季中文解说/分析视频目录条目; 弹幕与评论文本需B站直连出口后补抓(API 412 海外风控)。")
            save_md("bili_catalog", f"bili_{abs(hash(url))%10**10}",
                    {"domain": "D_commentary_zh", "source": "Bilibili 25-26 解说视频目录(元数据)",
                     "url": url, "license": "内部研究引用", "title": meta["title"][:90]}, body)
            n_bili += 1
            log(f"[bili ok] {meta['title'][:36]}")
    game_id_map()
    log(f"[DONE] yt={n_yt} bili={n_bili}")

if __name__ == "__main__":
    main()
