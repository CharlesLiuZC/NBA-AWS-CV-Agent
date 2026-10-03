# -*- coding: utf-8 -*-
"""B站 UP 主合集/系列枚举 (A阶段) -> processed/bili_catalog/up_<mid>.json
登录会话(SESSDATA 全量 cookie) + wbi 签名; 全程单一会话不轮换指纹; 45s 冷却×4 退避。
用法: python bili_up_enum.py [mid ...]   # 缺省跑全部 5 个 UP
"""
import sys, json, time, pathlib, datetime
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import PROC, log

COOKIE_F = pathlib.Path(r"D:\Desktop\NBA AWS\tools\bili_cookie.txt")
MIXIN = [46,47,18,2,53,8,23,32,15,50,10,31,58,3,45,35,27,43,5,49,33,9,42,19,29,28,
         14,39,12,38,41,13,37,48,7,16,24,55,40,61,26,17,0,1,60,51,30,4,22,25,54,
         21,56,59,6,63,57,62,11,36,20,34,44,52]
MIXIN_CACHE = pathlib.Path(__file__).parent.parent / "logs" / "wbi_key.json"
UPS = [
    {"mid": 1415488341, "season_id": 7033489, "tag": "UP1"},
    {"mid": 392357209, "series_id": 1186701, "tag": "UP2"},
    {"mid": 509912170, "season_id": 55379, "tag": "UP3"},
    {"mid": 1842058887, "all": True, "tag": "UP4-训练科学"},
    {"mid": 2028475527, "season_id": 8575587, "tag": "UP5"},
]
OUT_D = PROC / "bili_catalog"

def parse_len(s):
    """arc/search 的 length='MM:SS'/'HH:MM:SS' -> 秒"""
    try:
        p = [int(x) for x in str(s).split(":")]
        return p[-1] + p[-2] * 60 + (p[-3] * 3600 if len(p) > 2 else 0)
    except Exception:
        return 0

class BiliUp:
    def __init__(self):
        from curl_cffi import requests as cr
        self.s = cr.Session(impersonate="chrome")
        cookie = COOKIE_F.read_text(encoding="utf-8").strip()
        self.hdr = {"Referer": "https://space.bilibili.com/",
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126.0 Safari/537.36",
                    "Cookie": cookie}
        self.mixin = self._load_mixin()

    def _load_mixin(self):
        if MIXIN_CACHE.exists():
            c = json.loads(MIXIN_CACHE.read_text())
            if time.time() - c.get("ts", 0) < 86400 * 5:
                return c["mixin"]
        import hashlib, urllib.parse
        d = self.s.get("https://api.bilibili.com/x/web-interface/nav", timeout=15, headers=self.hdr).json()
        ik = d["data"]["wbi_img"]["img_url"].rsplit("/", 1)[-1].split(".")[0]
        sk = d["data"]["wbi_img"]["sub_url"].rsplit("/", 1)[-1].split(".")[0]
        raw = ik + sk
        mixin = "".join(raw[i] for i in MIXIN)[:32]
        MIXIN_CACHE.write_text(json.dumps({"mixin": mixin, "ts": time.time()}))
        log(f"[wbi] mixin refreshed {mixin[:10]}...")
        return mixin

    def signed_get(self, path, params):
        import hashlib, urllib.parse
        params = dict(params)
        params["wts"] = int(time.time())
        params = {k: "".join(ch for ch in str(v) if ch not in "!'()*") for k, v in sorted(params.items())}
        q = urllib.parse.urlencode(params)
        params["w_rid"] = hashlib.md5((q + self.mixin).encode()).hexdigest()
        return self.s.get("https://api.bilibili.com" + path, params=params, timeout=20, headers=self.hdr)

    def get(self, path, params, tries=4):
        for att in range(tries):
            try:
                r = self.signed_get(path, params)
                j = r.json()
            except Exception as e:
                log(f"  [net] {repr(e)[:60]} cooldown 45s")
                time.sleep(45)
                continue
            if j.get("code") == 0:
                time.sleep(3)
                return j
            log(f"  [risk] {path} code={j.get('code')} msg={str(j.get('message'))[:40]} cooldown 45s ({att+1}/{tries})")
            time.sleep(45)
        return None

def paginate(b, path, base_params, list_keys, cap_pages=60):
    """通用翻页: 返回条目列表; list_keys 依次尝试取列表字段"""
    out, pn = [], 1
    while pn <= cap_pages:
        j = b.get(path, {**base_params, "page_num": pn, "page_size": 100})
        if not j:
            break
        d = j.get("data") or {}
        items = None
        for k in list_keys:
            v = d
            for kk in k.split("."):
                v = (v or {}).get(kk)
            if v:
                items = v
                break
        if not items:
            break
        out.extend(items)
        total = ((d.get("page") or {}).get("total")) or len(out)
        log(f"    page{pn}: +{len(items)} total={total}")
        if len(out) >= total or len(items) < 100:
            break
        pn += 1
    return out

