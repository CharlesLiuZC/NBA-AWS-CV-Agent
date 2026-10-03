---
domain: B_gameday
source: 本项目比赛日管线
url: 
license: 本项目原创
title: 10.10 火箭@独行侠 资料包总索引
---

# 10 月 10 日 火箭 @ 独行侠 —— 比赛日资料包总索引

> 目标: 48 秒现场解说。本包聚合四场交锋数据、两队球员卡、解说语料与音视频资产。

## 1. 赛季交锋（25-26, 2-2）

| 文档 | 场次 |
|---|---|
| houdal_20251104.md | 火箭 110-102（丰田中心） |
| houdal_20251207.md | 独行侠 122-109（美航中心） |
| houdal_20260104.md | 独行侠 110-104（美航中心, KD 34分 demo 场） |
| houdal_20260201.md | 火箭 111-107（丰田中心） |

每篇含: 官方战报 + 两队全部球员数据表（得分/篮板/助攻/命中/三分/±）。

## 2. 两队球员卡（× 24-25 场均数据 × 中文名）

- team_HOU_players.md — 教练 Udoka, 18 人（KD/申京/阿门/亚当斯…）
- team_DAL_players.md — 教练 Kidd, 20 人（戴维斯/弗拉格/欧文…）
- 风格画像: processed/seed/team_styles.md（HOU=防守身体流/篮板海+KD 单打; DAL=防守长度/内线双塔）

## 3. 解说与音视频资产

| 资产 | 位置 | 状态 |
|---|---|---|
| CCTV 全场中文解说 MP4（01/04 交锋） | 本地 videos/ + **OSS kb/gameday_1010/** | 上传中 |
| 中文 ASR 逐字稿 | processed/asr_zh/ | 转写中 |
| YouTube 交锋视频索引 | youtube_houdal_index.md（4 场） | ✅ |
| 2005 季后赛 R1G1 英文转写（历史交锋） | processed/yt_commentary/ | ✅ |
| B站中文解说评论 57 篇 | processed/bili_search_harvest/ | ✅ |
| 战术规则/术语 | processed/nba_rules/ + seed/rules_tactics.md | ✅ |

## 4. 48 秒解说素材结构建议（生成脚本用）

1. **0-10s 开场**: 当前赛季语境（两队 25-26 定位: 火箭西部前列 vs 独行侠重建中+弗拉格元年）
2. **10-25s 交锋史钩子**: 四战 2-2, KD 与戴维斯的球星对位, 01/04 之战 KD 34 分
3. **25-40s 战术看点**: 火箭篮板海+申京策应 vs 独行侠换防长度+双塔; Udoka vs Kidd 教练博弈
4. **40-48s 收尾**: 弗拉格主场表现 / 火箭客场冲击（风格槽位可切换: Breen 式克制爆点 / 徐静雨式人物叙事）

## 5. 数据补充入口

- 结构化: kg/game_commentary_map.csv（交锋 gameId 映射）+ KG 节点（team:HOU/DAL 全属性）
- 规则速查: seed/rules_tactics.md（24 秒/三秒/砍鲨→战术因果）
