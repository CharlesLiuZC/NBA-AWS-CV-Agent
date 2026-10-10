# A2 no-bypass 隔离负例 fixtures

这些 fixture 永久保留，只复刻 `CONSUMERS` 的最小目录与 literal 字符串状态；测试从不编辑正式消费者。

- `baseline_actual_snapshot`：按 `HEAD 2454743a4` 实际状态建模。九个消费者存在；`world_model/fullgame_adapter.py` 缺失；overlay 有三处 literal 命中；teacher 有一处 literal 命中；其余干净。
- `injected_new_events_bypass`：在非 `KNOWN_GAPS` 的 `world_model/gate6_preview.py` 中加入一处 `events.json` literal，应 exit 1。
- `recovery_clean_snapshot`：独立第二份 clean 快照，证明恢复阶段无需删除或覆盖注入 fixture。
- `known_gap_whole_file_exemption`：在已登记的 `world_model/teacher.py` 中放入三处 literal 命中，验证当前实现按整文件豁免，仍只 WARN。
- `missing_non_known_consumer_skipped`：额外省略非 `KNOWN_GAPS` 的 `world_model/gate6_preview.py`，验证固定清单中的应有消费者缺失也会被计入 `ok` 并 exit 0。

正式消费者源 SHA-256（扫描前冻结）：

| 路径 | 状态 / SHA-256 |
|---|---|
| `cv/render/overlay.py` | `2A45B1A19B3EC0790A943DAE710F42B7FEDB76D79C4A1BEBA3E804D1950CBE18` |
| `world_model/graph_builder.py` | `CAA41BFA3AE8269839BCA82FA1BEB947AC44506D40D45E5A6270BC65E51BF3CC` |
| `world_model/player_agent.py` | `03FD88AA7075A5B548A57A74FADDEA562356702F4E0594B95E2BE4DFC9683EDB` |
| `world_model/attention_cone.py` | `2E6C2AC6B973433ED7A6F3991C007ECE2ADCDD88898645AC94C63D286C513ECE` |
| `world_model/value.py` | `242CF05C2F3A5600DECFD2EDD6B3D62B3638F6C316A4E37B1E4F116D5BCF68D7` |
| `world_model/event_detector.py` | `C09BC2A0B7B972EEF2A5771AC0CDD25640AA4D3E2A72D7D50C47F10AA3EC45F8` |
| `world_model/gate6_preview.py` | `6D970F7866F54C1105A68D7D07A8DD360D135F254E1A986A3FCDBA6CFD3763EB` |
| `world_model/space_control.py` | `8289A076BAC93112665AEB727E2BAA95EF693BDB6248EC84718A6BDCF2D65001` |
| `world_model/fullgame_adapter.py` | `MISSING` |
| `world_model/teacher.py` | `FA0684832AA07A191A492D1B7CBC6D7589E7E1613D55981965AEAE06342A7956` |

