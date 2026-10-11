# NBA 官方数据知识库 · 完整包（2026-10-07）

> NBA×AWS 黑客松 · 火箭(1610612745) vs 独行侠(1610612742) · 10-10 珠海初赛解说数据底座。
> 双官方源:NBA 美国官方(stats.nba.com + cdn.nba.com,80 数据集全 HTTP 200)+
> NBA 中国官方(api.nba.cn inside,官方 Gravity/xFG/Leverage)。

## 一、分层纪律（Agent 使用规则）

| 层 | 目录 | 谁用 | 说明 |
|---|---|---|---|
| **digest/** | 本包根 | **解说/分析 Agent 直读** | 两队过滤+核心列精选+行式 dict,每文件 3-30KB,入口=DIGEST_INDEX.md |
| longform/ | nba_stats_local/ | 检索/全量分析 | 联盟全量拍平 CSV(含语义化投篮分区表头) |
| raw/ | nba_stats_local/ | 程序重放/审计 | 单行原始 JSON+manifest.jsonl(source_url+retrieved_at 可复核),LLM 勿直读 |
| nba_cn/ | 本包根 | 官方引力/xFG/LVG | NBA 中国官网全套(赛季三榜×3口径/280天索引/4场交锋逐投xFG/88份逐球员档案) |

## 二、验收结论（2026-10-07，含历史扩容）

- NBA 美国官方:**152 个数据集 HTTP 200**=当季 80 + 2020-21..2024-25 五季历史 70
  (base/advanced/追踪9类/hustle/clutch/投篮分区 逐季联盟级)+护框 Rim/3P 档
- NBA 中国官方:**2099 天全量台账(2020-10-01→2026-06-30)**+全 6 口径三榜+
  **HOU-DAL 交锋史 25 场**(2020-21→2025-26 每季 3-5 场,比分全覆盖)
- digest 层 26 文件;模拟解说问答仅靠 digest 即答
- 2026 选秀(用户仓库 AWS-NBA-Draft-Hackathon,MIT):预测板 30 签+71 新秀 NCAA+
  M_market/physical/news 分数;现役匹配 5 人;**原始体测/联合试训在私有 xlsx 未随仓库公开,
  用户提供后可合入真值**(字段 schema 见该仓库 ability.py)
- **NBA 官方选秀史+联合试训(R7)**:`drafthistory` 全史 8434 行(**1947→2026 八十年**) +
  `draftcombinestats` 2001-2026 ×26 年 47 字段(裸高/体重/臂展/摸高/体脂/手长手宽/
  原地+助跑弹跳/禁区灵敏/3-4 场冲刺/卧推/15点投篮)——现役 38 人 join 结果:
  **28 人有官方选秀记录、26 人有真实体测**(KD 臂展 7'4.75"/摸高 9'2",亚当斯 7'4.5",
  弗拉格 7'0";申京/卡佩拉/博格丹等国际球员未参加试训属正常),digest/draft_and_combine_current.json
- 4 场 25-26 交锋 gameId:0022500160/0022500356/0022500491/0022500701,双源互证一致
- 2026-27 名单 HOU 18/DAL 20,与 ESPN 附件 38 人表一致

## 三、指标覆盖（附件《NBA解说数据》§4 对照）

回合节奏/进攻负荷(USG/Touches/持球时间)/突破/禁区威胁/投篮来源(接球投/持球投/底角三分)/
移动(距离/速度)/传球/篮板对抗/防守干扰/护框(Rim)/末节关键时段(L5±5)/阵容净值/
官方投篮难度 xFG%/官方引力/官方胜负影响 —— 全部落库,明细见 digest/DIGEST_INDEX.md。

数据边界(附件已注明):加速度峰值/起跳高度/地面反作用力/关节力矩等不公开,未采集不伪造。

## 四、口径

- 赛季榜+追踪+hustle+clutch+分区:2025-26 常规赛(最近完整赛季)
- 季前赛 2026-27:ps27_*(10-10 比赛日参考)
- 官方 Gravity/xFG/LVG:api.nba.cn(2025-26 RS,另有 PO 与 2026-27 Preseason 在 nba_cn/season/)

## 五、话语纪律(AGENTS.md 摘要)

O观测/D派生/S情景/F官方 先标类型再说话;`official_*` 三件=F官方(可直接引用);
自研指标严禁冒名官方 Gravity/xFG。

## 六、复跑与更新

```
# NBA 中国官方(全量 ~6min)
D:/anaconda3/python.exe tools/fetch_nba_cn.py
# NBA 美国官方主轮(~3min) → data/nba_official/nba_stats_local/
#   环境:NBA_FETCH_OUT=<目录> python tools/aws_fetch_nba_stats/aws_fetch_entry.py
# 补齐(clutch/分区/季前/名单) → 同目录
python tools/aws_fetch_nba_stats/fetch_extra.py
# digest 重建(数据更新后)
python tools/aws_fetch_nba_stats/build_digest.py
```

通道要点(2026-10 实证):必须 curl_cffi impersonate=chrome124(Akamai 黑洞 python 指纹
与 AWS 数据中心 IP);stats.nba.com 全参数模板含 ISTRound;追踪端点=leaguedashptstats;
逐场 box/pbp=cdn.nba.com liveData(Referer 挂比赛页)。详见
docs/2026-10-07-NBA官方数据爬取任务书-AWS通道.md。

## 七、目录清单

```
digest/            22×json + DIGEST_INDEX.md(Agent 直读层)
nba_stats_local/   REPORT.md(80/80 验收) manifest.jsonl raw/ longform/
nba_cn/            season×10 games×280 houdal/(matchups+player_ids)
                   game_shots×4 game_def×4 gpshot×88 summary×5 manifest.jsonl
tools/             fetch_nba_cn.py + aws_fetch_nba_stats/(crawler/entry/extra/digest/submit+TASK.md)
docs/              规格书(通道实证+破解记录+合同)
```
