# WORLD_STATE_SCHEMA — 全系统唯一事实源(v1, 2026-10-05)

> 依《冠军路线作战手册》§3 与 CHAMPION_ROADMAP §1 定义。pydantic 实现见 `world_model/schema.py`。
> 原则:**任何模型(Qwen/GLM/JEV/Agent)不猜 CV 能算的数;一切下游(解说/渲染/反事实)只读本结构。**

## FrameState(逐帧,~8.3Hz 与 L1 分析频率对齐)

```json
{
  "frame_id": 1842,
  "timestamp": 3258.14,
  "camera": {"homography_confidence": 0.94, "shot_type": "broadcast_halfcourt"},
  "game": {"quarter": 3, "game_clock": 193.4, "shot_clock": 7.4,
            "score_home": 104, "score_away": 110, "source": "scoreboard_read|official|unknown"},
  "ball": {"xy": [18.7, 6.1], "z_est": null, "vx": null, "vy": null,
            "possessor": "DAL_05", "source": "cv_track"},
  "players": [PlayerState, ...],
  "space": {"field": null, "open_area": {"DAL_05_corner": 4.2}},
  "official_stats": {"xfg_last_shot": 0.62, "gravity": {"HOU_11": 2.1}},
  "events": [{"id": "eee4ad2", "type": "make", "t": 3258.1, "actors": ["DAL_05"], "conf": 0.75}]
}
```

## PlayerState(每球员)

```json
{
  "player_id": "DAL_05|track_17|unknown",
  "team": "DAL|HOU|REF|unknown",
  "track_id": 17,
  "court_xy": [18.4, 6.2],          // 英尺,经 L2 单应
  "velocity": [3.7, -1.8], "speed": 4.1,
  "pose": {"ankle_l": [x,y], "ankle_r": [], "hip_mid": [], "shoulder_mid": [], "nose": []},
  "orientation": {"body_heading": 27.0, "head_heading": 18.0, "confidence": 0.72},
  "attention_cone": {"center_deg": 18, "high": 35, "medium": 60, "peripheral": 90},
  "pressure": {"nearest_defender": "HOU_5", "distance_ft": 2.7,
                "closing_speed": 8.9, "pressure_score": null},
  "possession": true
}
```

## 字段缺失纪律(I-2 延伸)

- CV 算得出但本轮未接:`null` + `source:"pending"`;**禁止编造**
- 视角外/遮挡:`outside` 标记;不可信:`confidence<0.5` 照实记录
- 官方数据(比分/xFG/Gravity)优先级永远高于 CV 读数,`source` 区分

## 生成与消费

- 生成:`world_model/state_builder.py` ← tracks.jsonl + events.json + L2 单应 + scoreboard
- 消费:PlayerAgent(observation 裁剪版)/ Counterfactual / Renderer / 解说 commentary——一律读 FrameState 流,不回读原始视频坐标
