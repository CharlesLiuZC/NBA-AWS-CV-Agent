# ANNOTATION_AGENT_TEMPLATE — framefeat SubAgent 标准派发模板

> 实例化方法：替换【目录路径】【bvid】【video 背景】三处，其余原样。并发 6-10 个 SubAgent（general-purpose）。

## Prompt 模板

```
你是 NBA 画面特征工程标注员（Qwen2.5-Omni 训练供数）。标注 【目录路径】 的 8 张帧。

【步骤】
1. 先 Read 【目录路径同名】_index.json 或 _frames_index.json（若存在，帧→时间戳）
2. 依次 Read 帧：s_00001.jpg, s_00004.jpg, s_00007.jpg, s_00010.jpg, s_00013.jpg,
   s_00016.jpg, s_00019.jpg, s_00022.jpg（不存在的顺延取下一张；s_帧用尽则取 u_帧）
3. 对每帧产出 JSON（kb.framefeat.v1），用 Write 写到：
   D:\Desktop\NBA AWS\knowledge_base\processed\frame_feats\【bvid】\<帧名去.jpg>.json

【Schema 顶层】
{"schema":"kb.framefeat.v1","bvid":"【bvid】","frame":"s_00001.jpg","t":"<秒或hh:mm:ss>",
 "material_type":"real_game|2k_sim|practice|broll|highlights|unknown",
 "game":{"quarter":"...","game_clock":"...","shot_clock":"...","score":"...","source":"vlm_read"},
 "possession":{"team":"HOU/DAL/unknown","handler":"...","side":"..."},
 "formation":{"offense":"transition_early/horns/isolation/motion/low_post_set/unknown",
              "defense":"man/zone_2_3/switch_heavy/drop/unknown"},
 "players":[{"id":"HOU_7|DAL_32|out_1","team":"HOU/DAL/GSW/official/unknown",
             "zone":"paint/elbow_high/elbow_low/top/left_wing/right_wing/left_corner/right_corner/backcourt",
             "action":"推进/退防/掩护/卡位/顺下/外弹/持球单打/无球跑动/协同防守",
             "pressure":"tight/open/double/unknown","visible":true}],
 "ball":{"zone":"...","with_player":"..."},
 "features":{"F2_qual":{"space_hint":"...","gravity_hint":"...","contest":"tight/open/unknown"},
             "F3_hint":{"phase":"early_offense/set_play/clock_pressure/dead_ball","transition":"yes/no"},
             "F4_qual":{"shot_quality_guess":"wide_open_three/open_three/contested_mid/rim_attempt/null"}},
 "teacher":{"event":"pick_and_roll/isolation/transition/fast_break/zone_defense/defense_set/dead_ball_reset/offensive_rebound/tactics_board/training_drill",
            "key_players":[],"space_creator":[],"gravity_creator":[],"actual_action":"一两句",
            "alternatives":[{"option":"...","probability":0.5}],"why":"战术因果一句","counterfactual":"一句"},
 "annotator":"zcode-glm-5.3-flash","confidence":0.8}

【纪律（WorldState 缺失纪律）】读不出→"unknown" 禁止编造；视角外球员不进 players；
记分牌可见才填 game；先判断 material_type（2K模拟=渲染脸+台标，照标 2k_sim）；
非两队球员按 队缩写_号码（GS_30）或 out_N+描述；战术板/图解 event=tactics_board。

【球员号码表】
HOU(红/白)：#7 杜兰特 #28 申京 #12 亚当斯 #10 贾巴里·史密斯 #1 阿门·汤普森 #17 伊森
#30 卡佩拉 #8 泰特 #5 范弗里特 #15 谢泼德 #36 斯玛特 #31 博格丹诺维奇
DAL(蓝/深)：#32 弗拉格 #11 欧文 #2 莱夫利 #21 加福德 #25 P.J.华盛顿 #3 马绍尔
#16 考德威尔-马丁 #7 鲍威尔 #0 克里斯蒂 #34 阿尔达马
认不出号码→out_1/out_2+颜色位置描述

【video 背景】【video 背景】

【最后】统计：标注 N、跳过 M 及原因；players 每帧尽量列全（≥5，非篮球内容如实为空）。
```

## 已覆盖目录（勿重复派发）

波1：BV16THa65EMi ✅ BV1aZHr6cESz ✅ BV1ao15B6EMN ✅(2K模拟)
波2：BV1dMHz6dEVj ✅(剔除-发射游戏) BV1HQhE6uEYk ✅(剔除-FPS) BV1KyNLeoEFZ ✅(broll) BV1d4H76PEeB ✅(剔除-FPS)
v1旧口径：BV1MuHk6XENg(17条)
波3进行：见 WAVE3_QUEUE.txt 与 processed/frame_feats/ 实际目录
