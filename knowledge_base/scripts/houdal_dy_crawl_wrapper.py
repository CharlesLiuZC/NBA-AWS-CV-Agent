# -*- coding: utf-8 -*-
"""[AutoDL] houdal(火箭vs独行侠) 抖音采集 wrapper — 复用 dy_tactics_crawl, 产物隔离"""
import sys, pathlib
BASE = pathlib.Path("/root/autodl-tmp/nba_dl")
sys.path.insert(0, str(BASE))
import dy_tactics_crawl as m

m.QUERIES = ["火箭 独行侠", "火箭vs独行侠", "独行侠 战术", "火箭 战术分析",
             "杜兰特 火箭", "弗拉格 独行侠"]
m.RAW = BASE / "douyin_raw_houdal"
m.META = BASE / "douyin_meta_houdal.jsonl"
m.DONE = BASE / "logs" / "douyin_houdal_done.txt"
m.main()
