# NBA 官方数据爬取任务书 · AWS 通道（TASK.md）

> 2026-10-07 颁布。执行环境:AWS us-east-1 SageMaker TrainingJob(ml.m5.xlarge)。
> 大脑:Bedrock Claude Sonnet 4.6(`global.anthropic.claude-sonnet-4-6`)。
> 完整规格与背景见仓库 `docs/specs/2026-10-07-NBA官方数据爬取任务书-AWS通道.md`。

## 1. 背景与目标

NBA×AWS 黑客松(珠海初赛 2026-10-10):分析 **休斯顿火箭(TeamID 1610612745) vs 达拉斯独行侠(TeamID 1610612742)**。
解说数据线需要 NBA 官方的**投篮难度/球员引力/关键度数据流**与**球员追踪统计**(来源:队友《NBA解说数据》对话包的指标表):

| 解说指标 | NBA官方字段 |
|---|---|
| 比赛节奏 | Pace、Possessions |
| 进攻负荷 | USG%、Touches、Time of Possession |
| 突破压力 | Drives、Drive FGA/PTS/Passes |
| 禁区威胁 | Paint Touches、Rim FGA、Restricted Area FG% |
| 投篮来源 | Catch-and-Shoot、Pull-Up、Corner 3 |
| 移动能力 | Distance、Avg Speed |
| 传球创造 | Passes、Potential Assists、Secondary Assists |
| 失误风险 | TOV%、Live-ball TO、Points off TO |
| 篮板对抗 | OREB%/DREB%、Contested REB、Box Outs |
| 防守干扰 | Contested Shots、Deflections、Charges Drawn |
| 护框 | Opp FG% at Rim、Blocks |
| 末节 | Clutch scoring/FG%/TO |
| 阵容 | On/Off、Lineup Net Rating |

**本机(大陆)实测封控**:`stats.nba.com` TCP 超时;`cdn.nba.com` Akamai Access Denied。
NBA 中国官网(`api.nba.cn` inside 系列)本机免签可通,已在本地爬取,不在本任务范围。

## 2. 任务范围

赛季口径:**2025-26 常规赛**(最近完整赛季;若两队季后赛相遇,一并抓 Playoffs)。

- **赛季级(联盟全量拉回,本地过滤两队)**:
  `leaguedashplayerstats`(Base/Advanced)、`leaguedashteamstats`(Base/Advanced/FourFactors)、
  `leaguedashplayerptmeasure × {Drives,SpeedDistance,CatchShoot,PullUpShot,Passing,Touches,Possessions,Defense,Rebounding,Efficiency}`、
  `leaguedashteamptmeasure × 同上`、`leaguehustlestatsplayer`、`leaguedashptdefend`(Overall)、
  `leaguedashplayerclutch`、`leaguedashlineups`(Advanced)、`leaguegamelog`(RS+Playoffs,定位交锋)、
  `commonteamroster`(两队)、`commonallplayers`。
- **逐场(HOU-DAL 全部交锋,常规赛 4 场左右,由 leaguegamelog 自动发现)**:
  `boxscoretraditionalv2`、`boxscoreadvancedv2`、`boxscoreplayertrackv2`、`boxscorehustlev2`、
  `playbyplayv2`、`shotchartdetail`(每队每场)、cdn.nba.com liveData(boxscore+playbyplay JSON 备份)。

## 3. 传输层纪律(两轮实证)

- **实证①(本机大陆)**:stats.nba.com TCP 超时;cdn.nba.com Akamai 拒。
- **实证②(us-east-1 + urllib)**:仍然超时/403 → **Akamai 按 TLS 指纹(JA3)拒 python 客户端**,
  与 IP 无关。上届"官方 Kiro 一爬就出"的本质=浏览器指纹。
- 对策(已内置):容器启动时 pip 装 `curl_cffi`,`crawler.fetch_one` 走
  `requests.get(url, headers=..., impersonate="chrome124")` Chrome 指纹;urllib 仅兜底。
- headers 基线(社区实证,curl_cffi 之上叠加):

```
User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/129.0.0.0 Safari/537.36
Referer: https://www.nba.com/stats/
Origin: https://www.nba.com
Accept: application/json, text/plain, */*
x-nba-stats-origin: stats
x-nba-stats-token: true
```

## 4. Claude(Sonnet 4.6)职责

`aws_fetch_entry.py` 的 P3 修复循环会把失败数据集(http 状态/错误片段/响应前 500 字符)交给你:
1. 出补丁:`replace_url`/`update_params`/`update_headers`/`skip`(JSON schema 见 entry 的 SYSTEM_PROMPT);
2. 复杂端点(v2↔v3 命名漂移、返回结构变化)可写 `code_patch` python 脚本(`def run(out_dir)`);
3. 不确定的端点宁可 `skip` 并在 note 说明,不许伪造数据;空值保留为空。
纪律:**数据真实性 > 覆盖率**。所有原始响应必须落 `raw/`,可复核。

## 5. 输出合同

根目录 `/opt/ml/output/data/nba_stats_fetch/`(SageMaker 自动上传 S3
`s3://nba-hackathon-766815611718-team41/awsbatch/nba_stats_fetch/_out/`):

- `raw/<dataset>.json` — 原始响应(逐数据集)
- `longform/<dataset>.csv` — resultSets 主表拍平
- `longform/houdal_tracking_longform.csv` — 附件推荐长表(两队行 → 每指标一行):
  `season,season_type,game_date,game_id,team_id,team_name,player_id,player_name,minutes,metric_name,metric_value,source_url,retrieved_at`
- `manifest.jsonl` — 每请求 `{dataset,group,source_url,http_status,ok,n_rows,error,retrieved_at_utc}`
- `claude_sessions.jsonl` — 修复循环全程记录(prompt/补丁/usage)
- `REPORT.md` — 验收报告(数据集成功率/交锋清单/长表行数/Claude 干预轮数)
- `network_probe.json` — P0 探针(证 us-east-1 可达性,对比本机封控)

## 6. 验收标准

1. `network_probe.json` 两条均 HTTP 200;
2. 赛季级数据集 ≥90% ok(端点下线被 skip 的除外,须在 REPORT 注明);
3. 交锋发现 ≥4 场(以 leaguegamelog 为准),每场 box/track/hustle/shotchart/pbp 齐;
4. `houdal_tracking_longform.csv` 两队球员全覆盖(各≈轮换 9-10 人起);
5. 全部产物经 SageMaker 自动上传到 S3 _out/ 前缀。
