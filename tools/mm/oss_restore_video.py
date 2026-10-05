# -*- coding: utf-8 -*-
"""从 OSS 恢复锁定场视频到 meta.json 原路径"""
import os
import sys
os.environ.setdefault("PYTHONPATH", "D:/Tools/py_pkgs/rag_pkgs")
sys.path.insert(0, "D:/Tools/py_pkgs/rag_pkgs")
import oss2

env = dict(l.split("=", 1) for l in open("tools/oss_env.local").read().splitlines()
           if "=" in l and not l.startswith("#"))
ak = env.get("OSS_ACCESS_KEY_ID") or env.get("ACCESS_KEY_ID") or env.get("OSS_AK")
sk = env.get("OSS_ACCESS_KEY_SECRET") or env.get("ACCESS_KEY_SECRET") or env.get("OSS_SK")
bucket = oss2.Bucket(oss2.Auth(ak, sk), "https://oss-cn-beijing.aliyuncs.com", "nba-aws")
dst = "videos/NBA常规赛_独行侠vs火箭中文解说全场回放_1080P.mp4"
key = "kb/gameday_1010/houdal_20260104_cctv_full_1080p.mp4"
print("下载", key, "→", dst)
bucket.get_object_to_file(key, dst, progress_callback=lambda n, t: print(f"\r{n/1e6:.0f}/{t/1e6:.0f}MB", end="") if n % 500e6 < 1e6 else None)
print("\n完成:", os.path.getsize(dst) / 1e6, "MB")
