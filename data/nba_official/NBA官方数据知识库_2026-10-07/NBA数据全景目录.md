# NBA 数据全景目录（口径 + 直连 URL）· 2026-10-07

> 探索结论:NBA 公开数据 = **14 大域**。本文给出每个域的口径(衡量什么/关键字段含义)、
> 可直接访问的 URL(全部经 2026-10-07 实测验证)、以及本知识库的入库状态。
> 适用项目:NBA×AWS 黑客松(火箭 vs 独行侠)。数据底座:`data/nba_official/`。

## 〇、访问通道总则(先读这个,否则全部 URL 都会 403/超时)

| 通道 | 规则 |
|---|---|
| **stats.nba.com** | 必须 `curl_cffi impersonate="chrome124"`(Akamai 按 TLS 指纹拒 python/curl;AWS 数据中心 IP 段整段被拉黑)。headers 需含 `Referer: https://www.nba.com/stats/`、`x-nba-stats-origin: stats`、`x-nba-stats-token: true`。**leaguedash 系全参数模板必含 `ISTRound`(空值也要有,缺失=500)**,完整模板见 `tools/aws_fetch_nba_stats/crawler.py TEMPLATE` |
| **cdn.nba.com/liveData** | 逐场 box/pbp 正穴;**Referer 必须挂具体比赛页** `https://www.nba.com/game/<matchup>-<gameId>/box-score`;staticData 路径 403 |
| **api.nba.cn** | NBA 中国官网,免签:浏览器 UA + `Referer: https://china.nba.cn/` 即可 |
| **频率** | 本库全程 0.3-0.6s 间隔,数百请求无风控;建议保持 |

---

## 一、赛程与比赛台账

| 数据集 | 口径 | URL | 本库 |
|---|---|---|---|
| 赛季比赛日志 | 每场:比分/胜负/对阵/日期(定位交锋、背靠背) | `stats.nba.com/stats/leaguegamelog?LeagueID=00&Season=2025-26&SeasonType=Regular Season&PlayerOrTeam=T`(+ISTRound 模板) | ✅ RS+PO |
| 每日比赛索引(中国官方) | 当日所有场 gameId/比分(全历史可回溯) | `api.nba.cn/nba-web/api/web/inside/game?date=YYYY-MM-DD` | ✅ 2099 天(2020-2026) |

## 二、传统统计（leaguedash 家族,MeasureType 切口径）

URL 基座:`stats.nba.com/stats/leaguedash{player|team}stats?<ISTRound 模板>&MeasureType=<口径>`
球员 582 行/球队 30 行,联盟全量。

| MeasureType | 口径(衡量什么) | 关键字段 |
|---|---|---|
| Base | 传统盒数据 | PTS/REB/AST/STL/BLK/TOV/FG_PCT/FG3_PCT/FT_PCT/MIN |
| Advanced | 效率与负荷 | **USG_PCT 使用率/OFF_RATING·DEF_RATING·NET_RATING 百回合净值/PACE 节奏/PIE 综合贡献/TS_PCT 真实命中率** |
| Usage | 球权占用细节 | PCT_FGM/FGA/AST/TOV…各行为占球队比重 |
| Misc | 杂项 | PTS_OFF_TOV 失误转化分/PTS_2ND_CHANCE 二次进攻分/PTS_FB 快攻分 |
| Opponent(球队) | 防守面 | OPP_FGM/OPP_PTS/对手命中率 |
| FourFactors | 四要素 | EFG_PCT/FTA_RATE/TM_TOV_PCT/OREB_PCT(嵌在 Base 列中) |

本库:✅ 六口径(25-26)+**Base/Advanced 球员+球队×1996-97→2024-25 全 29 季**+Usage/Misc(25-26)。

## 三、追踪数据（league Optical Tracking,2013 起）

URL:`stats.nba.com/stats/leaguedashptstats?<模板>&PtMeasureType=<口径>&PlayerOrTeam=Player|Team`
注意:端点 2026 已从 leaguedashplayerptmeasure 改名 leaguedashptstats;`Touches` 已并入 Possessions。

