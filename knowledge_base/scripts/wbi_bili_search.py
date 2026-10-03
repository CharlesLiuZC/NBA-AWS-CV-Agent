# -*- coding: utf-8 -*-
"""B站 wbi 签名 + 规模搜索解说视频 -> 弹幕/评论收割
算法: nav 取 img/sub key -> mixin 表置换取 32 位 -> 参数+wts 排序 md5 = w_rid
"""
import sys, json, re, time, pathlib, hashlib, urllib.parse
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import log, save_md
from curl_cffi import requests as cr

MIXIN = [46,47,18,2,53,8,23,32,15,50,10,31,58,3,45,35,27,43,5,49,33,9,42,19,29,28,
         14,39,12,38,41,13,37,48,7,16,24,55,40,61,26,17,0,1,60,51,30,4,22,25,54,
         21,56,59,6,63,57,62,11,36,20,34,44,52]
CACHE = pathlib.Path(__file__).parent.parent / "logs" / "wbi_key.json"
QUERIES = ["火箭 战术 复盘", "独行侠 分析", "申京 策应", "弗拉格 表现",
           "火箭 独行侠 比赛", "独行侠 战术 分析", "杜兰特 火箭", "欧文 独行侠",
           "阿门汤普森 火箭", "火箭 防守 分析"]
PAGES = 3
CAP = 90

class Bili:
    def __init__(self):
        self.s = cr.Session(impersonate="chrome")
        r = self.s.get("https://api.bilibili.com/x/frontend/finger/spi", timeout=15,
                       headers={"Referer": "https://www.bilibili.com/"})
        d = r.json()
        self.hdr = {"Referer": "https://www.bilibili.com/",
                    "Cookie": f"buvid3={d['data']['b_3']}; buvid4={d['data']['b_4']}"}
        self.mixin = self._load_mixin()

    def _load_mixin(self):
        if CACHE.exists():
            c = json.loads(CACHE.read_text())
            if time.time() - c.get("ts", 0) < 86400 * 5:
                return c["mixin"]
        d = self.s.get("https://api.bilibili.com/x/web-interface/nav", timeout=15, headers=self.hdr).json()
        img = d["data"]["wbi_img"]["img_url"]
        sub = d["data"]["wbi_img"]["sub_url"]
        ik = img.rsplit("/", 1)[-1].split(".")[0]
        sk = sub.rsplit("/", 1)[-1].split(".")[0]
        raw = ik + sk
        mixin = "".join(raw[i] for i in MIXIN)[:32]
        CACHE.write_text(json.dumps({"mixin": mixin, "ts": time.time()}))
        log(f"[wbi] mixin={mixin[:12]}...")
        return mixin

    def signed_get(self, path, params):
        params = dict(params)
        params["wts"] = int(time.time())
        params = {k: "".join(ch for ch in str(v) if ch not in "!'()*") for k, v in sorted(params.items())}
        q = urllib.parse.urlencode(params)
        params["w_rid"] = hashlib.md5((q + self.mixin).encode()).hexdigest()
        url = "https://api.bilibili.com" + path if path.startswith("/") else path
        return self.s.get(url, params=params, timeout=15, headers=self.hdr)

def search_videos(b, keyword, pages=PAGES):
    """搜索结果在 SSR HTML 里直接含 BV 号(风控 API 不可用时仍可用)"""
    out = []
    for pg in range(1, pages + 1):
        u = f"https://search.bilibili.com/all?keyword={urllib.parse.quote(keyword)}"
        if pg > 1:
            u += f"&page={pg}"
        try:
            r = b.s.get(u, timeout=20, headers={"Referer": "https://www.bilibili.com/"})
        except Exception:
            break
        if r.status_code != 200:
            break
        bvs = list(dict.fromkeys(re.findall(r'(BV[0-9A-Za-z]{10})', r.text)))
        log(f"  [html] '{keyword[:20]}' p{pg}: {len(bvs)} BV")
        for bvid in bvs:
            out.append({"bvid": bvid, "title": "", "duration": 0, "play": 0,
                        "danmaku": 0, "author": "", "pubdate": 0})
        time.sleep(3)
    return out

def harvest(b, bvid):
    d = b.signed_get("/x/web-interface/view", {"bvid": bvid})
    try:
        d = d.json()
    except Exception:
        return None
    if d.get("code") != 0:
        return None
    data = d["data"]
    aid, stat = data.get("aid"), data.get("stat") or {}
    time.sleep(2)
    comments = []
    for pn in range(1, 4):
        rd = b.signed_get("/x/v2/reply", {"type": 1, "oid": aid, "pn": pn, "ps": 20, "sort": 1})
        try:
            rd = rd.json()
        except Exception:
            break
        reps = (rd.get("data") or {}).get("replies") or []
        if not reps:
            break
        for r0 in reps:
            comments.append({"like": r0.get("like", 0), "msg": r0.get("content", {}).get("message", "")[:400]})
        time.sleep(2)
    return {"title": data.get("title", ""), "desc": data.get("desc", ""),
            "stat": {"view": stat.get("view"), "danmaku": stat.get("danmaku"), "reply": stat.get("reply")},
            "owner": (data.get("owner") or {}).get("name", ""), "duration": data.get("duration"),
            "comments": comments}

def main():
    b = Bili()
    seen_f = pathlib.Path(__file__).parent.parent / "logs" / "bili_search_seen.txt"
    seen = set(seen_f.read_text(encoding="utf-8").split()) if seen_f.exists() else set()
    pool = {}
    for q in QUERIES:
        got = search_videos(b, q)
        log(f"[search] '{q}' -> {len(got)}")
        for it in got:
            if it["bvid"] not in seen:
                pool[it["bvid"]] = it
        time.sleep(2)
    log(f"pool={len(pool)}")
    n = 0
    for bvid, meta in list(pool.items())[:CAP]:
        h = harvest(b, bvid)
        if not h:
            time.sleep(3)
            continue
        seen.add(bvid)
        seen_f.write_text("\n".join(seen), encoding="utf-8")
        import datetime
        pub = datetime.datetime.fromtimestamp(meta["pubdate"]).strftime("%Y-%m-%d") if meta.get("pubdate") else ""
        body = [f"# {h['title']}", "",
                f"- B站: https://www.bilibili.com/video/{bvid} | UP主: {h['owner']} | 发布: {pub} | 时长 {h['duration']}s",
                f"- 播放 {h['stat']['view']} | 弹幕 {h['stat']['danmaku']} | 评论 {h['stat']['reply']}", ""]
        if h["desc"]:
            body += ["## 简介", "", h["desc"], ""]
        if h["comments"]:
            body += [f"## 评论（{len(h['comments'])} 条）", ""]
            body += [f"[赞{c['like']}] {c['msg']}" for c in sorted(h["comments"], key=lambda x: -x["like"])]
        save_md("bili_search_harvest", f"bs_{bvid}",
                {"domain": "D_commentary_zh", "source": "B站 wbi 搜索+收割(25-26 解说)",
                 "url": f"https://www.bilibili.com/video/{bvid}", "license": "内部研究引用",
                 "title": h["title"][:90]}, "\n".join(body))
        n += 1
        log(f"[ok] {n}/{min(CAP,len(pool))} {h['title'][:32]} cm={len(h['comments'])}")
        time.sleep(4)
    log(f"[DONE] bili_search_harvest docs={n}")

if __name__ == "__main__":
    main()
