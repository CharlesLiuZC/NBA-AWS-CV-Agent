# -*- coding: utf-8 -*-
"""B站中文解说视频 弹幕+评论 收割 -> processed/bili_danmaku/*.md
匿名指纹方案: GET /x/frontend/finger/spi 领 buvid3/buvid4 -> 带 Cookie 调 API (实测过 412)。
输入: tools/video_indexes/idx1/videos.json 的 Bilibili 条目。
"""
import sys, json, re, time, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import ROOT, log, save_md
from curl_cffi import requests as cr

IDX = ROOT.parent / "tools" / "video_indexes" / "idx1" / "videos.json"
SEEN_F = pathlib.Path(__file__).parent.parent / "logs" / "bili_harvest_seen.txt"

def new_session():
    s = cr.Session(impersonate="chrome")
    r = s.get("https://api.bilibili.com/x/frontend/finger/spi", timeout=15,
              headers={"Referer": "https://www.bilibili.com/"})
    d = r.json()
    b3 = (d.get("data") or {}).get("b_3", "")
    b4 = (d.get("data") or {}).get("b_4", "")
    hdr = {"Referer": "https://www.bilibili.com/", "Cookie": f"buvid3={b3}; buvid4={b4}"}
    return s, hdr

def api_json(s, hdr, url):
    for i in range(3):
        try:
            r = s.get(url, timeout=15, headers=hdr)
            if r.status_code == 200:
                return r.json()
            if r.status_code == 412:
                log(f"  [412] {url[:60]}")
                time.sleep(3)
        except Exception:
            time.sleep(2)
    return {}

def parse_danmaku(content):
    """list.so 返回 XML: <d p="stime,mode,size,color,pool,uid,dmid">text</d>"""
    out = []
    try:
        txt = content.decode("utf-8", "replace")
    except Exception:
        return out
    for m in re.finditer(r'<d p="([\d.,]+)"[^>]*>(.*?)</d>', txt):
        p = m.group(1).split(",")
        text = re.sub(r"<[^>]+>", "", m.group(2)).strip()
        if text:
            t = float(p[0]) if p else 0
            out.append((int(t // 60), text))
    return out

def main():
    vids = [v for v in json.loads(IDX.read_text(encoding="utf-8-sig")) if v.get("platform") == "Bilibili"]
    seen = set(SEEN_F.read_text(encoding="utf-8").split()) if SEEN_F.exists() else set()
    s, hdr = new_session()
    n = 0
    for v in vids:
        url = v.get("url", "")
        bvid = re.search(r"(BV[\w]+)", url)
        if not bvid or bvid.group(1) in seen:
            continue
        bvid = bvid.group(1)
        d = api_json(s, hdr, f"https://api.bilibili.com/x/web-interface/view?bvid={bvid}")
        if d.get("code") != 0:
            log(f"[view fail] {bvid}")
            continue
        data = d["data"]
        aid, title, desc = data.get("aid"), data.get("title", ""), data.get("desc", "")
        stat = data.get("stat") or {}
        cids = [(p.get("cid"), p.get("part", "")) for p in (data.get("pages") or [])]
        time.sleep(1)
        # 弹幕(每个分P)
        dan = []
        for cid, part in cids[:3]:
            for att in range(3):
                try:
                    r = s.get(f"https://api.bilibili.com/x/v1/dm/list.so?oid={cid}", timeout=15, headers=hdr)
                    if r.status_code == 200 and b"<d p=" in r.content:
                        for minute, text in parse_danmaku(r.content):
                            dan.append((minute, text))
                        break
                    if b"412" in r.content[:3000]:  # 风控错误页: 换新指纹会话
                        s, hdr = new_session()
                        time.sleep(4)
                except Exception:
                    time.sleep(3)
        # 评论(前10页, 按热度)
        comments = []
        for pn in range(1, 11):
            rd = api_json(s, hdr, f"https://api.bilibili.com/x/v2/reply?type=1&oid={aid}&pn={pn}&ps=20&sort=1")
            reps = (rd.get("data") or {}).get("replies") or []
            if not reps:
                break
            for r0 in reps:
                comments.append({"like": r0.get("like", 0),
                                 "msg": r0.get("content", {}).get("message", "")[:500]})
                for rr in (r0.get("replies") or [])[:3]:
                    comments.append({"like": rr.get("like", 0),
                                     "msg": rr.get("content", {}).get("message", "")[:300]})
            time.sleep(1)
        body = [f"# {title}", "",
                f"- B站: {url} | UP主: {(data.get('owner') or {}).get('name', '')}",
                f"- 播放 {stat.get('view')} | 弹幕 {stat.get('danmaku')} | 评论 {stat.get('reply')} | 时长 {data.get('duration')}s", ""]
        if desc:
            body += ["## 简介", "", desc, ""]
        if dan:
            body += [f"## 弹幕时间线（{len(dan)} 条, 分钟:文本）", ""]
            for minute, text in sorted(dan):
                body.append(f"[{minute:02d}:00] {text}")
            body.append("")
        if comments:
            body += [f"## 高赞评论（{len(comments)} 条, 按 liked 排）", ""]
            for c in sorted(comments, key=lambda x: -x["like"]):
                body.append(f"[赞{c['like']}] {c['msg']}")
        save_md("bili_danmaku", f"bili_{bvid}",
                {"domain": "D_commentary_zh", "source": "Bilibili 弹幕+评论(25-26 解说视频)",
                 "url": url, "license": "内部研究引用", "title": title[:90]}, "\n".join(body))
        seen.add(bvid)
        SEEN_F.write_text("\n".join(seen), encoding="utf-8")
        n += 1
        log(f"[ok] {title[:36]} danmaku={len(dan)} comments={len(comments)}")
        time.sleep(6)
    log(f"[DONE] bili_danmaku docs={n}")

if __name__ == "__main__":
    main()
