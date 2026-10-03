# HERMES_CLOUD_PLAN.md — 腾讯云 Hermes 服务器运用方案（基于赛事定位）

> 版本：v1.0 ｜ 2026-10-03 ｜ 前置：标注链路已落老服务器（1.14.209.83，见 Handoff+对话记录.md），**Hermes 不复制该链路**
> 服务器：腾讯轻量「Hermes Agent-lVqW」｜ 广州四区 ｜ 203.195.197.190 ｜ 2C2G+1.9G swap ｜ 50G 盘剩 36G ｜ 带宽 4Mbps/300GB月
> SSH：`ssh -i "/d/密匙/Hermes.pem" ubuntu@203.195.197.190`
> 到期：2026-11-03（覆盖初赛+决赛，够用）

---

## 0. 一句话定位

**评分交付物全部在 AWS（CloudFront/CDK/AgentCore，us-east-1），Hermes 是"备赛工厂 + 决赛弹药库"**——
在 AWS 账号到手前的空窗期（今天~10-8）把语义层 Agent、知识库 RAG、数据闭环先在 Hermes 上开发迭代起来，账号一到平移 AgentCore；之后长期作为数据收割、平台哨兵、进度督导的永不停机节点。

**推论（为什么不能把服务搬上去评分）**：机器 35 分三必须全是 AWS 指标；评委验的是 AWS 托管服务多样性。腾讯云进评分链路=白给。路演最多以"工程效率实践"一句带过。

## 1. 赛事倒排（今天 10-03 → 10-10 初赛）

| 时间 | 赛事节点 | Hermes 该干的活 |
|---|---|---|
| 10-04~08 | AWS 账号邮件发放、全真模拟环境 | P1：KB RAG 上线 + 语料收割 cron + 微信日报（见 §3） |
| 10-06~08 | 账号到手后配 Bedrock/AgentCore | P2：语义层 Agent 在 Hermes 迭代成熟 → 平移 AgentCore |
| 10-09~10 | 初赛备战；10-10 18:00 发考试视频、20:00 硬截止 | P3：哨兵+看板+陪练；比赛日 Hersmes 只做辅助（语料检索/倒计时），计分链路全在 AWS |
| 10-11 | 澳门决赛路演 | 看板快照、问答陪练沉淀的 Q&A 弹药 |

## 2. 六大角色（按价值排序）

### R1 Agent 开发试验田 → AgentCore 平移（最高价值）
比赛硬指标"Agent 上 AgentCore"。我们的 Agent=语义层（事件识别+解说生成+KB 检索）。
Hermes 本身就是 Nous Research 的 Hermes Agent 运行时（tool-calling、skills、记忆、cron、沙箱，已配 DeepSeek API）——**空窗期不等人**：
- 在 Hermes 上迭代 agent 的工具集（事件库检索、KB RAG、特征查询）、prompt/SOUL 人设、评测脚本
- 用 DeepSeek 跑通全部逻辑与评测，账号到手后同一套逻辑换 Bedrock `us.anthropic.claude-sonnet-4-6` / AgentCore 运行时
- 产出物：agent 代码 + 评测集 + prompt 库，全部 git 回私有 repo

### R2 知识库 RAG 服务端（kb.charlesliuzc.cloud）
本地 knowledge_base 8.7G，**核心资产仅 ~600MB**：vectors.npy 335M（≈84k 向量）+ chunks.jsonl 83M + corpus.jsonl 57M + lightrag_data 123M + kg 5M（models/ 6.4G 不搬）。
- systemd 起 KB API（numpy/faiss-cpu 余弦检索，2C 毫秒级；LightRAG 查询走 DeepSeek API）
- 嵌入模型：若查询需本地嵌入，搬轻量 bge 系（~2G，CPU 单条查询 1-2s 可接受）；或换 embedding API
- 是 R1 agent 的"大脑后端"，也是全队自用检索
- Caddy 已装（现挂 ：80），加 site 块即自动 HTTPS；API 必须带 token

