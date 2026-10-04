# -*- coding: utf-8 -*-
"""[AutoDL] houdal 抖音对齐 wrapper — 复用 dy_asr_server, 产物隔离
OSS: kb/houdal_dy/<aweme_id>/ 五件套; manifest: douyin_houdal_manifest.jsonl
"""
import sys, pathlib
BASE = pathlib.Path("/root/autodl-tmp/nba_dl")
sys.path.insert(0, str(BASE))
import dy_asr_server as m

m.RAW = BASE / "douyin_raw_houdal"
m.META_F = BASE / "douyin_meta_houdal.jsonl"
m.DONE_F = BASE / "logs" / "douyin_houdal_align_done.txt"
m.MANIFEST = BASE / "douyin_houdal_manifest.jsonl"
m.OSS_PRE = "kb/houdal_dy"
m.main()
