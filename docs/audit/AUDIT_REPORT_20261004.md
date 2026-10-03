# 审计报告 · 2026-10-04 04:15–04:45

> 审计Agent首份全量轨迹审计。宪章见 [AUDIT_AGENT_CHARTER.md](AUDIT_AGENT_CHARTER.md)。
> 数据源：`~/.zcode/cli/db/db.sqlite`（全量对话库）+ `~/.zcode/v2/tasks-index.sqlite`（任务索引）。
> 导出物：`conversations/conv-20261004-0415-审计/dumps/`（33个会话全量轨迹，**含密钥明文，已确认被 .gitignore 保护，严禁 git add -f**）。
> 方法：审计员本人通读全部427条真人指令时间线 + 4路只读子Agent深读四个巨型会话全文（01/24/25+33/26+27），结论均带会话证据。

---

## 0. 总体结论（TL;DR）

**方向没有偏。** 六天（09-29 → 10-04）10个主会话、24个调研子Agent的工作，主线始终锚定赛题「2026.10.10 火箭VS独行侠 · 可视化深度分析」，四环节全部有实质推进。**但当前有三个 P0 级红灯**：

1. 🔴 **密钥已泄入公网 GitHub**：阿里云 OSS AccessKey 对明文写在已跟踪文件 `Handoff+对话记录.md:68`（≥5个commit含它，已推送 `github.com/CharlesLiuZC/NBA-AWS-CV-Agent`）；AutoDL root 密码硬编码在已跟踪文件 `knowledge_base/scripts/autodl_tunnel.py:10`。**需立即轮换密钥并清历史**（详见风险 R1）。
2. 🔴 **人工标注量为零**：b1/b2 共 15,001 帧 + 云CVAT 19 个 job 全部无人开工，黄金闭环（收割→FTv4重训→低置信队列）只跑了冒烟，真实重训触发不了。5 个队员账号已建好但没有标注产能。距离初赛 **6 天**。
3. 🔴 **AutoDL 4090 空转烧钱且训练零步**：Qwen-Omni LoRA 四次启动全败（PEFT 层名不匹配等），FTv4 smoke 重跑后未验收，GPU 0%。要么修复要么关机止损。

---

## 1. 赛题锚点（逐字稿与URL）

| 项 | 值 |
|---|---|
| 赛题逐字稿（全文转载） | `docs/COMPETITION_BRIEF.md`（BROADCAST CODE 12，含四环节、评审标准、日程） |
| 赛题源页URL | https://builderx.csdn.net/bcast-code?from=csdn |
| 报名入口URL | https://marketing.csdn.net/questions/Q2609071804379567473 |
| 关键日程 | 10.09 抵珠海 → **10.10 珠海初赛（现场抽签发正式视频数据，当晚TOP8）** → 10.11 澳门决赛路演 |
| 初赛评审四维 | 技术完成度 / 数据运用 / 可视化 / 解说；决赛加：实现深度、数据准确性、篮球叙事、作品质感 |
| 硬性要求 | 作品发布为 CloudFront 交互网页（决赛证据，dump01/05调研）；"换视频即可跑"是生死线 |

审计员核对：`AGENTS.md` 的范围聚焦令（只做两队）与赛题逐字稿一致；督察Agent背景卡（sess_cdc154d0, 10-04 03:56）引用的赛题事实与逐字稿一致，无失真。

## 2. 轨迹全景（10个主会话 × 6天）

| 会话 | 时间 | 主题 | 结局与状态 |
|---|---|---|---|
| sess_5bfe5bff 技术路径 | 09-29→10-01 | 全网检索、夺冠作战手册、31风险、技术总目录、B站/官方视频爬取、首批YOLO标注与FTv3 | 7份作战文档+50视频+FTv3(框mAP50 0.847/姿态0.837)+智力资产包zip；语义层因智谱429挂起 |
| 20× subagent 调研 | 09-29→10-01 | HF/GitHub/AWS/单应/跟踪/事件/CPU兜底/骨骼+球路预判 | 产出归档 docs/research/ 等，支撑后续决策 |
| sess_6b368a97 Tutti | 10-01 | 虚拟机安装排障 | 装好绑定ready；**与赛题弱相关（工具试水）** |
| sess_318d28ce 交接分析 | 10-02 | session-log分析、场景分类、gravity特征理解 | 输出 DATA_AND_FEATURE_ANALYSIS.md |
| sess_499f1005 标注 | 10-02→10-04 | CVAT本地→云、边界6轮迭代、骨骼、fast_annotator b1/b2、golden链路、教学手册、P0出片 | 见 §4；结尾在L3球衣分队（未收尾） |
| sess_f3ffc0bb 知识库 | 10-02→10-04 | LightRAG+向量库+多源爬取+GitHub上云+10-04两队深挖令 | 6,572篇/v11 85,730chunks/47场97h英文MP4/hou_dal 10份 |
| sess_fdc72cc3 训练 | 10-03→10-04 | Hermes定位、Agent架构调研、AutoDL、Qwen-Omni副语言、FTv4 | ASR 4665段✓；**Omni训练0步**；FTv4未验收 |
| sess_cdc154d0 定时检查 | 10-03→运行中 | 督察cron 1h→30min升级 | 机制运转正常，历轮发现51-60项未提交资产、章节重复等 |
| sess_bce7ee0f 规则 | 10-04 | 对话日志纪律 → AGENTS.md | 已生效（本审计亦遵守） |
| sess_b9a60f79 B站 | 10-04 04:06→运行中 | B站专项爬取（UP主收割计划） | 任务令已产，四阶段方案就绪，尚未开始枚举 |