| PtMeasureType | 口径 | 关键字段 |
|---|---|---|
| Drives | 突破:持球从≥20ft 冲向篮筐 | DRIVES/DRIVE_FGA/DRIVE_PTS/DRIVE_PASSES/DRIVE_TOV |
| SpeedDistance | 移动能力 | **DIST_FEET 每场跑动英尺/AVG_SPEED 英里每小时** |
| CatchShoot | 接球投(≤2s 持球出手) | CATCH_SHOOT_FGA/FG_PCT/PTS |
| PullUpShot | 运球急停投(≥1 次运球) | PULL_UP_FGA/FG_PCT/PTS |
| Passing | 传球创造 | PASSES/POTENTIAL_AST 潜在助攻/SECONDARY_AST 二次助攻/AST_ADJ |
| Possessions | 控球与触球 | **TOUCHES 触球/FRONT_CT_TOUCHES 前场触球/TIME_OF_POSS 持球时长/AVG_SEC_PER_TOUCH** |
| Defense | 防守对位 | DEFENDED_SHOTS/MATCHUP_PTS/MATCHUP_AST |
| Rebounding | 篮板对抗 | OREB/DREB/CONTESTED_REB 争抢篮板/BOX_OUTS 卡位 |
| Efficiency | 终结效率 | PCT_PTS_2PT/3PT/PAINT 得分构成 |
| 护框(独立端点) | 防守人分类口径 | `stats.nba.com/stats/leaguedashptdefend?<模板>&DefenderCategory=Rim` → D_FGA/D_FG_PCT(6 尺内);另有 Overall/3Pointers/2Pointers/ByPosition 档(本库四档全抓;2Pointers 含 6 尺-三分线) |

本库:✅ 9 类×Player+Team(25-26)+**Player 侧 2013-14 起全 13 季**+Team 侧近 5 季+防守四档。

## 四、打法数据（Synergy 口径）

URL:`stats.nba.com/stats/synergyplaytypes?LeagueID=00&PerMode=PerGame&PlayType=<打法>&PlayerOrTeam=P|T&SeasonType=Regular Season&SeasonYear=2025-26&TypeGrouping=offensive`
注意参数形制特殊:`PlayerOrTeam=P`(单字母)、`SeasonYear` 非 `Season`;defensive 档同样可用(TypeGrouping=defensive)。

10 类打法:单打 Isolation/挡拆持球 PRBallHandler/挡拆顺下 PRRollMan/背身 Postup/接球定点 Spotup/转换 Transition/手递手 Handoff/无球掩护 OffScreen/空切 Cut/篮板推进 OffRebound。
关键字段:**PPP 每回合得分、PERCENTILE 联盟百分位、POSS 回合数、TOV_PCT**。战术解说的核心弹药(挡拆效率/单打占比/空切威胁)。
本库:✅ 10 打法×Player+Team(25-26)+**Player 侧 2015-16 起全 10 季**+防守口径 8/10(Handoff/Cut 防守侧官方无)+25-26 Playoffs;digest/playtypes_offense.json(两队 29 人画像)。

## 五、Hustle 拼抢数据

URL:`stats.nba.com/stats/leaguehustlestatsplayer?<ISTRound 模板>`(球队版 leaguehustlestatsteam)
口径:SCREEN_ASSISTS 掩护助攻/DEFLECTIONS 抢断干扰/CHARGES_DRAWN 造进攻犯规/CONTESTED_SHOTS_2PT·3PT 干扰投篮/BOX_OUTS 卡位/LOOSE_BALLS_RECOVERED 地板球。
本库:✅ Player(25-26+2016-17 起历史)+Team(25-26+近5季)。"谁改变对手进攻路线"的官方答案。

## 六、投篮数据