def norm_video(a, coll):
    o = a.get("owner") or {}
    st = a.get("stat") or {}
    return {"bvid": a.get("bvid"), "title": a.get("title", ""), "duration": a.get("duration", 0),
            "pubdate": a.get("pubdate") or a.get("created") or 0, "play": st.get("view") or a.get("play", 0),
            "danmaku": st.get("danmaku") or a.get("video_review", 0), "cid": a.get("cid"),
            "up_name": o.get("name", ""), "collection": coll}

def enum_up(b, up):
    mid, vids = up["mid"], {}
    seasons_meta = []
    if up.get("all") or up.get("season_id"):
        j = b.get("/x/polymer/web-space/seasons_list", {"mid": mid, "page_num": 1, "page_size": 20})
        for it in (j or {}).get("data", {}).get("items") or []:
            m = it.get("meta") or {}
            seasons_meta.append({"season_id": m.get("season_id"), "name": m.get("name"),
                                 "total": m.get("total"), "desc": (m.get("description") or "")[:120]})
    # 指定合集
    if up.get("season_id"):
        log(f"  [season {up['season_id']}]")
        items = paginate(b, "/x/polymer/web-space/seasons_archives_list",
                         {"mid": mid, "season_id": up["season_id"]}, ["archives"])
        for a in items:
            v = norm_video(a, f"season_{up['season_id']}")
            if v["bvid"]:
                vids[v["bvid"]] = v
    # 全部合集 (UP4)
    if up.get("all"):
        for sm in seasons_meta:
            log(f"  [all-season {sm['season_id']}] {sm['name']}")
            items = paginate(b, "/x/polymer/web-space/seasons_archives_list",
                             {"mid": mid, "season_id": sm["season_id"]}, ["archives"])
            for a in items:
                v = norm_video(a, f"season_{sm['season_id']}")
                if v["bvid"] and v["bvid"] not in vids:
                    vids[v["bvid"]] = v
        # 投稿全量兜底 (合集之外的散稿)
        items = paginate(b, "/x/space/wbi/arc/search",
                         {"mid": mid, "ps": 50, "tid": 0, "pn": 1, "keyword": "", "order": "pubdate"},
                         ["list.vlist"], cap_pages=40)
        for a in items:
            v = norm_video(a, "uploads")
            v["duration"] = parse_len(a.get("length"))
            if v["bvid"] and v["bvid"] not in vids:
                vids[v["bvid"]] = v
    # 系列
    if up.get("series_id"):
        log(f"  [series {up['series_id']}]")
        items = paginate(b, "/x/series/archives",
                         {"mid": mid, "series_id": up["series_id"]}, ["archives"])
        for a in items:
            v = norm_video(a, f"series_{up['series_id']}")
            if v["bvid"] and v["bvid"] not in vids:
                vids[v["bvid"]] = v
    name = next((v["up_name"] for v in vids.values() if v["up_name"]), f"mid_{mid}")
    data = {"mid": mid, "tag": up["tag"], "up_name": name, "enum_time": datetime.datetime.now().isoformat(),
            "seasons": seasons_meta, "video_count": len(vids), "videos": list(vids.values())}
    OUT_D.mkdir(parents=True, exist_ok=True)
    p = OUT_D / f"up_{mid}.json"
    p.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"[saved] {p.name} videos={len(vids)} seasons={len(seasons_meta)}")
    return data

def main():
    mids = {int(a) for a in sys.argv[1:] if a.isdigit()}
    b = BiliUp()
    results = []
    for up in UPS:
        if mids and up["mid"] not in mids:
            continue
        log(f"[UP {up['tag']}] mid={up['mid']}")
        try:
            results.append(enum_up(b, up))
        except Exception as e:
            log(f"[FAIL] mid={up['mid']}: {repr(e)[:120]}")
        time.sleep(4)
    lines = ["# B站战术 UP 主合集枚举目录", "",
             f"- 枚举时间: {datetime.datetime.now().isoformat()}", "",
             "| UP | mid | 视频数 | 合集数 | 备注 |", "|---|---|---|---|---|"]
    for r in results:
        lines.append(f"| {r['tag']} {r['up_name']} | {r['mid']} | {r['video_count']} | "
                     f"{len(r['seasons'])} | {', '.join(sm['name'] for sm in r['seasons'][:3])} |")
    lines += ["", "明细见 up_<mid>.json (videos[] 含 bvid/标题/时长/所属合集)。"]
    (OUT_D / "UP_HARVEST_CATALOG.md").write_text("\n".join(lines), encoding="utf-8")
    log(f"[DONE] ups={len(results)} total_videos={sum(r['video_count'] for r in results)}")

if __name__ == "__main__":
    main()
