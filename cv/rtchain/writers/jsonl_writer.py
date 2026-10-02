# -*- coding: utf-8 -*-
"""运行产物写入：tracks.jsonl（frame-record 契约）+ meta.json（run 徽章与指标）。

meta.json 是「run 审计」的一等公民（DATA_CONTRACT §2.2）：
badge / online_first_pass / drop_policy / queue stats 全部落档，
评委可凭它区分 REHEARSAL 与 FINAL_ACCEPTANCE（不可混淆的一等状态）。
"""
from __future__ import annotations

import json
import os
import time

from ..contracts import FrameRecord, RunMeta


class RunWriter:
    def __init__(self, out_dir: str, run_meta: RunMeta):
        self.out_dir = out_dir
        os.makedirs(out_dir, exist_ok=True)
        self.tracks_path = os.path.join(out_dir, "tracks.jsonl")
        self.meta_path = os.path.join(out_dir, "meta.json")
        self._f = open(self.tracks_path, "w", encoding="utf-8")
        self.meta = run_meta
        self.frames_written = 0

    def write(self, rec: FrameRecord) -> None:
        self._f.write(rec.to_json() + "\n")
        self.frames_written += 1
        if self.frames_written % 100 == 0:
            self._f.flush()

    def finalize(self, metrics_summary: dict) -> str:
        self._f.flush()
        self._f.close()
        meta = self.meta.to_dict()
        meta["frames_written"] = self.frames_written
        meta["finished_at"] = time.time()
        meta["metrics"] = metrics_summary
        with open(self.meta_path, "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False, indent=2)
        return self.meta_path