| 数据集 | 口径 | URL | 本库 |
|---|---|---|---|
| 投篮分区 | 分区 FGM/FGA/FG%(Restricted Area/Paint/Mid/**Left·Right Corner 3**/Above Break 3) | `stats.nba.com/stats/leaguedash{players|teams}shotlocations?<模板>&DistanceRange=By Zone`(另有 5ft Range 距离档) | ✅ 球员+球队×2 档+五季历史 |
| 逐投明细 | 每次出手:坐标/时钟/防守距离/触球时长 | `stats.nba.com/stats/shotchartdetail?<模板>&GameID=<gid>&TeamID=<tid>&PlayerID=0&ContextMeasure=FGA` | ✅ 4 场交锋×两队 |

## 七、关键时段 Clutch

URL:`stats.nba.com/stats/leaguedash{player|team}clutch?<模板+ClutchTime=Last 5 Minutes&AheadBehind=Ahead or Behind&PointDiff=5>`
口径:最后 5 分钟分差≤5 分时段的盒数据;ClutchTime 可选 Last 1/2/3/5 Minute,AheadBehind 可选 Ahead or Tied/Behind or Tied,PointDiff 1-5。
本库:✅ L5±5 球员+球队(25-26)+**球员×1996-97 起全 29 季**+25-26 Playoffs。解说"关键时刻谁可靠"的官方依据。

## 八、阵容数据

URL:`stats.nba.com/stats/leaguedashlineups?<模板>&MeasureType=Advanced&PerMode=Totals&GroupQuantity=5`
口径:五人组 NET_RATING/ OFF·DEF_RATING/MIN;GroupQuantity 可 2-5。On/Off 差值需用 lineup 表自行对全队均值计算。
本库:✅(25-26,联盟 2000 组)。

## 九、选秀与联合试训

| 数据集 | 口径 | URL | 本库 |
|---|---|---|---|
| 选秀全史 | 1947 起每笔选秀(轮次/顺位/球队/学校) | `stats.nba.com/stats/drafthistory?LeagueID=00`(不带 Season=全史 8434 行) | ✅ 全史 |
| 联合试训 | 47 字段三块:**体格**(裸高/穿鞋高/体重/臂展/摸高/体脂/手长/手宽)、**动态**(原地/助跑弹跳/禁区灵敏/改良灵敏/¾ 场冲刺/卧推)、**投篮**(15ft/College/NBA 线定点五点×3 套/运球急停×2/移动投篮) | `stats.nba.com/stats/draftcombinestats?LeagueID=00&SeasonYear=YYYY`(2001 起,~78 人/年) | ✅ 2001-2026 全 26 年 |

现役两队 join 结果:digest/draft_and_combine_current.json(28 人选秀记录/26 人体测)。

## 十、球员档案与生涯

