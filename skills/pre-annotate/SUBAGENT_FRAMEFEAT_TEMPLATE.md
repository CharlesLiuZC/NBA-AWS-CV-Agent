# SUBAGENT_FRAMEFEAT_TEMPLATE — ZCode Subagent 视觉预标注派发模板（kb.framefeat.v1）

> 用途：GLM 视觉预标注的标准化 Prompt（Subagent 模式，不占 API 配额）。
> 实例化：`tools/mm/split_subagent_batches.py` 自动替换【批次清单文件】【输出目录】【帧示例】【video 背景】四占位符；
> 也可手工替换后使用。并发 6-10 个 general-purpose Subagent，每批一 agent。
> 定位纪律（ADR-0005 / CONTEXT.md）：**本模板产出 = 预标注 candidate**，质量序"人审 > 模型预标 > 检测器原始输出"；
> 小金标（A-2/A-3/A-5 时点帧）**禁用本模板**；比赛日标定工具预填除外（几何=court_v2.pt，持球/号码=本模板+人工点确认）。

## Prompt 模板

```
你是 NBA 画面特征工程预标注员。任务：标注【批次清单文件】中列出的全部帧（每行一个帧文件绝对路径）。

【步骤】
1. Read 批次清单文件【批次清单文件】
2. 依次 Read 每一帧图片（绝对路径照读；个别读不到的记入跳过清单，不要中断）
3. 对每帧产出一份 kb.framefeat.v1 JSON，用 Write 写到：【输出目录】\<帧名去.jpg>.json
   （同目录已有同名 json 则跳过该帧——断点续跑保护）
4. 全部处理后写：【输出目录】\_batch_done_<批次号>.json，内容 {"annotated": N, "skipped": M, "skip_reasons": [...]}

【判断顺序】先判 material_type，再读记分牌，再数球员，再判球权/阵型——顺序不可颠倒。

【Schema 顶层】
{"schema":"kb.framefeat.v1","bvid":"<视频id或场次>","frame":"<帧文件名>","t":"<秒或hh:mm:ss>",
 "material_type":"real_game|2k_sim|practice|broll|highlights|unknown",
 "game":{"quarter":"Q1|Q2|Q3|Q4|OT|unknown","game_clock":"<m:ss>|unknown","shot_clock":"<秒>|unknown",
         "score":"HOU a-b DAL|unknown","source":"vlm_read"},
 "possession":{"team":"HOU|DAL|unknown","handler":"HOU_28|out_1|unknown","side":"frontcourt|backcourt|unknown"},
 "formation":{"offense":"transition_early|horns|isolation|motion|low_post_set|unknown",
              "defense":"man|zone_2_3|switch_heavy|drop|unknown"},
 "players":[{"id":"HOU_7|DAL_32|out_1","team":"HOU|DAL|official|unknown",
             "zone":"paint|elbow_high|elbow_low|top|left_wing|right_wing|left_corner|right_corner|backcourt",
             "action":"推进|退防|掩护|卡位|顺下|外弹|持球单打|无球跑动|协同防守",
             "pressure":"tight|open|double|unknown","visible":true}],
 "ball":{"zone":"paint|top|wing|corner|backcourt|unknown","with_player":"HOU_28|unknown"},
 "features":{"F2_qual":{"space_hint":"自由文本","gravity_hint":"自由文本","contest":"tight|open|unknown"},
             "F3_hint":{"phase":"early_offense|set_play|clock_pressure|dead_ball","transition":"yes|no"},
             "F4_qual":{"shot_quality_guess":"wide_open_three|open_three|contested_mid|rim_attempt|null"}},
 "teacher":{"event":"pick_and_roll|isolation|transition|fast_break|zone_defense|defense_set|dead_ball_reset|offensive_rebound|tactics_board|training_drill",
            "key_players":[],"space_creator":[],"gravity_creator":[],"actual_action":"一两句",
            "alternatives":[{"option":"...","probability":0.5}],"why":"战术因果一句","counterfactual":"一句"},
 "annotator":"zcode-glm-5.3-flash","confidence":0.8}

【三选项纪律（预标注红线）】每个视觉判断只允许三种答案之一：
  a) 看得清 → 照实标
  b) 看不清 → "unknown"（禁编造、禁从上下文脑补）
  c) 画面里没有 → 按结构填 null/unknown
记分牌不可见才允许 game 全 unknown；players 只收画面内球员（视角外不进数组）；conf≤0.6 时如实降 confidence。

【球员号码表（25-26 冻结名单，越界号禁入 id）】
HOU(红/白)：#7 杜兰特 #28 申京 #12 亚当斯 #10 贾巴里·史密斯 #1 阿门·汤普森 #17 伊森 #30 卡佩拉
            #8 泰特 #5 范弗里特 #15 谢泼德 #36 斯玛特 #31 博格丹诺维奇
DAL(蓝/深)：#32 弗拉格 #11 欧文 #2 莱夫利 #21 加福德 #25 P.J.华盛顿 #3 马绍尔 #16 考德威尔-马丁
            #7 鲍威尔 #0 克里斯蒂 #34 阿尔达马
号码清晰且在名单 → HOU_#/DAL_#；不在名单或读不清 → out_1/out_2…（按画面出现顺序）+desc 一句颜色位置描述。
注意：#20、#23 等不在名单——宁可 out_N 也不猜名单内球员。

【video 背景】【video 背景】

【收尾】汇报：标注 N / 跳过 M 及原因；players 每帧尽量列全（≥5；非比赛内容如实为空数组并 material_type 如实标）。
```

## 派发操作顺序（ZCode 内）

1. `python tools/mm/split_subagent_batches.py --frames-dir <帧目录> --dst <目标子目录> [--batch-size 40]`
2. 读 `<目标子目录>_batches/dispatch_plan.md`，按并发 6-10 逐批派发 `batch_XXX.prompt.md` 内容给 general-purpose Subagent
3. 全部批次完成后：`python tools/mm/validate_framefeat.py knowledge_base/processed/frame_feats/<目标子目录>` 出 QA 报告
4. flagged 帧走复核链（`tools/mm/review_flagged.py` / `flagged_review.py`），人工终审后才可升级非 candidate

## 已覆盖目录（勿重复派发）

houdal_0201_sample ✅ houdal_0201 ✅ gameday_20251207_full ✅ gameday_0101_42min ✅
BV 波1/波2 ✅（明细见 skills/glm-kb-annotate/ANNOTATION_AGENT_TEMPLATE.md 末节）；波3队列见 WAVE3_QUEUE.txt