## 3. 赛题四环节进度对照（审计判定）

| 环节 | 状态 | 证据 | 缺口 |
|---|---|---|---|
| **input** 数据流 | 🟢 最强 | 50+47场视频、97h英文解说、锁定全场11750s、CCTV 2.36GB上OSS；标注体系三件套（云CVAT/快速标注器/教学手册）齐备 | **人工标注量=0**；api.nba.cn sign_v2 未破（官方深度数据流缺） |
| **analyze** 关键回合 | 🟢 ~80% | FTv3 框0.847/姿态0.837；空间层v1 minimap（重投影<2px）；事件层 detect_events；评测按场次切分防泄漏（文档化） | 语义层挂起（智谱429）；事件→narrate 未直连 |
| **visualize** 叠加 | 🟡 0→1 | P0 已出片：`cv/render/overlay.py`+`make_demo` → demo_t3348/t3255.mp4（像素验证）；telestrator调研归档 | **L3球衣分队未收尾**（actors仍是track id）；无队色/人名；整场未通跑 |
| **narrate** 解说 | 🟡 ~50% | 双层RAG完备（v11 85,730chunks+LightRAG~200/300）；CosyVoice3选型；gameday_1010两队深挖10份数据 | 中文语音数据缺10倍（~12h/需100-300h）；未直连事件层；TTS→混音→成片未通跑 |
| （决赛项）Agent架构 | 🟡 设计完成 | Strands内核+DeepSeek⇄Bedrock双适配器+AgentCore契约（/ping HealthyBusy已查证）+四风格包；eval 9.5 | 全部是fixture级，无真血端到端 |

## 4. 主题对齐审计

**判定：高。** 全部主线工作可直接映射到赛题四环节；10-04 范围聚焦令（只做火箭VS独行侠）之后主线严格遵守（gameday_1010 四场交锋档案、hou_dal 六季10份、houdal专搜57篇、交锋视频上OSS）。

轻度偏移点（不构成路线错误，记录备查）：
- **Tutti 虚拟机**（sess_6b368a97，10-01，~1h）：通用工具试水，与赛题无直接关系。
- **api.nba.cn WASM 签名逆向**（sess_5bfe5bff 内 ~2h）：以官方数据流为目标，属正当投入但沉没成本高，sign_v2 最终未破。
- **范围聚焦令的"存量惯性"**：令前启动的泛NBA后台任务未被主动砍掉——51视频泛中文ASR队列、B站队列混入泛NBA视频（靠 `is_nba` 过滤补救）。审计建议：明确一次"存量任务该停则停"。
- 10-03 的泛NBA扩采均为用户明令（先于10-04裁定），不算违规。

## 5. 架构偏移审计

对照 `AGENTS.md` 模块映射与"三条铁律"（Annotation JSON 总线）：

1. **✅ 无平行系统**：CVAT/快速标注器/golden链路/知识库/GitHub 各归其位，未发现重复造轮子的会话。
2. **⚠️ 会话间协同成本开始显现**：sess_499f1005 与 sess_fdc72cc3 并行改服务器/训练配置，导致 Handoff 章节号重复（两个§12/§13）、"这个对话ID好像改了一些东西"式的互相侦察（10-03 22:40）。已有 ReadSessionContext 缓解，但 **Handoff 需要章节号唯一性约束**。
3. **⚠️ "换视频即可跑"未经整场演练**：run_batch.sh / make_demo --video 只有 150s 段级验证。10.10 现场抽签换视频是硬场景，建议 P1 排期一次"陌生视频 48s 全链路"演练。
4. **✅ 督察+审计双层监督已成型**：30min督察（实时快照，automation-2035ab0c）+ 本审计（全量轨迹深读），职责互补无冲突。

## 6. 风险登记册

### 🔴 P0（24小时内必须处理）

