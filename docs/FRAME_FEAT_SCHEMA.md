# FRAME_FEAT_SCHEMA — 画面特征工程标注口径(kb.framefeat.v1, 2026-10-05)

> 对齐:`world_model/WORLD_STATE_SCHEMA.md`(唯一事实源) + `docs/DATA_AND_FEATURE_ANALYSIS.md`(F0-F4 金字塔) + 手册 §9 Teacher JSON。
> 定位:**VLM(GLM-5.3-Flash) 只填 CV 算不出/未接的语义槽位**, 全部标 `source:"vlm_read"`;CV 已能算的(court_xy/pose/kinematics)一律留 null 给 state_builder, **禁止编造**。

## 顶层结构

```json
{
  "schema": "kb.framefeat.v1",
  "bvid": "BV1xxx", "frame": "s_00012.jpg", "t": "00:05:32",
  "game": {"quarter": "Q2|Q3|..|unknown", "game_clock": "9:05", "shot_clock": "22|unknown",
            "score": "HOU 31-35 DAL", "source": "vlm_read"},
  "possession": {"team": "HOU|DAL|unknown", "handler": "HOU_28|out_1", "side": "frontcourt|backcourt|unknown"},
  "formation": {"offense": "transition_early|horns|isolation|motion|low_post_set|unknown",
                 "defense": "man|zone_2_3|switch_heavy|drop|unknown"},
  "players": [{"id": "HOU_28|DAL_32|out_1", "team": "HOU|DAL", "zone": "paint|elbow_high|elbow_low|top|left_wing|right_wing|left_corner|right_corner|backcourt",
               "action": "推进|退防|掩护|卡位|顺下|外弹|持球单打|无球跑动|协同防守",
               "pressure": "tight|open|double|unknown", "visible": true}],
  "ball": {"zone": "paint|top|wing|corner|backcourt", "with_player": "HOU_28|unknown"},
  "features": {
    "F2_qual": {"space_hint": "谁是空间点/哪里开阔", "gravity_hint": "谁吸走两人防守", "contest": "tight|open|unknown"},
    "F3_hint": {"phase": "early_offense|set_play|clock_pressure|dead_ball", "transition": "yes|no"},
    "F4_qual": {"shot_quality_guess": "wide_open_three|open_three|contested_mid|rim_attempt|null"}
  },
  "teacher": {"event": "...", "key_players": [], "space_creator": [], "gravity_creator": [],
               "actual_action": "...", "alternatives": [{"option": "...", "probability": 0.5}],
               "why": "...", "counterfactual": "..."},
  "annotator": "zcode-glm-5.3-flash", "confidence": 0.8
}
```

## 缺失纪律(照抄 WorldState)

- 画面读不出: 值填 `"unknown"`, **禁止编造**
- 视角外球员: 不进 players 数组(或 `visible:false`)
- 记分牌可见才填 game; confidence≤0.6 时照实记录

## 球员 ID 词汇(两队 25-26 号码表)

- HOU: #7 杜兰特 KD, #28 申京, #12 亚当斯, #10 贾巴里·史密斯, #1 阿门·汤普森, #17 伊森, #30 卡佩拉, #8 泰特, #5 范弗里特, #15 谢泼德, #36 斯玛特, #31 博格丹诺维奇
- DAL: #32 弗拉格, #11 欧文, #2 莱夫利, #21 加福德, #25 P.J.华盛顿, #3 马绍尔, #16 考尔德维尔-马丁, #7 鲍威尔, #0 克里斯蒂, #34 阿尔达马
- 不可辨号码的球员: `out_1/out_2...`(按出现顺序)+颜色描述, 如 `"out_1(深色球衣后场)"`

## Teacher 八字段(继承手册 §9, 不变)

event / key_players / space_creator / gravity_creator / actual_action / alternatives / why / counterfactual
