# -*- coding: utf-8 -*-
"""playurl 诊断: 无签名 vs wbi签名, qn 80/112, 看 code/dash/quality 真实返回"""
import sys, json, time, hashlib, urllib.parse, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from bili_up_pipeline import mk_session, MIXIN, MIXIN_CACHE

BV = sys.argv[1] if len(sys.argv) > 1 else "BV1abqtBoEtR"

s, hdr = mk_session()
# 1) view 拿 cid
j = s.get("https://api.bilibili.com/x/web-interface/view", params={"bvid": BV}, timeout=20, headers=hdr).json()
d = j.get("data") or {}
cid = (d.get("pages") or [{}])[0].get("cid")
print(f"view: code={j.get('code')} cid={cid} dur={d.get('duration')} title={d.get('title','')[:30]}")
time.sleep(3)
# mixin
c = json.loads(MIXIN_CACHE.read_text())
mixin = c["mixin"]

def signed_params(params):
    p = dict(params)
    p["wts"] = int(time.time())
    p = {k: "".join(ch for ch in str(v) if ch not in "!'()*") for k, v in sorted(p.items())}
    q = urllib.parse.urlencode(p)
    p["w_rid"] = hashlib.md5((q + mixin).encode()).hexdigest()
    return p

for tag, signed, qn in [("raw q112", False, 112), ("wbi q112", True, 112), ("wbi q80", True, 80)]:
    params = {"bvid": BV, "cid": cid, "qn": qn, "fnval": 16, "fnver": 0}
    if signed:
        params = signed_params(params)
    r = s.get("https://api.bilibili.com/x/player/wbi/playurl", params=params, timeout=20, headers=hdr)
    body = r.text
    try:
        j2 = r.json()
        dash = (j2.get("data") or {}).get("dash")
        qs = [v.get("id") for v in (dash or {}).get("video", [])][:6]
        print(f"{tag}: status={r.status_code} code={j2.get('code')} msg={str(j2.get('message'))[:30]} "
              f"dash={'Y' if dash else 'N'} qualities={qs} len={len(body)}")
    except Exception:
        print(f"{tag}: status={r.status_code} NON-JSON head={body[:120]!r}")
    time.sleep(5)
