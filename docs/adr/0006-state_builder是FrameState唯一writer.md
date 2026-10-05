# state_builder 是 FrameState 的唯一 writer，人工标定作为"观测源"接入

现状：`world_model/` 只被 `tests/test_world_model.py` 引用，`tools/make_demo.py → cv/scripts/run_pipeline.py → cv/render/overlay.py` 完全不经过 WorldState——即"唯一事实源"目前是个没人消费的旁支。纵向切片必须把它接上，但要定拓扑。决定：**标定产物的定位是"人工观测记录"（与 perception 源同级），不是成品状态**；`state_builder.py` 增加一个 manual 输入源，仍由它合成唯一一份 FrameState，每个来自标定的字段带 `source=manual_gold` 以便上屏可回指；demo/渲染链改为读这份产物。

**备选方案**：
- 标定工具直接吐完整 FrameState JSONL（gold 一份、现场一份），builder 不参与——今天就能接上、工时最省，但同一对象出现两个生产者，正是缺口合同 §10 禁止的"旁路"，且日后每加一个字段要改两处。
- 双入口并存、约定 10/9 冻结日前再统一——两边都不阻塞，但"接口唯一 = WorldState JSON"变成两套入口并存，双入口就是事实上的双事实源。
- gold 直接按拟议 WorldState 2.0（SHA `AE323B…`）写并同步升 builder——引用键/单位/四态一次清零，但 v2 仍是 PROPOSED 未进生产，这就是被 ADR-0001 排除的横向地基路线。

**后果**：① 现场标定工具（ADR-0005）的产物也必须是"人工观测记录"格式，而非成品状态——工具因此更简单，且与周期内链路同构；② 改 builder 约 1–2 小时，是纵向切片的第一笔必付工时；③ 单 writer 意味着 builder 的字段缺省纪律（CV 未接= null）必须同时覆盖人工源，人工填不上的字段不得默认兜底；④ demo 链一旦改读 WorldState，`overlay.py` 再想直接吃 `tracks.jsonl` 就是破约。
