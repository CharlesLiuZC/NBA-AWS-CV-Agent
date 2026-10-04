# -*- coding: utf-8 -*-
"""[AutoDL] houdal(火箭vs独行侠) YouTube 采集 wrapper — 复用 yt_asr_server, 队列/产物隔离
OSS: kb/houdal_yt/<id>/ 五件套; manifest: yt_houdal_manifest.jsonl
"""
import sys, pathlib
BASE = pathlib.Path("/root/autodl-tmp/nba_dl")
sys.path.insert(0, str(BASE))
import yt_asr_server as m

m.QUEUE_F = BASE / "yt_queue_houdal.json"
m.DONE_F = BASE / "logs" / "yt_houdal_done.txt"
m.MANIFEST = BASE / "yt_houdal_manifest.jsonl"
m.TMP = BASE / "yt_tmp_houdal"
m.OSS_PRE = "kb/houdal_yt"
m.LOCAL_DONE_F = BASE / "logs" / "yt_houdal_local_done.txt"  # 不存在→空跳过集
m.main()
