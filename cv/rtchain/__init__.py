# -*- coding: utf-8 -*-
"""rtchain — L1 感知层实时链（NBA×AWS「深度赛场」黑客松第一阶段）。

实现 docs/PRD.md §5 的实时链不变量：
- NFR-1 播放与分析解耦（生产者/消费者双线程）
- NFR-2 有界队列丢旧帧（直播路径；holdout 回放走 block 背压）
- NFR-3 转场强制 track reset（track 只在 segment 命名空间内有效）
- NFR-5 状态超龄 stale 不展示（state_age_ms / stale）

输出契约：docs/DATA_CONTRACT.md（frame-record JSONL，兼容既有
`_annot/work/tracks.jsonl` 格式并扩展 seg_id / wall_ms / state_age_ms / cut）。
"""

__version__ = "0.1.0"
SCHEMA_VERSION = "0.1"
