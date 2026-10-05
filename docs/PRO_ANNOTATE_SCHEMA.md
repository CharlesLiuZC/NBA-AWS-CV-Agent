# PRO_ANNOTATE_SCHEMA — 专业解说级画面标注口径(kb.pro.v1, 2026-10-05)

> 依据:BROADCAST CODE 12 官方三数据(预期命中率 xFG/球员引力 Gravity/胜负影响 Leverage) + 冠军手册(Attention Cone/Gravity Proxy/Counterfactual/Hidden Contribution) + `world_model/WORLD_STATE_SCHEMA.md` 词汇表 + `docs/DATA_AND_FEATURE_ANALYSIS.md` F0-F4。
> 铁律:CV 能算的(court_xy/pose/kinematics)留 null 给 state_builder;VLM 只填**语义槽位**, 全部 source=vlm_read;读不出→"unknown" 禁止编造。

## 顶层(kb.pro.v1 = kb.framefeat.v1 超集)

```json
{
  "schema": "kb.pro.v1",
  "bvid": "", "frame": "frame_00036.jpg", "t_sec": 36,
  "material_type": "real_game",

  "game": {"quarter": "Q4", "game_clock": "2:14", "shot_clock": "14",
            "score": "HOU 104 - DAL 100", "source": "vlm_read"},
  "win_context": {
    "score_diff": 4, "leader": "HOU",
    "time_sec": 134, "possessions_left_est": 8,
    "avg_possession_sec": 14.6,
    "scoring_event": {"team": "DAL", "points": 3, "new_diff": 1,
      "impact_qual": "swings game to one-possession",
      "win_prob_shift_qual": "high (clutch 3pt reduces 2-possession deficit to 1)"},
    "leverage_qual": "clutch|normal|garbage"
  },

  "identify": {
    "scoreboard_confirmed": true,
    "players": [{"id": "HOU_7", "name_guess": "杜兰特 KD", "jersey": "7",
      "body_type": "6'11 纤长锋线", "team": "HOU",
      "season_stats_hint": "24-25: 26.6分/6.0板/4.2助, 3P 43%",
      "style_hint": "单打终结/无死角得分/关键球", "confidence": 0.8}],
    "unknown_players": [{"id": "out_1", "body_type": "...", "team": "DAL"}]
  },

  "space_field": {
    "open_zones": ["right_corner", "top"],
    "controlled_zones": ["paint"],
    "principle": "空间=无球无人之地; 每球员=高斯影响源",
    "gaussian_notes": [{"player": "HOU_7", "peak": "top", "reach": "三分线外全场",
                        "momentum_loss": "向左突破→身后右侧影响力丢失"}]
  },

  "gaze_biomech": {
    "focal_player": "HOU_28",
    "body_heading_qual": "面向篮筐/侧身卡位/背身护球",
    "head_gaze_qual": "注视右底角队友",
    "attention_cone": {"center_deg_est": 30, "note": "肩线+髋线+头部方向定性估计(非 eye tracking)"},
    "load": "单脚起跳/双脚平衡/对抗中失衡",
    "visible_teammates": ["HOU_7"], "visible_opponents": ["DAL_21"]
  },

  "gravity_chain": {
    "attractor": "HOU_7",
    "drawn_defenders": ["DAL_21", "DAL_25"],
    "released_teammate": "HOU_17 (right_corner)",
    "gt_qual": "GravityTransfer: 队友压力 0.8→0.3 (被放空)"
  },

  "counterfactual_pro": {
    "final_scorer": "HOU_17",
    "hidden_contributor": "HOU_7",
    "contribution_story": "KD 弧顶持球吸走双人包夹→伊森底角被完全放空→传球→命中。真正创造进球的是引力源而非终结者。",
    "decision_value_qual": "pass_corner 为模型最优(expected 0.68) vs actual_iso(0.52)——本例 actual=pass",
    "alternatives": [{"option": "iso_vs_Flagg", "probability": 0.35},
                     {"option": "pass_corner", "probability": 0.51},
                     {"option": "pass_roll", "probability": 0.14}]
  },

  "commentary_pro": "暂停在这一刻。持球人面前有三条路……(冠军手册 §25 叙事模板, 一段话)",

  "annotator": "glm-5.3-flash", "confidence": 0.8
}
```

## 六槽位→六个 Job 的映射

| 槽位 | Job 脚本 | 服务于 |
|---|---|---|
| identify | job_identify.py | 球员识别库(号码→人→数据卡) |
| space_field | job_space_gravity.py | 空间场/高斯/动量丢失(#7 Pressure/Space) |
| gaze_biomech | job_gaze_biomech.py | 骨骼生物力学/视线锥(路线图 #8) |
| win_context | job_win_impact.py | 胜率影响/关键度(官方 Leverage 对标) |
| counterfactual_pro + gravity_chain | job_counterfactual_pro.py | 冠军核心(手册 §8/#13 隐藏贡献) |
| commentary_pro | job_commentary_pro.py | 专业解说叙事(手册 §25) |

## 知识库上下文注入(每 Job 的 prompt 必带)

- 两队号码表+球员卡: `processed/gameday_1010/team_HOU_players.md` / `team_DAL_players.md`
- 风格画像: `processed/seed/team_styles.md`
- 规则/术语: `processed/seed/rules_tactics.md` + `tactics_glossary.md`
- 胜率计算参数: 平均进攻时长 14.6s(NBA 平均), 24s 进攻上限, 剩余时间/24≈剩余回合数
