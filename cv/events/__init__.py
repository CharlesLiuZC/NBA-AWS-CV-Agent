# -*- coding: utf-8 -*-
"""events — L4 事件层（四源冗余投票器，docs/TECH_STACK.md §4）。

数据流：tracks（rtchain 帧记录）+ 视频/音轨 → 证据源 → EventFusionVoter →
DATA_CONTRACT §6 events[]（conf<0.6 只叠加不解说）。

证据源（三选二起判）：
- PoseShotDetector：kpts17 几何（手腕过肩+头上 + 起跳/伸展时序）
- ScoreboardOCR：底部 ESPN 比分条（本工作区实测定位）→ 比分差分 → make/miss 硬证据
- AudioKeywordSource：faster-whisper 词检（"三分/for three"±1.5s 窗口；initial_prompt 注球员名）
- 物理规则/球：P2（ball mAP≈0.18 最弱一环，事件设计球无关）
"""