### R3 黄金链路云端督导（持续学习环的"眼睛+闹钟"）
训练留本地 4070（2C2G 无 GPU），但循环的监督上云：
- cron 每日拉标注进度（/api/batches → labels 审阅数）、落 status 数据
- 审阅量达标（如 +1000 帧）→ 微信网关推送"该跑 FTv4 了"
- 本地训练完 golden_queue 上云后，Hermes 次日自动发现 queue 变化并在日报里报告队列消化进度

### R4 中文语料自动收割（持续学习的"进料口"）
- cron 跑直播吧/虎扑/enwiki 增量爬取（CN 云直连无障碍）；**YouTube 需代理，留本地 Clash 管线**
- 新语料自动入 corpus → 增量向量索引 → 微信周报语料增长
- **防拦流纪律**（老服务器 10-03 被腾讯安全层整体拦流的教训）：限速、加抖动、每日限量、错峰；Hermes 自带云镜 YDService，同样会被隔离

### R5 平台哨兵 + 赛程管家
- cron 每 15-30min 巡检标注 UI（HTTP 200 + API 应答）+ OSS 对象数 → 异常微信告警（防止再被拦流一整晚才发现）
- 赛程倒计时/清单提醒：AWS 账号、模拟环境、10-10 18:00 发题 / 20:00 截止、10-11 路演

### R6 评委问答陪练 + 进度看板
- 把 6476 篇语料 + 四份备赛文档喂给 Hermes Agent，每天微信推 2-3 个评委视角刁钻问题（问答 4 分）
- Caddy 挂 status.charlesliuzc.cloud 静态看板：标注进度、语料增长、训练指标、黄金链路状态（决赛路演备用素材）

## 3. 分期执行

**P0（今晚可做，需用户 2 个动作）**
- [ ] 用户：DNS 加 A 记录 `kb.charlesliuzc.cloud`（及可选 `hermes.`/`status.`）→ 203.195.197.190
- [ ] 用户：给 Hermes 的 GitHub 访问（私有 repo NBA-AWS-CV-Agent 的 PAT 或 deploy key）；不给也行——我走 scp 直传所需文件
- [ ] 自动：建 `/opt/nba/` 目录、后台分批传 KB 核心资产（tar 分卷错峰，勿触发风控）、起 KB API、建第一个 cron（平台哨兵 R5）

**P1（10-04~05）**：语料收割 cron（R4）+ 增量索引 + 微信日报（R3 报表合并）
**P2（10-06~08）**：语义层 Agent 迭代（R1）；AWS 账号到手即平移 AgentCore
**P3（10-09~10）**：看板（R6）+ 陪练（R6）+ 比赛日支撑

## 4. 红线与坑

1. **不动 Hermes 已有组件**：gateway、weixinpay 插件、SOUL.md、已有会话——只加 cron job、新目录、新 systemd 单元（同"不碰 buge-*"纪律）
2. **4Mbps 带宽**：只走 JSON/API 流量；图片永远 OSS 302 直链；大文件传输走后台错峰分卷
3. **API 鉴权**：KB API / 看板写入口一律 token；不开多余端口（防火墙默认只 22/80/443）
4. **DeepSeek API 有成本**：cron 频率克制（日报 1 次/天，陪练 1 次/天，巡检纯 HTTP 不花钱）
5. **风控**：对内对外都限速限量（见 R4）；SSH 会话别开几十条并跑
6. Python 3.12.3 原生 + venv 即可，**不装 docker**（2G 内存装了也跑不动 CVAT，CVAT 维持老服务器方案不变）

## 5. 变更记录

| 日期 | 版本 | 变更 |
|---|---|---|
| 2026-10-03 | v1.0 | 初版：赛事倒排 + 六角色 + P0-P3 + 红线；同日老服务器解封、queue 版标注器部署验证通过 |
| 2026-10-03 | v1.1 | **用户转向**：Hermes 主任务=Agent 架构迭代（§2 R1 提到最优先），KB 向量库上云暂缓（R2 冻结，待用户重启）；新增 AutoDL 为训练算力轨（FTv4 等），OSS=数据湖。已落地：~/nba-agent/ Strands 解说员 Agent + 夜间 eval timer，详见 Handoff §9 与仓库 agent/ |
