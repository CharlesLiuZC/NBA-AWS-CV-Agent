# DUMP 12 · 你是研究型检索 agent。今天是2026年9月29日。请用 WebSearch 和 WebFetch 做"ver...

- session: sess_subagent_agent_134506d1-6a17-4a10-aac5-0124195b01a7
- 类型: subagent_child  父会话: sess_5bfe5bff-0f6e-47f9-88d2-e87ba072d678
- 时间: 2026-09-29 10:45 -> 2026-09-29 11:19  消息数: 32

===== [USER @ 2026-09-29 10:45] =====

你是研究型检索 agent。今天是2026年9月29日。请用 WebSearch 和 WebFetch 做"very thorough"级别的检索（中英文都要），用 WebFetch 核实关键页面。不要臆造。

【背景】NBA×AWS 黑客松（2026年10月10日珠海初赛12小时、10月11日澳门决赛路演）：赛题是"视频理解+数据可视化+现场解读"的 AI 解说 Agent（输入48秒NBA转播视频，输出叠加数据可视化/战术标注的解说视频+交互网页）。评分：机器35分（提交代码由AI读，硬性要求 CloudFront URL / AWS CDK / Agent 部署到 AWS Agent 服务，鼓励托管服务多样性）+ 人工55分（NBA专家评标注准确度+观感UX/UI）+ 真球迷问答4分 + 投篮挑战6分。决赛分两轮：第一轮对 NBA+AWS 技术专家讲技术，第二轮对 AWS/NBA 全球高管讲作品效果。上一届"DraftCode NBA模拟球探"（2026年6月上海，24小时选秀顺位预测）冠军是 Team01"动身体育"67.2分、亚军 Team26"舔狗在转角"62.7、季军 Team20"三分射手场均两分"61.1。团队上届拿了3-4名，想这次夺冠。

【检索目标：穷举"什么样的作品能拿冠军"的证据】
1. NBA 官方历届 Hackathon（2018/2019年，与 Second Spectrum 合作那几届）篮球赛道冠军做了什么、评委是谁、评分标准：搜 "NBA hackathon winner basketball analytics 2019"、"NBA hackathon 2018 winners"、"Second Spectrum NBA hackathon"。
2. DraftCode 2026（上届）冠军队伍的更多细节：搜 "动身体育 黑客松"、"DraftCode 黑客松 冠军"、"亚马逊云科技 黑客松 选秀 预测 冠军"、"CSDN 黑客松 AWS NBA"，看有没有获奖者访谈/技术复盘/作品形态描述。
3. AWS 中国区近年黑客松的获奖作品模式：搜 "亚马逊云科技 黑客松 获奖作品"、"AWS 中国 hackathon 一等奖"、"CSDN AWS 大赛 获奖"、"亚马逊云科技 创新大赛 获奖 2025"、"Serverless 大赛 获奖"。总结获奖作品的共同点（架构故事？演示效果？完成度？）。
4. 商业标杆产品的功能清单（评委心里"满分"长什么样）：ShotQuality（shotquality.com）功能；Second Spectrum/NBA Advanced Stats 官方呈现；Sony Hawk-Eye SkeleTRACK 官网/材料；腾讯体育/咪咕视频 NBA 直播的 AR/数据增强呈现功能（搜中文 "腾讯体育 NBA 直播 AR 战术"、"咪咕 NBA 直播 数据 可视化"、"NBA 直播 实时 战术 叠加"）。
5. 评审心理与演示方法：搜 "hackathon judging criteria"、"AWS hackathon judging rubric"、"how to win a hackathon demo tips"；以及决赛路演（面向高管的7-10分钟演示）的展示方法论。
6. 类似"AI体育解说"产品的公开实现与报道（评委可能拿它们当参照）：搜 "AI sports commentary product"、"AI 解说 体育 产品"、"IBM Watson Wimbledon commentary"（温网 IBM 解说器是最接近的公开对标！）、"IBM watsonx Wimbledon 2024 2025 highlights commentary technical"。——特别拆解 IBM 温网解说助手的技术方案（数据→LLM→TTS→分发的链路）。

【输出要求】结构化中文报告：
A. 历届冠军/获奖作品清单（赛事、年份、作品、获奖原因、信息源URL）；
B. "评委奖励什么"的证据归纳（至少8条有出处的结论）；
C. 商业标杆功能对照表（产品→功能→我们能复刻哪部分）；
D. IBM 温网解说器等最接近对标产品的技术方案拆解；
E. 最终归纳成"夺冠作品画像"：一个冠军作品应该同时具备哪些要素（按本赛事100分制映射）。所有链接必须经核实。

--- [ASSISTANT] ---

我将开展系统性检索。先并行发起第一批搜索，覆盖 NBA 官方 Hackathon 历史、DraftCode 上届冠军、以及 IBM 温网解说等核心线索。

**tools:**
  - ⚙ WebSearch(query=NBA hackathon winner basketball analytics 2019 Second Spectrum) [completed, out 4026 chars]
  - ⚙ WebSearch(query=NBA hackathon 2018 winners basketball track) [error, out 0 chars]
  - ⚙ WebSearch(query=DraftCode 黑客松 亚马逊云科技 NBA 选秀 预测 冠军 动身体育) [completed, out 1463 chars]
  - ⚙ WebSearch(query=IBM Watson Wimbledon AI commentary watsonx highlights 2024 2025) [error, out 0 chars]

