# -*- coding: utf-8 -*-
"""OSS 桶检索: 找 cctv/dal_hou 视频备份"""
import os
import sys
os.environ.setdefault("PYTHONPATH", "D:/Tools/py_pkgs/rag_pkgs")
sys.path.insert(0, "D:/Tools/py_pkgs/rag_pkgs")
import oss2

env = dict(l.split("=", 1) for l in open("tools/oss_env.local").read().splitlines()
           if "=" in l and not l.startswith("#"))
ak = env.get("OSS_ACCESS_KEY_ID") or env.get("ACCESS_KEY_ID") or env.get("OSS_AK")
sk = env.get("OSS_ACCESS_KEY_SECRET") or env.get("ACCESS_KEY_SECRET") or env.get("OSS_SK")
ep = env.get("OSS_ENDPOINT", "https://oss-cn-beijing.aliyuncs.com")
print("ak前缀:", (ak or "?")[:6])
auth = oss2.Auth(ak, sk)
bucket = oss2.Bucket(auth, ep, "nba-aws")
hits = 0
for obj in oss2.ObjectIterator(bucket, prefix=""):
    k = obj.key.lower()
    if "cctv" in k or "dal" in k or ("video" in k and k.endswith(".mp4")):
        print(f"{obj.key}  {obj.size/1e6:.0f}MB")
        hits += 1
        if hits > 15:
            break
print("hits:", hits)