- **R1 密钥泄露上公网**（证据：`git grep LTAI5tA9****` 命中 f152c21/d83ce55/4b66e78/604d6b6/87293563 五个commit的 `Handoff+对话记录.md:68`；`knowledge_base/scripts/autodl_tunnel.py:10` 硬编码 AutoDL root 密码，两文件均已推送 origin）
  - 波及面：OSS AK/SK 对、AutoDL root 密码（paramiko已换公钥登录但**密码未改仍有效**）、deploy_token（URL明文分发）、B站SESSDATA（tools/bili_cookie.txt，已gitignore✓）、智谱key（.env已gitignore✓）、Clash订阅token。
  - 处置建议：①**立即在阿里云控制台轮换 OSS AccessKey**（主库+RAM）；②AutoDL 控制台改密码/重置实例密码；③Handoff 第68行与 autodl_tunnel.py 改为读 `tools/oss_env.local` 等被忽略的env文件；④如仓库公开，考虑转私有或做历史清洗（filter-repo/BFG）；⑤对话库与 dumps 里的密钥无法追回，轮换是唯一根治。
- **R2 标注产能为零**（证据：10-04 03:17 全仓扫描"标注进度确认为零（b1 帧记录 0）"；云CVAT 19 job 无完成记录）
  - 距初赛6天，黄金闭环空转=评分表上"数据运用"项没有弹药。建议：今天起排班（5队员×每日最低帧数），审计Agent可在督察简报里每日追踪完成帧数。
- **R3 训练线止损**（证据：Omni-LoRA 四连败——torch2.14.1被拖入→回钉2.3.0；bnb0.50.2需torch≥2.4→降0.43.3；→`--no-quant` bf16；04:02 `NoMatchingPeftModuleError` thinker.* 匹配0层；FTv4 smoke 重跑后无日志未验收；GPU 0% 按小时计费）
  - 建议：4090 若 2 小时内修不好 Omni 正则就关机（数据与权重都在盘上，重开很快）；依赖三角修复后**回灌 requirements**（当前 requirements 与实机不一致，复现即踩坑）。

### 🟡 P1（初赛前）

- **R4 整场/换视频演练缺失**（§5.3）。
- **R5 数据泄漏防线未实测**："训练/评测按场次切分"已文档化，但 FTv4/omni 实际数据切分未做独立核验；训练脚本一旦混入评测场帧，初赛demo会假高。建议审计复跑一次切分核验脚本。
- **R6 磁盘红线**：D盘曾 5.4GB/100%满（守卫停机生效✓）；腾讯云60GB余20GB；AutoDL数据盘52%。继续爬B站UP主（5个UP主全量1080P）前先定容量上限。
- **R7 合规边界**：B站登录态批量1080P下载+指纹/退避规避、YouTube 47场31GB、均属灰色地带；官方37视频与 CCTV 转写相对稳。项目自设红线（会员/付费墙不碰、退避不对抗）已记录——**保持住，不要升级对抗手段**；比赛现场只用官方发的素材，当前爬取物定位为训练语料并在文档中声明。
- **R8 会话卫生**：①上下文至少1例是"ran out of context"被动截断而非50%主动compact（sess_499f1005 10-03 18:57）；②Handoff章节重复；③"重要信息上浮"偶有滞后（P0出片等关键节点在会话内、上浮慢半拍）。
- **R9 训练产物可追溯**："训了没记录"苗头已现（FTv4 smoke weights/ 存在但无对应日志）。建议训练一律 tmux+日志落盘+结束自动写 Handoff 一行。

### 🟢 运转良好

督察cron（30min，只读、不碰密钥、不连老服务器）；对话日志纪律（本审计已受益——dump可完整复原6天轨迹）；.gitignore 对 conversations/、deploy_token、oss_env.local、bili_cookie、.env 的覆盖（本次逐一验证✓）；黄金链路冒烟全绿（19帧→2epoch mAP50 0.955）；教学手册三层交付（HTML单文件+线上/annot/guide+登录引导层）。

## 7. 建议行动清单（按序）

1. **今天**：轮换 OSS AK/SK + AutoDL 密码；Handoff/autodl_tunnel.py 改 env 读取；评估仓库转私有。
2. **今天**：启动人工标注排班（先 S3 骨骼 137 帧 + b1 抽审 300 帧，凑 FTv4 真实触发门槛 50 帧）。
3. **今天**：AutoDL 止损决策（修 Omni 正则或关机）；依赖修复后回灌 requirements。
4. **48h 内**：FTv4 smoke 验收 + 训练/评测切分独立核验（R5）。
5. **初赛前**：陌生视频 48s 全链路演练（R4）；L3 球衣分队收尾接入 overlay；narrate 直连 detect_events 打通一场端到端。

---
*审计 Agent · conv-20261004-0415 · 证据可回溯至 `conversations/conv-20261004-0415-审计/dumps/`（33文件）与 `TIMELINE_users.md`（427条真人指令）。下次审计建议触发点：密钥轮换完成后、或 24h 后复查 R2/R3 闭环。*
