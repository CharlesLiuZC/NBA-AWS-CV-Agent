# -*- coding: utf-8 -*-
"""OSS 上传工具(比赛日资产): 读 tools/oss_env.local, 分片上传大文件。"""
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import log

def get_bucket():
    import oss2
    env_f = pathlib.Path(r"D:\Desktop\NBA AWS\tools\oss_env.local")
    env = dict(l.split("=", 1) for l in env_f.read_text(encoding="utf-8").splitlines() if "=" in l)
    auth = oss2.Auth(env["OSS_AK"].strip(), env["OSS_SK"].strip())
    return oss2.Bucket(auth, env["OSS_ENDPOINT"].strip(), env["OSS_BUCKET"].strip())

def upload(local, key, bucket=None):
    import oss2
    b = bucket or get_bucket()
    local = pathlib.Path(local)
    log(f"[oss] {local.name} ({local.stat().st_size/1e6:.0f}MB) -> {key}")
    r = b.put_object_from_file(key, str(local))
    log(f"[oss] status={r.status}")
    return r.status == 200

if __name__ == "__main__":
    cctv = pathlib.Path(r"D:\Desktop\NBA AWS\videos\NBA常规赛_独行侠vs火箭中文解说全场回放_1080P.mp4")
    if cctv.exists():
        upload(cctv, "kb/gameday_1010/houdal_20260104_cctv_full_1080p.mp4")
