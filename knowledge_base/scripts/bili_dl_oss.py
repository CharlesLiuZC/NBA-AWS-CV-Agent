# -*- coding: utf-8 -*-
"""B站 1080P 下载→OSS→清理 (SESSDATA 登录态, DASH 双流+ffmpeg 合流)
源: bili_search_harvest 的 houdal 专搜结果, 按标题相关度排序(双队名>单队>全场/回放)。
"""
import sys, re, json, time, pathlib, subprocess, shutil
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import ROOT, log, save_md
from oss_upload import get_bucket

TMP = pathlib.Path(r"D:\Desktop\NBA AWS\videos\houdal_tmp")
HARVEST = ROOT / "processed" / "bili_search_harvest"
COOKIE_F = pathlib.Path(r"D:\Desktop\NBA AWS\tools\bili_cookie.txt")
DONE_F = ROOT / "logs" / "bili_oss_done.txt"
MIN_FREE_GB = 1.5

def hdr():
    cookie = COOKIE_F.read_text(encoding="utf-8").strip()
    return {"Referer": "https://www.bilibili.com/", "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126.0",
            "Cookie": cookie}

def free_gb():
    return shutil.disk_usage(str(TMP)).free / 1e9

def is_nba(t):
    t = t[:600]
    return ("独行侠" in t or "小牛" in t or ("火箭" in t and any(k in t for k in ("NBA", "篮球", "全场", "回放", "比赛", "常规赛"))))

def rank(path):
    t = path.stem.lower() + path.read_text(encoding="utf-8")[:400].lower()
    s = 0
    if "火箭" in t and ("独行侠" in t or "小牛" in t):
        s += 10
    if "全场" in t or "回放" in t:
        s += 5
    if "解说" in t:
        s += 3
    if "2025-26" in t or "25-26" in t or "2026" in t:
        s += 3
    return s

def dl_m4s(s, url, out, referer):
    for att in range(3):
        try:
            with s.get(url, timeout=60, stream=True, headers={**hdr(), "Referer": referer}) as r:
                r.raise_for_status()
                with open(out, "wb") as f:
                    for chunk in r.iter_content(1 << 20):
                        f.write(chunk)
            return True
        except Exception as e:
            log(f"  [m4s retry {att}] {repr(e)[:70]}")
            time.sleep(5)
    return False

def main():
    TMP.mkdir(parents=True, exist_ok=True)
    done = set(DONE_F.read_text(encoding="utf-8").split()) if DONE_F.exists() else set()
    bucket = get_bucket()
    from curl_cffi import requests as cr
    S = cr.Session(impersonate="chrome")
    H = hdr()  # 用户 SESSDATA 会话, 全程复用
    bvids = []
    for p in sorted(HARVEST.glob("bs_*.md"), key=rank, reverse=True):
        m = re.search(r"bs_(BV[\w]+)\.md", p.name)
        if m and m.group(1) not in done and is_nba(p.read_text(encoding="utf-8")):
            bvids.append((m.group(1), rank(p)))
    log(f"queue={len(bvids)}")
    n = 0
    for bvid, rk in bvids:
        if free_gb() < MIN_FREE_GB:
            log("[DISK GUARD] stop")
            break
        d = S.get(f"https://api.bilibili.com/x/web-interface/view?bvid={bvid}", timeout=15, headers=H).json()
        data = d.get("data") or {}
        title = data.get("title", "")
        cid = (data.get("pages") or [{}])[0].get("cid")
        if not cid:
            continue
        rj = None
        for att in range(4):
            rr = S.get("https://api.bilibili.com/x/player/wbi/playurl",
                       params={"bvid": bvid, "cid": cid, "qn": 112, "fnval": 16, "fnver": 0},
                       timeout=15, headers={**H, "Referer": "https://www.bilibili.com/"})
            if rr.status_code == 200 and rr.text[:1] in "{[":
                rj = rr.json()
                if (rj.get("data") or {}).get("dash"):
                    break
            log(f"  [retry {att}] status={rr.status_code} cooldown 45s")
            time.sleep(45)
        if not rj:
            log(f"[playurl fail] {bvid}")
            time.sleep(30)
            continue
        dash = ((rj.get("data") or {}).get("dash") or {})
        v = (dash.get("video") or [{}])[0]
        a = (dash.get("audio") or [{}])[0]
        vurl, aurl = v.get("baseUrl"), a.get("baseUrl")
        if not vurl or not aurl:
            log(f"[no dash] {bvid}")
            continue
        q = v.get("id")
        log(f"[dl] {bvid} q={q} {title[:36]}")
        vf, af = TMP / f"{bvid}_v.m4s", TMP / f"{bvid}_a.m4s"
        ok_v = dl_m4s(S, vurl, vf, f"https://www.bilibili.com/video/{bvid}")
        ok_a = dl_m4s(S, aurl, af, f"https://www.bilibili.com/video/{bvid}") if ok_v else False
        if not (ok_v and ok_a):
            vf.unlink(missing_ok=True); af.unlink(missing_ok=True)
            time.sleep(5)
            continue
        out = TMP / f"{bvid}.mp4"
        r2 = subprocess.run(["ffmpeg", "-y", "-i", str(vf), "-i", str(af), "-c", "copy",
                             "-movflags", "+faststart", str(out)], capture_output=True)
        vf.unlink(missing_ok=True); af.unlink(missing_ok=True)
        if r2.returncode != 0 or not out.exists():
            log(f"[merge fail] {bvid}")
            continue
        key = f"kb/gameday_1010/bili_{bvid}_q{q}.mp4"
        ru = bucket.put_object_from_file(key, str(out))
        log(f"[oss] {bvid} q={q} status={ru.status} ({out.stat().st_size/1e6:.0f}MB)")
        out.unlink(missing_ok=True)
        if ru.status == 200:
            done.add(bvid)
            DONE_F.write_text("\n".join(done), encoding="utf-8")
            n += 1
        time.sleep(15)
    log(f"[DONE] bili uploaded={n}")

if __name__ == "__main__":
    main()