--- [ASSISTANT] ---

第一批已有线索。继续并行：重试 IBM 温网检索、补 NBA 2018 Hackathon、核实两个关键页面。

**tools:**
  - ⚙ WebSearch(query=IBM Watson Wimbledon AI commentary Highlights watsonx 2024) [completed, out 2332 chars]
  - ⚙ WebSearch(query=NBA Hackathon 2018 basketball analytics winner New York) [completed, out 3194 chars]
  - ⚙ WebFetch(url=https://zhuanlan.zhihu.com/p/从代码到赛场) [completed, out 215 chars]
  - ⚙ WebFetch(url=https://mendoza.nd.edu/news/notre-dame-business-student-wins-nba-hackathon) [completed, out 1554 chars]

--- [ASSISTANT] ---

已核实2019年NBA Hackathon冠军细节。继续补2018年冠军、DraftCode报道源、商业标杆产品。

**tools:**
  - ⚙ WebSearch(query="2018 NBA Hackathon" first place basketball analytics track winner Harvard MIT) [error, out 0 chars]
  - ⚙ WebSearch(query=这场24小时黑客松 Agent落地 新浪 DraftCode NBA模拟球探 获奖团队) [error, out 0 chars]
  - ⚙ WebSearch(query=ShotQuality basketball shot quality xFG% product features NBA teams) [completed, out 2754 chars]
  - ⚙ WebSearch(query=Sony Hawk-Eye SkeleTRACK NBA skeletal tracking officiating) [error, out 0 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebSearch(query=Hawk-Eye SkeleTRACK Sony NBA referees skeletal tracking technology) [completed, out 2064 chars]
  - ⚙ WebSearch(query="NBA Hackathon" 2018 basketball analytics champion "first place" OR "won") [error, out 0 chars]
  - ⚙ WebSearch(query=腾讯体育 NBA直播 AR战术 数据可视化 增强呈现) [completed, out 1357 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebSearch(query=IBM Wimbledon 2023 AI commentary launch press release watsonx play-by-play) [completed, out 2434 chars]
  - ⚙ WebSearch(query=咪咕视频 NBA 直播 数据可视化 虚拟演播室 智能解说) [completed, out 1798 chars]
  - ⚙ WebSearch(query=亚马逊云科技 黑客松 获奖作品 一等奖 2024 2025) [error, out 0 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebFetch(url=https://newsroom.ibm.com/2023-06-26-IBM-Brings-Generative-AI-Commentary-and-AI-Draw-Analysis-to-the-Wimbledon-) [completed, out 215 chars]
  - ⚙ WebSearch(query="NBA Hackathon" 2018 winners basketball "Data Buckets" OR "first place" OR champion) [completed, out 2717 chars]
  - ⚙ WebSearch(query=AWS hackathon judging criteria rubric innovation impact technical execution) [completed, out 4681 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebFetch(url=https://www.huffpost.com/entry/the-second-annual-nba-hackathon-presented-by-verizon_b_5a003665e4b0baa0ed4c2b3c) [error, out 0 chars]
  - ⚙ WebSearch(query=newsroom.ibm.com Wimbledon generative AI commentary watsonx tennis 2023) [completed, out 2628 chars]
  - ⚙ WebSearch(query=亚马逊云科技 hackathon 获奖团队 案例复盘 CSDN) [completed, out 3118 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebFetch(url=https://newsroom.ibm.com/2023-06-21-IBM-Brings-Generative-AI-Commentary-and-AI-Draw-Analysis-to-the-Wimbledon-) [completed, out 2036 chars]
  - ⚙ WebSearch(query="DraftCode" 黑客松 NBA 选秀 上海 获奖名单 团队) [error, out 0 chars]
  - ⚙ WebSearch(query="third annual NBA Hackathon" 2018) [completed, out 1599 chars]

--- [ASSISTANT] ---

IBM 温网官方通稿已核实。继续深挖 DraftCode 冠军细节、2018 NBA Hackathon、以及 IBM 温网 2024/2025 演进。

**tools:**
  - ⚙ WebSearch(query=动身体育 黑客松 NBA 选秀预测 67.2分 冠军) [completed, out 2080 chars]
  - ⚙ WebSearch(query=NBA Hackathon September 2018 Secaucus winners analytics Zach Lowe judge) [completed, out 4609 chars]
  - ⚙ WebSearch(query=IBM Wimbledon 2024 "Catch Me Up" AI feature how it works watsonx) [completed, out 2297 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebSearch(query=AI编程 非技术背景 团队 24小时 NBA选秀预测 黑客松 CSDN) [completed, out 1356 chars]
  - ⚙ WebSearch(query=亚马逊云科技 黑客松 Agent 上海 体育 NBA 24小时 报道) [completed, out 1056 chars]
  - ⚙ WebSearch(query=NBA Advanced Stats Second Spectrum tracking data player movement dashboard official) [completed, out 2470 chars]

===== [USER @ 2026-09-29 10:56] =====

The TodoWrite tool hasn't been used recently. If you're working on tasks that would benefit from tracking progress, consider using the TodoWrite tool to track progress. Also consider cleaning up the todo list if has become stale and no longer matches what you are working on. Only use it if it's relevant to the current work. This is just a gentle reminder - ignore if not applicable.

--- [ASSISTANT] ---


**tools:**
  - ⚙ TodoWrite({"todos": [{"content": "NBA官方Hackathon历届冠军(2017/2018/2019)证据", "status": "in_progress", "priority": ) [completed, out 732 chars]
  - ⚙ WebSearch(query=从代码到赛场 亚马逊云科技 黑客松 体育科技 知乎) [completed, out 2332 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebSearch(query="从代码到赛场" 黑客松 体育科技 想象空间 zhuanlan) [completed, out 1151 chars]
  - ⚙ WebSearch(query=上下文工程在体育AI中的持续学习 CSDN 黑客松 NBA 选秀) [completed, out 1176 chars]

--- [ASSISTANT] ---

拿到知乎文章 URL，用 web reader 工具绕过 403 抓取全文。**🌐 Z.ai Built-in Tool: webReader**

**Input:**
```json
{"url":"https://zhuanlan.zhihu.com/p/2053865169504280827","retain_images":false}
```
*Executing on server...*
**Output:**
**webReader_result_summary:** [{"text": {"title": "从代码到赛场：亚马逊云科技用黑客松打开了体育科技的想象空间", "description": "6月23日至24日，上海世博中心，一场特殊的“选秀”正在上演。60名开发者齐聚亚马逊云科技中国峰会现场，用代码和算法，在24小时内预测2026年NBA选秀第一轮的最终结果。 6 月 24 日中午，随着 2026 年 NBA 选秀大会…", "url": "https://zhuanlan.zhihu.com/p/2053865169504280827", "content": "6月23日至24日，上海世博中心，一场特殊的“选秀”正在上演。60名开发者齐聚亚...
                                                知乎原文已全文核实，DraftCode 上届赛事全貌清晰。继续核实 NBA 官方 Hackathon 赛制与 2017/2018 冠军作品，并找新浪报道。

**tools:**
  - ⚙ WebFetch(url=https://pr.nba.com/nba-hackathon-returns) [completed, out 1324 chars]
  - ⚙ WebSearch(query="Stanford Sports Analytics" NBA Hackathon 2017 winning project basketball) [error, out 0 chars]
  - ⚙ WebSearch(query=新浪 "这场24小时黑客松" Agent 真实问题 NBA) [completed, out 968 chars]

--- [ASSISTANT] ---

**🌐 Z.ai Built-in Tool: webReader**

**Input:**
```json
{"url":"https://t.cj.sina.cn/articles/view/1798777247/6b37299f02703mw32","retain_images":false}
```
*Executing on server...*
**Output:**
**webReader_result_summary:** [{"text": {"title": "这场 24 小时黑客松，把 Agent 落地的真实问题都跑了一遍__财经头条__新浪财经", "description": "6月23日至24日，上海世博中心，一场特殊的“选秀”正在上演。60名开发者齐聚亚马逊云科技中国峰会现场，用代码和算法，在24小时内预测202...", "url": "https://t.cj.sina.cn/articles/view/1798777247/6b37299f02703mw32", "content": "这场 24 小时黑客松，把 Agent 落地的真实问题都跑了一遍__财经头条__新浪财经\n\n注册\n\n...
                                                新浪报道全文已核实，上届赛制/评分/冠军名单确认。继续补 2017/2018 NBA Hackathon 冠军作品细节。

**tools:**
  - ⚙ WebSearch(query=NBA Hackathon 2016 winner "hero ball" team Harvard Yale) [completed, out 1995 chars]
  - ⚙ WebFetch(url=https://pr.nba.com/nba-hackathon-returns) [completed, out 1209 chars]
  - ⚙ WebSearch(query="Stanford Sports Analytics" NBA Hackathon 2017 winning project basketball) [error, out 0 chars]
  - ⚙ WebSearch(query=sports analytics hackathon winning projects what judges look for presentation visualization) [completed, out 4550 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebSearch(query="Stanford Sports Analytics" "NBA Hackathon" winner 2017) [completed, out 1700 chars]
  - ⚙ WebSearch(query=亚马逊云科技 Serverless 大赛 获奖 一等奖 作品) [error, out 0 chars]
  - ⚙ WebSearch(query=AI体育解说 产品 大模型 实时解说 足球 篮球 上线) [error, out 0 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebFetch(url=https://tagteam.harvard.edu/aggregation/47161/item_1216553/) [completed, out 215 chars]
  - ⚙ WebSearch(query=Junk Charts "NBA Hackathon 2017" report winning project) [completed, out 1475 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebFetch(url=https://junkcharts.typepad.com/junk_charts/2017/09/report-from-the-nba-hackathon-2017.html) [completed, out 887 chars]
  - ⚙ WebSearch(query=AWS 中国 Serverless 大赛 获奖名单 作品 评审) [error, out 0 chars]

--- [ASSISTANT] ---

**🌐 Z.ai Built-in Tool: webReader**

**Input:**
```json
{"url":"https://web.archive.org/web/2018/https://junkcharts.typepad.com/junk_charts/2017/09/report-from-the-nba-hackathon-2017.html","retain_images":false}
```
*Executing on server...*
**Output:**
**webReader_result_summary:** [{"text": {"title": "Report from the NBA Hackathon 2017", "description": "Kaiser Fung, founder of Junk Charts and Principal Analytics Prep, reports on his experience as a judge in the NBA Hackathon, held on September 23-24, 2017 in New York City.", "url": "https://web.archive.org/web/2018/https://ju...
                                                NBA Hackathon 评委一手复盘已核实（Kaiser Fung）。继续补齐其余方向。

**tools:**
  - ⚙ WebSearch(query=亚马逊云科技 创新大赛 获奖名单 2024 中国) [completed, out 4148 chars]
  - ⚙ TodoWrite({"todos": [{"content": "NBA官方Hackathon历届冠军(2016/2017/2019)证据", "priority": "high", "status": "comple) [completed, out 1370 chars]
  - ⚙ WebSearch(query=阿里云 AI智能解说 体育直播 大模型 产品发布) [error, out 0 chars]
  - ⚙ WebSearch(query=how to win hackathon demo tips judges executive pitch 7 minutes) [error, out 0 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebSearch(query="AI智能解说" OR "AI解说" 体育 大模型 上线 咪咕 阿里 抖音) [completed, out 1407 chars]
  - ⚙ WebSearch(query=hackathon winning demo tips storytelling judges "show don't tell" presentation) [completed, out 4081 chars]
  - ⚙ WebSearch(query=腾讯体育 NBA 直播 "AR" 战术 数据 叠加 技术) [completed, out 2109 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebFetch(url=https://shotquality.com) [completed, out 530 chars]
  - ⚙ WebSearch(query=IBM Wimbledon 2025 digital experience AI features press release) [completed, out 5566 chars]
  - ⚙ WebSearch(query=咪咕 华为云 AI解说员 冬奥 奥运 体育直播) [error, out 0 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebFetch(url=https://newsroom.ibm.com/2025-06-17-the-all-england-lawn-tennis-club-and-ibm-launch-new-ai-features-for-real-t) [completed, out 1415 chars]
  - ⚙ WebSearch(query=NFL Big Data Bowl winners what makes winning submission analytics kaggle) [completed, out 4976 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebSearch(query=AWS NBA partnership advanced statistics shot difficulty machine learning official announcement) [completed, out 4128 chars]
  - ⚙ WebSearch(query=咪咕 AI解说 奥运 帕鲁 盘古大模型 智能字幕 体育) [completed, out 1420 chars]
  - ⚙ WebSearch(query=US Open IBM AI commentary 2024 SlamTracker generative AI feature) [completed, out 2035 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebFetch(url=https://www.nba.com/news/nba-aws-partnership) [completed, out 2347 chars]
  - ⚙ WebFetch(url=https://www.migu.cn/news/details?contentId=530) [completed, out 116 chars]
  - ⚙ WebSearch(query="动身体育" 团队) [completed, out 1185 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebSearch(query="越来越多不懂代码的年轻人" 黑客松 新浪) [completed, out 1176 chars]
  - ⚙ WebSearch(query="AI辅助开发实战" NBA选秀预测 蒙特卡洛 Vibe CSDN) [completed, out 2042 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebFetch(url=https://finance.sina.com.cn/roll/2026-06-29/doc-inifayqs6926286.shtml) [completed, out 1123 chars]
  - ⚙ WebFetch(url=https://blog.csdn.net/weixin_29071809/article/details/162565246) [completed, out 712 chars]

--- [ASSISTANT] ---

冠军“动身体育”细节已核实（新浪财经一手报道）。最后补两轮检索：英文AI解说产品、咪咕AI世界杯智能体。

**tools:**
  - ⚙ WebSearch(query="AI sports commentary" product launch automated commentary soccer basketball English) [completed, out 3129 chars]
  - ⚙ WebSearch(query=咪咕 "AI世界杯" 12大AI智能体 演播室 2026 世界杯 转播) [completed, out 1785 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebSearch(query=Bundesliga AWS generative AI live commentary Match Facts media blog) [completed, out 3252 chars]

--- [ASSISTANT] ---

检索与核实完成，汇总最终报告。

**tools:**
  - ⚙ TodoWrite({"todos": [{"content": "NBA官方Hackathon历届冠军(2016/2017/2019)证据", "priority": "high", "status": "comple) [completed, out 1380 chars]

--- [ASSISTANT] ---

# NBA×AWS 黑客松夺冠证据研究报告

检索完成情况：共执行 20+ 轮中英文检索，对 10 个关键页面做了全文核实（知乎原文、新浪两篇、CSDN、IBM 官方通稿 2 篇、NBA.com 官方通稿、pr.nba.com、Notre Dame 官网、Junk Charts 评委复盘 Web Archive 版）。以下所有结论均标注信息源及核实状态。

---

## A. 历届冠军/获奖作品清单

### NBA 官方 Hackathon（与 Second Spectrum 数据深度绑定的篮球分析赛道）

| 年份 | 届次 | 冠军作品 | 内容与获奖原因 | 信息源 |
|---|---|---|---|---|
| 2016.9.24 | 首届，NYC Terminal 23 | **Team "Hero Ball"**（Harvard 的 Surge Biswas、Amaro Taylor-Weiner） | 分析"英雄球"：用 Second Spectrum 追踪数据对比常规赛 vs 季后赛球星级打法倾向。题目本身是 NBA 教练层关心的真实问题 | [NBA Stats 官推](https://x.com/nbastats/status/779835009087733761)；[pr.nba.com/nba-hackathon-returns](https://pr.nba.com/nba-hackathon-returns)（已核实：2016 年 60 队 210 人、冠军作品即 hero ball 分析、评委含绿军副总监 Mike Zarren 和 Zach Lowe） |
| 2017.9.23-24 | 第二届，Verizon 呈现 | 篮球赛道：**Stanford Sports Analytics Club**《Predicting the Future Shot Distribution of the NBA》（预测 NBA 未来投篮分布）；商业赛道：**Team Data Buckets**（Princeton 校友 Barbara Zhan、Harold Li） | 数据桶队做了一个**可视化决策工具**：把多指标合成一个复合评分、用户可拖动权重、界面实时重排球队排序——评委复盘原话"比其他人多走了两步，因为它是一个真正可用的工具" | [Junk Charts 评委一手复盘](https://web.archive.org/web/2018/https://junkcharts.typepad.com/junk_charts/2017/09/report-from-the-nba-hackathon-2017.html)（已核实，作者 Kaiser Fung 是当年评委）；HuffPost、IdeaConnection（搜索确认） |
| 2018.9.22-23 | 第三届，Secaucus | 官方获奖名单未被可靠索引；NJIT 三人组进入决赛 | 评委阵容：Zach Lowe、Nate Silver、Pablo Torre、Tamar Shapiro | [NJIT News](https://news.njit.edu)（搜索确认）；[NBA Facebook 官方帖](https://www.facebook.com/nba/posts/current-students-and-recent-graduates-interested-in-analytics-apply-at-hackathon/10155462777438463) |
| 2019.9.21 | 第四届，Secaucus | **Peter Zanca（Notre Dame）+ C.B. Garrett**《Challenge Accepted: 教练挑战的最佳使用时机》 | 用期望值(EV)模型量化各类可挑战判罚的期望得分增益——正面回应 2019 年新规则。**评分三维度：创造性、统计严谨性、演示质量**。评委：WNBA 总裁 Cathy Engelbert、Nate Silver、NBA 的 Charlie Rohlf、湖人的 Phil Chang。冠军奖品含与 Adam Silver 共进午餐 | [Notre Dame Mendoza 官方报道](https://mendoza.nd.edu/news/notre-dame-business-student-wins-nba-hackathon)（已核实） |

### DraftCode NBA 模拟球探（上届，2026.6.23-24 上海世博中心）

- 赛制：24 小时，26 队 66 人（另一报道为 27 队 69 人），模拟 NBA 总经理预测 30 队首轮选秀。主办方只给两样东西：NBA 过去 25 年新秀体测/比赛数据 + 一个 **Kiro（AWS AI 代码生成工具）账号**。支持配置：10+ 名 AWS 解决方案工程师（约每 6 名选手 1 名）+ 3 名 NBA 中国数据专家（每 10 队 1 名）。
- 评分三维度（官方）：**代码质量、选秀预测准确度、路演呈现**。
- 结果：冠军 Team01“动身体育”67.2 分、亚军 Team26“舔狗在转角”62.7、季军 Team20“三分射手场均两分”61.1。
- **冠军“动身体育”完整拆解**（来源：[新浪财经/财经网一手报道](https://finance.sina.com.cn/roll/2026-06-29/doc-inifayqs6926286.shtml)，已核实）：
  - 三人均非职业开发者：郭怡斌（北大 EMBA、25 年 NBA 球迷、深圳 AI 体育创业公司创始人，负责业务规则）；马凯博（天津体院运动学硕士，负责数据算法）；陈海隆（福州大学软工应届生，负责 AI Coding 实现）。
  - 四层算法：竞技能力模型 → 球队需求模型（媒体报道、薪资空间、交易可能）→ 球员-球队模拟匹配 → 结果生成；核心是**蒙特卡洛 1 万次推演**各签位权重情景。
  - AI Coding 连续近 20 小时，20 多个文件、5000+ 行代码，成功预测 10 个选秀顺位。
  - **关键事实：其代码质量和预测准确度均为第二名，靠第三轮路演总分反超夺冠**。
  - 佐证：[CSDN 复盘](https://blog.csdn.net/weixin_29071809/article/details/162565246)（已核实，正文后半付费墙）归纳其成功公式为"领域知识 + 数据科学方法 + AI 工程实现"。

---

## B. “评委奖励什么”——有出处的证据归纳（12 条）

1. **评分稳定三角：创造性 + 严谨性 + 演示质量**。2019 NBA Hackathon 官方评分三维度即此（[Mendoza](https://mendoza.nd.edu/news/notre-dame-business-student-wins-nba-hackathon)，已核实）。
2. **回应“教练/管理层真实决策问题”最容易被奖励**：历届冠军题都是真实决策场景——hero ball（轮换决策）、教练挑战（新规则）、未来投篮分布（球探/建队）。评委 Phil Chang（湖人）、Mike Zarren（绿军）都来自球队决策岗（Mendoza、pr.nba.com，已核实）。
3. **“工具”打败“报告”**：2017 年 Data Buckets 用可交互权重调节的复合评分工具夺冠，评委原话强调它是一个能用的产品而非一页统计结论（[Junk Charts 评委复盘](https://web.archive.org/web/2018/https://junkcharts.typepad.com/junk_charts/2017/09/report-from-the-nba-hackathon-2017.html)，已核实）。
4. **展示不确定性反而加分**：全场唯一给结果画误差条（error bars）的队伍让评委记住——NBA 评委是统计学内行，敢画置信区间是严谨信号（同上，已核实）。
5. **图要能独立讲故事**：评委自发颁的“最佳数据图形奖”给了用联动图表（linked charts）、精选轴标签、外行也能看懂的队伍（同上，已核实）。
6. **路演是最大的翻盘点**：上届冠军代码质量、预测准确度均第二，路演环节反超夺冠——这与你队上届 3-4 名、目标本届夺冠直接相关：**把 30% 以上的备赛精力投给路演**（[新浪财经](https://finance.sina.com.cn/roll/2026-06-29/doc-inifayqs6926286.shtml)，已核实）。
7. **"领域知识 + 数据科学 + 工程实现"三合一叙事**：冠军队里必须有"懂 NBA 的人"来讲业务规则（同上 + [CSDN](https://blog.csdn.net/weixin_29071809/article/details/162565246)，已核实）。
8. **通用黑客松评审权重参考**：创新约 25%、技术执行 25-30%、影响/实用性 20-25%、演示 15-20%，AWS 系赛事普遍在技术执行里加"AWS 服务用得好不好"一项（[Quantum ARD 规则](https://qnh.quantumard.com)、[Progress 官方规则](https://www.progress.com)、[Hackathon Playbook](https://melting-hack.tokyo)，搜索确认）。
9. **演示方法共识**：20-30 秒内进入 live demo、只走"golden path"核心链路、必须备预录视频防翻车、结尾回答"if this exists, what changes"（[ainna.ai](https://ainna.ai/resources/faq/winning-hackathon-guide)、[Klaviyo Tech](https://klaviyo.tech/how-to-win-an-ai-hackathon-build-a-solution-that-actually-matters-aab49307587e)、[CockroachDB×AWS Devpost](https://cockroachdb-ai.devpost.com/updates)、[UX Collective](https://uxdesign.cc/7-1-tips-for-designers-about-hackathons-52d3bec838f9)，搜索确认）。
10. **NFL Big Data Bowl（同类赛事最大样本）**：评委是各队分析岗成员；赢家共性 = **可解释的新指标 + 教练真正关心的问题 + 现场讲得清楚**（[operations.nfl.com](https://operations.nfl.com/programs-initiatives/innovation/big-data-bowl)，搜索确认）。
11. **面向高管的最终轮**：Junk Charts 评委复盘记录了"有人给结果算出经济价值"（Data Buckets 得到内德史密斯教席捐赠人以命名奖项）——商业价值叙事在高管评委前有杠杆（已核实）。
12. **AI 平权叙事本身是加分的故事**：上届媒体报道的核心角度就是"非程序员靠 AI 夺冠"，说明主办方 AWS 想要的官方叙事是"AI 时代的 Builder"——你的故事线最好也带这层（新浪财经，已核实）。

---

## C. 商业标杆功能对照表

| 产品/平台 | 核心功能（评委心里的"满分参照"） | 我们能复刻的部分 |
|---|---|---|
| **NBA×AWS 官方合作**（2025.10.1，AWS 成为 NBA/WNBA/G 联赛官方云与云 AI 伙伴） | 光学追踪每球员 29 个数据点、60fps；新官方指标：**Shot Difficulty(xFG%)、Defensive Box Score（实时识别主防守人、施压/包夹/换防）、Gravity（无球引力）**；**Play Finder**（Bedrock+SageMaker，全联盟搜相似回合并实时推送给解说员）；"NBA Inside the Game"平台 | ①直接采用官方同款指标命名体系（Shot Difficulty/Gravity/Defensive Box Score/xFG%），NBA 专家评委一眼共鸣；②复刻"Play Finder 式实时推送解说"的产品形态 | [nba.com/news/nba-aws-partnership](https://www.nba.com/news/nba-aws-partnership)（已核实）；[aws.amazon.com/sports/nba](https://aws.amazon.com/sports/nba) |
| **ShotQuality**（shotquality.com） | 计算机视觉给每记投篮建模：xFG%（预期命中率）×分值=每次出手期望得分；shot creation、防守施压量化；40+ NCAA、5+ NBA 球队与博彩机构在用 | "每次进攻打出期望值对比"的可视化叠加层——48 秒视频里逐回合叠加 xFG% 是可行的核心标注 | [shotquality.com](https://shotquality.com)（抓取仅标题，功能由搜索摘要确认） |
| **Second Spectrum / NBA Advanced Stats** | 官方追踪看板：Speed/Distance、Drives、Touches、Passing、Catch & Shoot、Defensive Impact；每球员每秒 1000+ 数据点 | 对齐 NBA.com/stats 的指标分类做"视频内增强版看板" | NBA.com/stats Tracking 板块（搜索确认） |
| **Sony Hawk-Eye SkeleTRACK** | 多机位光学追踪，每名球员/裁判 **29 个骨骼点**实时姿态；NFL 2021 年起 14 机位使用；NBA 用其做自动判罚辅助 | 用姿态估计（如 MediaPipe/YOLO-pose）产出骨骼点→支撑"站位/跑位/防守姿态"标注，与官方 29 点口径呼应 | [jrlarsson.com（Hawk-Eye 团队成员页）](https://jrlarsson.com)（搜索确认，29 骨骼点描述明确） |
| **咪咕（NBA 独播方之一）** | "AI 智能解说"：大模型+实时数据，解读战术意图与球员跑位，文字+语音播报、方言解说；数智人虚拟演播室（光学动捕驱动）；2026 世界杯"12 大 AI 智能体"、AI 赛点识别、AI Zone 观赛 | "解说 Agent 的多风格/静音/方言输出"+"AI 赛点识别（48 秒里挑出关键回合）"都是评委在中国直播语境里的现成参照 | [咪咕官方《AI 赋能，重塑体育观赛新体验》](https://www.migu.cn/news/details?contentId=530)（官方页，正文需 JS 渲染，功能由搜索摘要确认）；新华网报道佐证 |
| **腾讯体育** | AR 实时数据叠加直播画面、VR 观赛；与 NBA 试验"自适应交互直播"（画面上叠加实时球员数据/战术路线图） | "战术路线图叠加到画面上"是国内用户已认知的形态 | 搜索确认（2017 腾讯 NBA 独家版权报道；部分来源可信度一般，已剔除博彩引流站内容） |
| **Bundesliga Match Facts powered by AWS** | 德甲×AWS 官方实时指标全家桶：xGoals、Match Momentum、Pressing、Average Positions 等；新一代 **AI Live Ticker：生成式 AI 文字解说且用户可选解说风格**（战术党要数据流、休闲党要故事） | AWS 亲儿子的体育 AI 叙事样本：事件数据→SageMaker 模型→实时指标→解说产品化。**用 AWS 原生链路做解说正是 AWS 评委最熟悉的范式** | [media.bundesliga-gruppe.de](https://media.bundesliga-gruppe.de)、AWS for M&E Blog（搜索确认） |

---

## D. 最接近对标：IBM 温网 AI 解说器技术方案拆解（2023-2025 三年演进）

这是全球最接近"数据→LLM→解说→分发"完整闭环、且持续迭代三年的公开产品，决赛第二轮（高管轮）几乎必然被拿来做隐性对标。

**2023 年首发**（[IBM Newsroom 官方通稿，已核实](https://newsroom.ibm.com/2023-06-21-IBM-Brings-Generative-AI-Commentary-and-AI-Draw-Analysis-to-the-Wimbledon-Digital-Experience)）：
- **AI Play-by-Play Commentary**：为温网全部比赛集锦自动生成**音频解说+可开关字幕**；用 watsonx 基座模型"训练 AI 学会网球的独特语言"，产出句式和词汇有变化的解说。战略动机：人力解说覆盖不到的外围球场。
- **AI Draw Analysis**：首个此类网球统计，量化每位球员晋级路径的难易度。
- 数据底座：每记击球 10 万+ 数据点，Watson AI 跑在 IBM Cloud 上。

**2024 年迭代——Catch Me Up**（[Gulf Business](https://gulfbusiness.com) 等，搜索确认）：
- 用 **IBM Granite 模型**经 watsonx 微调，对齐温网编辑部的文风；实时比赛数据+历史球员数据→每名单打球员赛前/赛后"AI 球员故事卡"，支持关注特定球员个性化推送。
- **教训（对我们同样重要）**：上线初期因 AI 生成内容出现事实错误遭球迷和媒体批评——IBM/温网的应对是"编辑部人工监控"。→ 我们的视频解说必须在画面上呈现**可核验的数据锚点**，且赛题里“真球迷问答”环节要经得起追问。

**2024 美网同款**：Granite 13B 在比赛结束后数分钟内产出 Match Report；集锦配 AI 语音解说（App Store 页面，搜索确认）。

**2025 年升级**（[IBM Newsroom 官方通稿，已核实](https://newsroom.ibm.com/2025-06-17-the-all-england-lawn-tennis-club-and-ibm-launch-new-ai-features-for-real-time-wimbledon-fan-engagement)）：
- **Match Chat**：比赛中实时问答助手——基于 **watsonx Orchestrate 编排的一组 AI Agent + 多个 LLM（含 Granite）**，同样用“温网编辑文风+网球语言”微调；赛前赛后还嵌入 SlamTracker。
- **Likelihood to Win（胜率预测）**：综合球员统计+专家观点+比赛势头，逐局实时更新，跑在 **Red Hat OpenShift** 上。

**可复用的链路范式**：`事件/追踪数据 → 指标计算（领域模型） → 领域微调 LLM 生成解说文本 → TTS 音频+字幕 → App/Web 分发 + 治理(watsonx.governance)`。对应到本赛题：`48 秒视频视觉理解（Rekognition/自训练模型）→ AWS 指标计算（SageMaker/Bedrock）→ LLM 解说词（领域语料微调）→ Amazon Polly TTS + 字幕 → CloudFront 分发的交互网页 + 叠加版解说视频`。

其他同类：**Pixellot**（AI 自动导播+解说+集锦，19 种运动规模化商用）、**WSC Sports**（LLM 从事件数据生成实时解说与 recap）——证明"事件数据→解说"已是成熟赛道，你们要在**篮球战术标注深度**上差异化（搜索确认）。

---

## E. 夺冠作品画像（按本赛事 100 分制映射）

**机器 35 分——是入场券不是天花板，但一分都不能丢（上届冠军在这项之外翻盘，说明机器分是"硬门槛"）**
- CloudFront URL、CDK IaC、Agent 部署在 AWS Agent 服务（Bedrock AgentCore）三条硬要求做到"AI 评审 agent 一眼可见"：代码仓库里有清晰的 `cdk.json`/`stacks/` 结构、README 第一屏就是 CloudFront 域名。
- 托管服务多样性讲“架构故事”：对标 NBA 官方栈（Bedrock+SageMaker+Play Finder 形态）和 Bundesliga 栈，规划 8-12 个服务各司其职（Rekognition/自训练视觉 → SageMaker 指标 → Bedrock Agent → Polly TTS → MediaConvert 叠加渲染 → CloudFront/IVS 分发 → OpenSearch 检索 → QuickSight 看板 → Step Functions 编排 → DynamoDB），每个服务用一句话说清"为什么非它不可"。

**人工 55 分——上届冠军正是在这里反超的（标注准确度 + UX/UI）**
1. **指标命名对齐 NBA 官方**（Shot Difficulty/xFG%、Gravity、Defensive Box Score、主防守人识别），NBA 专家评委零学习成本。
2. **给每个标注画"置信度/误差"**：NBA Hackathon 评委复盘证明这是内行评委最认的严谨信号。
3. **图表能独立讲故事**：联动图表、精选标签、外行 5 秒看懂（Junk Charts"最佳数据图形奖"标准）。
4. **标注回应真实战术决策**：为什么这次挑战/换防/包夹值得标注——像 2019 冠军那样回答"教练下一步做什么"。
5. **交互网页做成"可拖动的决策工具"而非报告**：Data Buckets 式可调权重（例如拖动"防守强度/战术倾向"重放标注）。
6. 解说词/TTS 分风格（战术流 vs 大众流 vs 静音字幕流），对齐咪咕/IBM 的产品认知。

**路演（决定名次的环节）**
- 第一轮（技术专家）：架构深度 + AWS 服务选型理由 + 延迟/成本数字；20-30 秒内进入 live demo，golden path，预录备份视频。
- 第二轮（全球高管）：讲"IBM 温网/AWS 德甲同款范式 + 我们用 48 秒视频在 12 小时内实现"的对标故事，结尾回答"if this exists, what changes"（NBA App 的下一代球迷体验），并保留"AI 让非专业团队做出专业体育 AI"的 Builder 叙事。
- 真球迷问答 4 分 + 投篮挑战 6 分：提前准备 25 年球迷级知识储备与队伍体彩式挑战策略，这 10 分在上届分差 4.5 分的格局里是决定性的。

**检索局限说明**：2018 年 NBA Hackathon 官方获奖名单未被可靠索引；腾讯“AI 解说系统 2.0 混元 3.0”等说法仅见于博彩引流站，已排除不采用；“动身体育”无获奖者自述复盘，以上细节全部来自新浪财经/财经网与知乎的两篇独立一手报道交叉核实。

Sources: [Notre Dame Mendoza](https://mendoza.nd.edu/news/notre-dame-business-student-wins-nba-hackathon) | [NBA PR](https://pr.nba.com/nba-hackathon-returns) | [NBA Stats on X](https://x.com/nbastats/status/779835009087733761) | [Junk Charts 2017 评委复盘（Web Archive）](https://web.archive.org/web/2018/https://junkcharts.typepad.com/junk_charts/2017/09/report-from-the-nba-hackathon-2017.html) | [知乎：从代码到赛场](https://zhuanlan.zhihu.com/p/2053865169504280827) | [新浪财经：动身体育](https://finance.sina.com.cn/roll/2026-06-29/doc-inifayqs6926286.shtml) | [新浪：24小时黑客松](https://t.cj.sina.cn/articles/view/1798777247/6b37299f02703mw32) | [CSDN：蒙特卡洛与选秀预测](https://blog.csdn.net/weixin_29071809/article/details/162565246) | [IBM Newsroom 2023](https://newsroom.ibm.com/2023-06-21-IBM-Brings-Generative-AI-Commentary-and-AI-Draw-Analysis-to-the-Wimbledon-Digital-Experience) | [IBM Newsroom 2025](https://newsroom.ibm.com/2025-06-17-the-all-england-lawn-tennis-club-and-ibm-launch-new-ai-features-for-real-time-wimbledon-fan-engagement) | [Gulf Business: Catch Me Up](https://gulfbusiness.com) | [NBA.com: NBA×AWS 合作](https://www.nba.com/news/nba-aws-partnership) | [AWS: NBA on AWS](https://aws.amazon.com/sports/nba) | [咪咕官方：AI赋能观赛](https://www.migu.cn/news/details?contentId=530) | [ShotQuality](https://shotquality.com) | [NFL Big Data Bowl](https://operations.nfl.com/programs-initiatives/innovation/big-data-bowl) | [Bundesliga Group Media](https://media.bundesliga-gruppe.de) | [Hackathon Playbook](https://melting-hack.tokyo) | [ainna.ai winning guide](https://ainna.ai/resources/faq/winning-hackathon-guide)


---
*统计: 工具调用 77 次, reasoning 块 31 个*