| 数据集 | 口径 | URL | 本库 |
|---|---|---|---|
| 生物档案 | 身高/体重/大学/国籍/**选秀年·轮·顺位** | `stats.nba.com/stats/leaguedashplayerbiostats?<模板>` | ✅ 25-26+26-27 季前 |
| 全体球员 ID 表 | 官方 PERSON_ID 主键映射 | `stats.nba.com/stats/commonallplayers?LeagueID=00&Season=2025-26&IsOnlyCurrentSeason=1` | ✅ |
| 球队名单 | 号码/位置/身高/体重/经验 | `stats.nba.com/stats/commonteamroster?TeamID=1610612745&Season=2026-27` | ✅ 两队×两季 |
| 生涯逐季卡 | 单球员全部赛季(任意历史球员) | `stats.nba.com/stats/playercareerstats?PlayerID=<id>&LeagueID=00&PerMode=Totals` | ✅ **现役 38 人全量** |

## 十一、排行与历史总榜

| 数据集 | 口径 | URL | 本库 |
|---|---|---|---|
| 单季排行 | 任一统计项 TOP N | `stats.nba.com/stats/leagueleaders?LeagueID=00&PerMode=PerGame&StatCategory=PTS&Season=2025-26&SeasonType=Regular Season` | ✅ 已验证 |
| 历史总榜 | 生涯累计 TOP N | `stats.nba.com/stats/alltimeleadersgrids?StatCategory=PTS&SeasonType=Regular Season&LeagueID=00&TopX=50` | ✅ 6 类×50 |

## 十二、单场比赛数据

| 数据集 | 口径 | URL | 本库 |
|---|---|---|---|
| 官方 boxscore(正穴) | 全队+全球员盒数据/先发/裁判 | `cdn.nba.com/static/json/liveData/boxscore/boxscore_<gameId>.json`(**Referer 挂比赛页**) | ✅ **23 场(2020-2026 全部交锋史)** |
| 逐回合 PBP | 每个 play:事件/得分/剩余时间 | `cdn.nba.com/static/json/liveData/playbyplay/playbyplay_<gameId>.json` | ✅ **23 场交锋史**(约 500 actions/场) |
| 逐投图 | 见 §六 shotchartdetail | 同上 | ✅ 23 场×两队=46 份 |
| box v2(旧端点) | 2026 返回空表,已被 cdn 取代 | `stats.nba.com/stats/boxscoretraditionalv2?GameID=…` | 留证 |
| **逐场追踪 box(Hawk-Eye)** | 每球员:跑动英里/均速/触球/传球/干扰投篮/篮下防守FG% | `stats.nba.com/stats/boxscoreplayertrackv3?GameId=<gid>&StartPeriod=1&EndPeriod=14` | ✅ 23 场(digest/game_tracking_box.json) |
| winprobability(D派生) | PBP 拟合 logistic 胜率曲线+Q4开局/峰值谷值/互换次数 | 本库自建(官方已退役,见受限清单) | ✅ 23 场(digest/winprobability_derived.json) |

## 十三、NBA 中国官方深度数据（api.nba.cn,免签）

口径词汇表源头:`china.nba.cn/inside-the-game/glossary`(FG%+/xFG%/DEF DIST/DEF PS/GV-MP/GRAV/LVG 全部官方定义,中文)。

| 端点 | 口径 | URL |
|---|---|---|
| 赛季引力榜 | **官方 Gravity**:持球/无球×外线/内线引力值+GV-MP 引力时长(防守压力高于预期的均值) | `api.nba.cn/nba-web/api/web/inside/season/playerGravity?season=2025-26&seasonType=Regular Season` |
| 赛季投篮难度榜 | **官方 xFG%**:AVGSHOTQUALITY 平均出手难度/FGPCTABOVEEXPECTED 高于预期命中/AVGDEFENDERBALLDISTANCE 防守者距离/2PT·3PT 拆分 | `…/season/shotDifficulty?season=&seasonType=` |
| 赛季胜负影响榜 | **官方 Leverage**:TOT/OFF/DEF/SHOT/CREATION/REB/TOV_LVG 影响力值 | `…/season/playerLeverage?season=&seasonType=` |
| 单场逐投 xFG | 每次出手官方难度分(仅 25-26 起) | `…/shot?gameId=<gid>` |
| 单场单球员档案 | 逐投清单+场均难度指标 | `…/gpShot?gameId=<gid>&playerId=<pid>` |
| 赛季口径清单 | 可用 season×seasonType 组合 | `…/season/year` |
| 当日比赛 | 同 §一 | `…/game?date=` |

本库:✅ 三榜×全 6 口径+4 场逐投+88 份球员档案。seasonType 取值:Regular Season/Playoffs/Preseason/All-Star/PlayIn。

## 十四、受限与不可得清单（实测边界,别再踩）

| 目标 | 状态 | 说明 |
|---|---|---|
| AWS/云主机直爬 NBA | ❌ | Akamai 拉黑数据中心 IP 段(两车 SageMaker 实证);家宽+Chrome 指纹可用 |
| `core-api.nba.com`(gameDetails 等) | ❌ 403 | 需浏览器会话,官方未开放 |
| `cdn.nba.com/staticData/*` | ❌ 403 | staticData 受保护;liveData 可用(挂比赛页 Referer) |
| 逐场 winprobability | ❌官方已退役→**本库自建 D派生** | 逆向实证三链:cdn 路径全 403/stats winprobabilitypbp 500/data.nba.com 403;页面残留仅 `join.pointsbet.com/nba-win-probability/`——**官方WP 是 PointsBet 博彩赞助产物,赞助结束即下线**。替代:`digest/winprobability_derived.json`(23 场,PBP 拟合 logistic k=1.4052,13081 行训练,标 D派生不冒充官方) |
| nba.cn CMS 视频(playurl) | ❌ 需 sign2 | 签名绑设备指纹,盐已提取公式未复现 |
| Synergy 原始录像标注 | ❌ 商业授权(Sportradar) | 逆向实证:`stats.nba.com/stats/videoevents` 端点存活但 playlist 恒空(连当日场次也 0,视频资产已迁私有 CDN);聚合口径 synergyplaytypes 公开(本库已全量);逐回合持球人/动作标签不对外。公开替代=本库 shotchartdetail 逐投(含防守距离/触球时长/运球次数)+PBP |
| Sony Hawk-Eye 原始坐标 | ❌ 25Hz 不公开,但**聚合与逐场box全破解** | 聚合=leaguedashptstats 系(本库 13 季);**逐场 box=`boxscoreplayertrackv3`(v2 已死/v3 活,2026-10-07 破,23 场已抓:distance/speed/touches/passes/干扰投篮/护框FG%)**;球员级 25Hz xyzw 坐标仅售球队 |
| 加速度峰值/关节力矩/GRF | ❌ | 官方无此类生物力学数据,只能视频估算且不得标"官方" |

## 附:本库文件地图

```
data/nba_official/
├─ digest/                 Agent 直读层(入口 DIGEST_INDEX.md,30 文件,两队聚焦)
├─ nba_stats_local/raw|longform/   **美国官方 745 数据集**(1996-97 起全史,manifest 留痕)
├─ nba_cn/                 中国官方(三榜/2099 天台账/交锋逐投/球员档案)
├─ draft_2026/             选秀仓库公开数据(MIT)
└─ tools 复跑脚本见 README_知识库.md
```

## 十五、深度形态与外部源（2026-10-07 R11 增补）

### 官方深度形态（已全量入库）

| 数据集 | 口径 | URL | 本库 |
|---|---|---|---|
| 球员赛季逐投 | 每次出手:xy坐标/分区/动作类型/距离/时间 | `stats.nba.com/stats/shotchartdetail?<模板>&PlayerID=<pid>&Season=2025-26&SeasonType=Regular Season&ContextMeasure=FGA&GameID=`(GameID 留空=赛季级) | ✅ 38人(digest/shotcharts_season.json) |
| 出手决策 6 表 | 接投vs持投/进攻时钟压力/**运球档**/**最近防守人距离档**/**触球时长档** | `stats.nba.com/stats/playerdashptshots?<模板>&PlayerID=<pid>` | ✅ 16人官方+13人ACTION_TYPE兜底(digest/decision_shooting.json;部分球员端点持续500,兜底=打法动作聚合) |

### 外部源侦察结论（2026-10-07 实测+调研）

| 源 | 结论 | 说明 |
|---|---|---|
| **pbpstats**(api.pbpstats.com / pip pbpstats) | ⚠️工具级 | REST 直连路径全 404(需走其客户端);pip 库消费的还是 stats.nba.com PBP(我们已有原始+23场),增量=回合对象化解析,需要时本地自建即可 |
| **虎扑**(nba.hupu.com/stats/players) | ✅页面可达 | chrome124 指纹 200;数据=NBA官方中文包装,结构化增量低;价值在湿乎乎区战术讨论文本(RAG语料,非结构化数据) |
| **BBall-Index**(bball-index.com) | 商业付费 | 球员评级(LEBRON/PAIO等),免费档无API |
| **CBBAnalytics/Hoopsalytics/SkillCorner** | 大学向/商业 | 非NBA主数据源 |
| **加减速/变向逐帧数据** | ❌公开不存在 | Hawk-Eye 25Hz 仅售球队;公开极限=ptstats聚合(Speed/Drives)+本库逐场追踪box;项目内真值路径=自有CV管线(D派生) |

结论:结构化"决策/打法"数据 NBA 官方已是公开天花板(本轮已抓齐);外部平台要么包装同源要么付费。
