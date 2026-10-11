# NBA 官方数据 Digest 索引（Agent 入口）· 2026-10-07

> **分层纪律**:解说/分析 Agent **只读本目录**(digest/)。`nba_stats_local/raw/` 是单行压缩
> 留痕层(仅程序重放,LLM 勿直读);`longform/` 是联盟全量拍平层(Agent 检索用,偏重);
> `nba_cn/` 为 NBA 中国官方原始层(indent=1 可直读)。digest = 两队过滤+核心列+行式 dict+溯源 meta。

## 文件 → 指标对照（按附件 §4 解说指标表）

| digest 文件 | 覆盖指标 | 关键字段 |
|---|---|---|
| players_base.json(35行) | 传统统计 | PTS/REB/AST/FG_PCT/FG3_PCT |
| players_advanced.json | 节奏/负荷/阵容 | USG_PCT/PACE/NET_RATING/OFF_RATING |
| tracking_Drives.json | 突破 | DRIVES/DRIVE_FGA/DRIVE_PTS/DRIVE_TOV |
| tracking_SpeedDistance.json | 移动能力 | DIST_FEET/AVG_SPEED |
| tracking_CatchShoot.json | 接球投 | CATCH_SHOOT_FGM/FGA/FG_PCT |
| tracking_PullUpShot.json | 运球后投 | PULL_UP_FGM/FGA/FG_PCT |
| tracking_Passing.json | 传球创造 | PASSES/POTENTIAL_AST/SECONDARY_AST |
| tracking_Possessions.json | 触球/持球 | TOUCHES/TIME_OF_POSS/AVG_SEC_PER_TOUCH |
| tracking_Defense.json | 防守对位 | DEFENDED_SHOTS/CONTESTED_SHOTS |
| tracking_Rebounding.json | 篮板对抗 | OREB/CONTESTED_REB/BOX_OUTS |
| tracking_Efficiency.json | 得分结构 | PCT_PTS_2PT/PCT_PTS_3PT |
| hustle_player.json | 防守干扰 | DEFLECTIONS/CHARGES_DRAWN/SCREEN_ASSISTS |
| defend_rim.json | 护框(6尺内) | D_FGA/D_FG_PCT(申京 17.2 次/场联盟顶级) |
| defend_player_3p(在 longform/) | 外线防守 | 同上结构 |
| clutch_player_L5.json | 末节/关键时段 L5±5 | PTS/FG_PCT/FG3_PCT/TOV |
| shot_zones.json | 投篮分区(含底角三分) | Left/Right Corner 3_FGA、Corner 3_FG_PCT |
| official_gravity.json | **官方引力榜**(NBA中国) | OVERALL_GRAV/持球×内外线 |
| official_xfg.json | **官方投篮难度 xFG%** | AVGSHOTQUALITY/FGPCTABOVEEXPECTED/DEF DIST |
| official_leverage.json | **官方胜负影响** | TOT/OFF/DEF_LVG |
| game_0022500160_box.json | 交锋① 11-04 DAL102@HOU110 | teams[].players[] |
| game_0022500356_box.json | 交锋② 12-07 HOU109@DAL122 | 同上 |
| game_0022500491_box.json | 交锋③ 01-04 HOU104@DAL110 | 同上 |
| game_0022500701_box.json | 交锋④ 02-01 DAL107@HOU111 | 同上 |

## 历史层（2026-10-07 扩容）

| digest 文件 | 覆盖 | 说明 |
|---|---|---|
| history_trajectory.json(63KB) | **现役38人×2020-2026六季轨迹** | base+advanced 按季:KD=BKN29.9→PHX27.1→HOU26.0 |
| houdal_matchups_2020_2026.json/.csv | **两队交锋史 25 场(2020-21→2025-26)** | 3+4+5+5+4+4 场/季,比分全覆盖;xFG 仅 25-26 起 |
| draft_2026.json | **2026 选秀预测板+71新秀档案** | 现役匹配5人:HOU(Bruce Thornton/Quadir Copeland)/DAL(Morez Johnson Jr./Tobi Lawal/Sergio de Larrea);NCAA数据+M_market/physical/news 分数(player_id=NBA官方id);原始体测在私有xlsx未随仓库公开,待提供可合入 |
| **draft_and_combine_current.json** | **现役38人官方选秀+联合试训体测** | 28人有选秀记录(1947-2026全史8434行join)+26人有试训47字段:裸高/体重/**臂展/摸高**/体脂/手长手宽/原地+助跑弹跳/禁区灵敏/3/4场冲刺/卧推/15点投篮;全史与逐年试训在 longform/draft_history_alltime.csv + combine_2001..2026.csv;无记录=未参加试训(国际球员常见)非缺失 |

## 赛季/范围口径
- 赛季榜+追踪+hustle+clutch+分区:**2025-26 常规赛**(最近完整赛季)
- 官方引力/xFG/LVG:api.nba.cn(2025-26 RS,另有 PO/2026-27 Preseason 在 nba_cn/season/)
- 季前赛 2026-27(10-10 比赛日参考)在 `../nba_stats_local/longform/ps27_*.csv`
- 交锋 4 场:0022500160(11-04)/0022500356(12-07)/0022500491(01-04)/0022500701(02-01)

## 话语纪律提醒(AGENTS.md)
O观测/D派生/S情景/F官方 先标类型再说话;`official_*` 三件=F官方(可直接引用);
tracking/hustle/defend/clutch/shot_zones=官方统计口径;自研指标严禁冒名 Gravity/xFG。

| playtypes_offense.json | **两队29人打法画像(Synergy官方)** | 10打法×PPP/PERCENTILE/POSS(KD:空切1.529·定点1.312·单打1.024 PPP);含全部战术解说话语底料 |

## 全域目录

全部 14 域数据的口径+直连 URL+入库状态,见知识库根目录 **`NBA数据全景目录.md`**(含访问通道总则与受限清单)。

| winprobability_derived.json | **23场胜率曲线(D派生)** | 官方WP已随PointsBet下线;PBP拟合logistic(k=1.4052),每动作(t_rem,lead,home_wp)+Q4开局/峰谷/互换;严禁冒充官方 |
| game_tracking_box.json | **23场逐场Hawk-Eye追踪box** | 每球员dist_miles/avg_speed/touches/passes/contested_fga(boxscoreplayertrackv3,v2死v3活) |

| shotcharts_season.json | **29人赛季逐投落点分区** | 每球员各SHOT_ZONE的FGA/FGM/FG%(KD中距离419投48.2%);全量xy逐投在longform/season_shotchart_*.csv(38人含新秀) |
| decision_shooting.json | **29人出手决策上下文** | 官方ptshots 6表(接投vs持投/进攻时钟/运球档/防守距离档/触球档;KD 0运球5.8投vs7+运球2.3投)+ACTION_TYPE动作决策兜底(Adams点补34.5%) |

| hot_streaks.json | **29人热状态(近5/10场vs赛季)** | 解说刚需"近5场";KD赛季26.0分52%→近5场28.4分57.6% |
| team_splits.json | 两队主客场/月份/前后全明星分拆 | 团队状态画像 |
| playoff_run_2026.json | 火箭25-26季后赛6场(vs湖人首轮) | 每场比分+两队得分王 |
| game_advanced_box.json | 4场25-26交锋逐场高级box | 每球员ORTG/DRTG/TS%/USG% |
