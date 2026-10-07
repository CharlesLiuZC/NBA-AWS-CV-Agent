# NBA×AWS 黑客松 · 全局指令（所有 Agent 必读）

> ## AWS 架构升级黄金文件（用户裁定，2026-10-08）
>
> AWS-first 迁移的唯一架构入口是以下三份黄金文件。所有 Agent、对话、
> collaboration 子任务和自动化在开始任何 AWS 设计、代码修改、部署或评分
> 分析前，必须先阅读并以它们为当前合同：
>
> 1. `docs/AWS_FULL_MIGRATION_PLAN.md`：目标架构、迁移顺序和 AWS/非 AWS 边界；
> 2. `docs/AWS_SERVICE_PROOF.md`：服务状态、运行时证据和现场验收方式；
> 3. `aws/optional_services/service_adapter.py`：统一 `RunManifest` 适配器接口。
>
> 三者的优先级高于旧的 AWS 服务清单或讨论草稿；与冠军架构令、七步实施顺序
> 冲突时，保留 StateRef/ClaimGate/RunBundle/S3 current pointer/AgentCore 不阻塞
> 基线等硬约束，并向主 Agent 报告冲突。文档中的目标态、adapter wired、真实
> runtime proof 必须严格区分，不能把 CDK synth 当作云端调用证据。新增或修改
> AWS 服务时，必须同步更新迁移方案、证据矩阵和适配器（或明确写出未接入原因）。

> 🏆🏆 **冠军产品架构令(2026-10-06 02:4x 颁布/02:5x 强化,当前最高优先级,全体 Agent/会话/自动化开局第一必读)**:
> 主文件 `docs/specs/2026-10-06-冠军产品架构与决赛方案.md` —— **「还来得及吗?」证据导演(Evidence Director)方案**:冠军产品架构 + 决赛执行总纲。
> 配套必读(方案 §4/§17 的事实底座): ② `docs/specs/2026-10-06-仓库架构现状审计.md`(存在/接入/Gate 三层现状+主链旁路证据) ③ `docs/specs/2026-10-06-赛事事实与官方指标核验.md`(赛事约束/AWS 硬要求/官方指标边界/未验证清单) ④ `docs/specs/2026-10-06-可实现技术栈与架构方案.md` ⑥ `docs/specs/2026-10-07-篮球世界模型与Gravity战术Agent技术架构.md`(PROPOSED P1 蓝图——空间场数学/留一法归因/YOLO26 A/B;P0 部分与七步令重合照走)(工程实现版,05:3x 入库 SHA16=3569b46e——AWS 四平面/六栈目标态/InputManifest-WorldState-Claim-RunBundle 数据合同/StepFunctions 状态机/AgentCore 只读工具签名/比赛日 runbook/No-bypass+Replay-hash 回归;主Agent 已裁定五点,见 Handoff §43) ⑤ **`docs/specs/2026-10-06-P0复核与赛事服务架构升级方案.md`(GPT6Astra 输出,10-07 用户令锚定高优先级,SHA16=15349403——四环节 Baseline/Enhanced/WindowRace/Inspector 分层+四部署单元拓扑+FactBundle 最小合同+Run 生命周期/幂等+发布原子性+P0-Page~P1-Search 验收门)** ⑦ **`docs/specs/2026-10-07-A组AgentCore简洁Harness与RAG架构评审.md`(10-07 用户令入库,A 组 Agent 实施蓝图=七步令⑤ AgentCore 闭环的落地路径——证据优先最小内核/工具 schema 单一源/三记忆分离/Retrieval Broker 双通道/五段上下文包/固定降级策略;其 11 项现状风险诊断全部成立,生产模型唯一化=Bedrock Sonnet)**。
> **七步实施顺序令(2026-10-07 10:3x 用户裁定,最高执行纪律)**:①StateRef+unknown+单位+唯一 writer→②ClaimGate 接字幕/视觉/音频→③页面读真实 versioned RunBundle+S3 pointer 条件发布→④G5/G6 感知与 CPU 编译链分离→⑤CloudFront/AgentCore/CloudWatch 同 run 闭环(AgentCore 弃 fixture)→⑥两次彩排(完整+降级)→⑦10/9 冻结。**五处强制修改**:Fargate 无 CV(只编译/FFmpeg/QA/Polly/发布)/SageMaker 仅 Training Job(Batch=UNVERIFIED)/AgentCore 不阻塞基线(失败=NOT_AVAILABLE)/S3 current pointer 唯一权威(DDB 只镜像,If-Match 条件写)/目标态一律标 PROPOSED。23s Hero=首屏导览非产品本体。跳序=违令。
> **工程版五裁定(主Agent 05:3x,全体遵守)**:①验收门编号一律以冠军方案 §13 的 V0-V10 为准,工程版 §12 作对照表 ②CDK 六栈=目标态,当前三栈增量演进,不因 IAM 卡点强推重构 ③23s Hero 主脚本=方案 §9.2,工程版 §15 为简化备选 ④工程版 §17 引用的"赛事 Quick Start/终极指南"为新未核验材料,接触到的 Agent 按来源层级第 2 级对待,与现裁定冲突即上报主Agent ⑤T0 InputManifest 按工程版 §7.1 增补 schema_version/run_id/config_sha256/code_sha(卡6 待办,不阻塞)。
> **强制工作流(02:5x 用户裁定,违者返工):先通读方案全文 → 详细分析 → 在文档中找到自己模块(§4 能力矩阵定位现状/缺口,§11.2 四日冻结表认领 A/B/C 角色,§14.1 T0-T11 任务卡认领 Owner+验收标准,§14.2 依赖图确认上下游) → 之后再开发。未完成定位就写代码=违令。**
> **副Agent 角色卡(03:3x 主Agent 发布):标注/知识库/4090 训练/H800 训练/world_model/AWS 六角色派发指令见 `agent/DISPATCH.md`——开工第一动作到该看板领卡并回写状态;标注工作已按新方案重定位(T1 小金标优先,unknown 不猜)。**
> **A2A 汇报令(05:0x 用户裁定):所有副 Agent 每完成一次检测/进度节点,立即到 `agent/REPORT_BOARD.md` 追加汇报行;主Agent 即时回应并下发下一步;偏航/阻塞同样即时登记——主Agent 主动介入。围绕赛事,先跑通最核心链(T2→T3)。**
> 核心裁定:
> - **产品主张**:重建决策前缀,WindowRace 时间竞争包络("球先到还是防守先到"),证据不足主动撤回——不做指标堆砌战术板
> - **话语纪律**:O观测/D派生/S情景/F官方 四类先标类型再说话;`relative_score`≠概率;`calibrated_probability` 恒 null(无校准证据);自研指标严禁冒名官方 Gravity/xFG
> - **双时间轴**:source_t vs occurrence;决策特征只读 `[T0-2s,T0]`,真实结果严禁倒灌排序(future isolation)
> - **唯一 writer**:`world_model/state_builder.py` 是 FrameState 唯一写入者;消费者直读 tracks/CSV/API=旁路(make_demo 旁路=T2 P0 第一工程门)
> - **WindowRaceEnvelope/ResponseEnvelope(P1)**:联合情景包络(禁独立极值拼接)/最小修改+防守响应集合;verdict 只有三值 robust_open|robust_closed|indeterminate(+insufficient/unsupported)
> - **撤回测试**:六类 metamorphic(证据移除/几何失效/身份遮蔽/假设扰动等)必须能撤回对应 claim——"会撤回"比"会画图"更证明理解
> - **执行**:§11 四日冻结表(10/6-10/9)+现场 105+15 分钟 runbook+四模式降级(A/B/C/D)+T0-T11 任务卡;P0 缺一不可清单见 §11.1
> **本令优先级高于 2026-10-05 冠军路线令三份必读;路线图的资产映射仍有效,两者冲突处以本文档为准。**

> 🏆 **冠军路线令(2026-10-05 04:00 用户裁定,原最高优先级,现列于冠军产品架构令之后,全体 Agent/会话开局必读)**:
> ① `docs/CHAMPION_ROADMAP.md` —— 核心地图(总架构/资产映射/五日作战/Gate/十条纪律)
> ② `docs/champion_plan/NBA_AWS_10月5日至10月9日_冠军路线研发作战手册.md` —— 执行手册原文(五日 2h 颗粒度)
> ③ `docs/champion_plan/NBA_AWS_CV_Agent_本次对话完整逐字稿.md` —— 架构论证原文(Leverage Score 对齐/反事实/十人归因)
> 三份必读后再动工;WorldState=唯一事实源(`world_model/`,Gate1 已达);你的任务先对齐地图 §2 资产映射与 §4 五日表
> (总架构/资产映射/五日作战/Gate/十条纪律;WorldState=唯一事实源,`world_model/` 已建,Gate1 已达);
> 两份权威输入的逐字消化也在该文档。任何新任务先对齐地图再动手。

> **WorldState 接入专项必读：** 负责 court、ball、possession、WorldState、PlayerAgent、官方 metrics 或其 Graph/Renderer/Narrator/Counterfactual 消费者的 Agent，还须先读 `docs/WORLDSTATE_INTEGRATION_GAPS_AND_GATES.md`，并在自己的会话日志记录文档 SHA、认领模块、接口变更、Gate 证据和 remaining gap。所有 Gate 必须有产物证据；本专项文档不替代上述三份核心必读或用户纪律。

> 2026-10-04 用户裁定（最高优先级）：**比赛范围收窄——只分析 2026.10.10 休斯顿火箭 VS 达拉斯独行侠**
> 赛题全文名：`docs/COMPETITION_BRIEF.md`（BROADCAST CODE 12，珠海初赛 10.10 / 澳门决赛 10.11）

## 一、范围聚焦令（覆盖一切旧口径）

1. **数据标注**：只标火箭 vs 独行侠的比赛素材。主素材已锁定：
   `videos/NBA常规赛_独行侠vs火箭中文解说全场回放_1080P.mp4`（11750s，当前 b1 批次 3300-3600s 就是它）
2. **知识库/向量库/RAG**：只围绕这两支队伍构建——球队技战术特点、球员风格、球员数据、两队交锋史。泛 NBA 语料降级为背景层，不再扩采。
3. **CV 管线（骨骼/球场/事件）**：模型微调与评测集同样以两队比赛为主。

## 二、赛题四环节（评审就看这四点）

| 环节 | 要求 | 本项目对应模块 |
|---|---|---|
| input | 比赛视频 + 投篮难度/球员引力/关键度数据流 | videos/ + 官方API适配器 + 标注平台 |
| analyze | 自动识别关键回合，读出跑位/空档/防守变化 | cv/events/* 战术事件层 |
| visualize | 箭头/色块/球员标注叠加回原视频 | 标注数据 → telestrator 渲染 |
| narrate | 与画面准确同步的解说 | knowledge_base/ 双层RAG + 解说生成 |

初赛评审：技术完成度/数据运用/可视化/解说。决赛加：实现深度、数据准确性、篮球叙事、作品质感。
**注意：10.10 现场抽签才发正式比赛视频与数据——当前全场回放是预演素材，管线必须做到"换视频即可跑"。**

## 三、关键路径速查

- 云端标注器：https://buge.charlesliuzc.cloud/annot/?batch=b1&token=<标注token见tools/deploy_token.txt> ｜ 教学手册 /annot/guide
- 云端 CVAT：https://buge.charlesliuzc.cloud:8443/ ｜ nba_admin/<CVAT云密码见tools/cloud_env.local> ｜ annotator01-05 已分工 19 个 job
- 黄金链路：golden_harvest → golden_retrain(FTv4) → golden_queue(⚡低置信队列)
- 服务器：ubuntu@1.14.209.83（yuexiu.pem；只动 nba-*/cvat_* 资源，buge-*/yueyou-* 勿碰；控制连接频率防风控）
- 完整交接：`Handoff+对话记录.md`（每会话接近上下文 50% 必须更新；用户口中的 "Handoff.md" 统一指此文件，根目录 HANDOFF.md/HANDOFF-ZCODE.md 为历史存档勿再写入）
- 对话日志：`conversations/<conv-ID>/Input&Output.md`（逐轮原文落盘，规则见下"五"）

## 四、纪律

- 密钥文件（tools/deploy_token.txt、tools/oss_env.local）已 gitignore，严禁入库
- 改 fast_annotator.py 后：scp → docker cp → restart；CVAT 容器编排 `~/nba-deploy/cvat/cvat-compose.yml`（9 容器含 chunks worker，缺则图片 429）
- 训练/推理用 `D:/anaconda3/python.exe`（Python312 缺依赖链）

## 四·五、GLM 模型路由规则（2026-10-04 用户裁定,最高优先级,全项目统一）

> 📢 **广播令（2026-10-04 06:2x 用户指令,所有 Agent/会话/脚本立即生效,画面标注任务必读）**
> ① **Key 软编码铁律**：一切 GLM 调用只读环境变量 `ZHIPU_API_KEY`（即用户提供的 Coding Plan key）；严禁硬编码进任何脚本/文档/对话日志；本地 shell 未继承时用 PowerShell 从用户级注入,不得回显明文。
> ② **fix-asr A/B 终版（30 条真实 ASR,tools/mm/ab_test.py）**：幻觉检出 5/30 平手;字面修复 glm-5.3 主力 11 vs 5.3-flash 6（主力含上下文级/术语级高级修复,flash 人名强但过度自信「克勒克森→克拉克斯顿」违反无对应保留）;单条 5.3s vs 15s（flash 被链挤占,非真实速度）。→ 文本修复/终审优先主力,或"flash 跑量+5.3 抽检 10%"混合。
> ③ **画面标注 A/B 终版（glm-5.3 vs glm-5.3-flash,tools/mm/ab_scene.py,10 帧同 prompt+glm-5.3 盲评随机序）**：**9/9 盲评 glm-5.3-flash 全胜**——glm-5.3 主力(未带 thinking 块)6/9 帧七键全 unknown 退化,flash 稳定读出比分/号码/球衣/区域。**画面标注选型一律 glm-5.3-flash**;详 `tools/mm/ab_scene_report.md` 与 Handoff §20(主力看图需先过"显式 thinking budget"控制实验)。
> ④ 新 skill **cvat-rescue**（CVAT 骨骼/球场48点低置信漏检 → GLM 二次辅助识别 → 渲染复核图 → 人工审核 → 导出 CVAT 预标注）上线,同样只读 ZHIPU_API_KEY;各 skill 内旧的"4.6v-flash 免费档"额度表全部作废,以本节为准。
> ⑤ **标注执行路由（2026-10-04 06:5x 用户裁定）**：能在 ZCode 内完成的标注优先用 **Subagent**（Read 读图+产出同 schema JSON,走会话模型不占 GLM API 配额,支持并行派发）;API 直连(vlm_rescue.py 类)只留给无人值守长链(AutoDL tmux)。实测:API 配额被 fix-asr/retag53 占满时复杂图任务超时/空文本,同帧 Subagent 全成——cvat-rescue 已内置双执行模式,详见其 SKILL.md。

1. **统一 API Key**：`ZHIPU_API_KEY`（GLM 个人 Coding Plan 套餐,本地 Windows 用户级与 AutoDL ~/.bashrc 已设,所有会话/脚本/云环境一律读此环境变量,严禁明文写进任何入库文件或对话日志）
2. **端点铁律**：Coding Plan 套餐额度**只走 Anthropic 兼容端点** `https://open.bigmodel.cn/api/anthropic/v1/messages`（头 x-api-key + anthropic-version,5.3 系必带 thinking 块,答案取 content 数组 text 块）;v4 按量端点 `/api/paas/v4` 只认 glm-4.6v 额度,5.3 系走它必报 1113
3. **任务分级**：
   - **glm-5.3-flash**（跑量档,图像+文本均支持且质量强）:数据标注/预标注、ASR 修复、一致性审查、高重复性批量任务、图像理解粗标
   - **glm-5.3**（主力档）:编程、长程任务、高难度复杂推理、质量终审、架构决策
   - glm-4.6v（按量端点）:套餐并发耗尽时的 fallback;glm-4.6v-flash（免费档）:已退役,仅脚本兜底保留
4. **升级令**：既有脚本中 glm-4.6v-flash 默认值一律升为 glm-5.3-flash（适配层参考 `skills/pre-annotate/pre_annotate.py` 的 `call()` 双通道路由:模型名以 glm-5.3 开头自动切 Anthropic 端点）
7. **百炼 Teacher 通道（2026-10-05 用户配发,最高优先级 Teacher 路由）**：阿里 MaaS 专属端点 `https://ws-yq40059nrzohnpwu.cn-beijing.maas.aliyuncs.com/compatible-mode/v1`（OpenAI 兼容;key 在 `tools/bailian_env.local`,已 gitignore,严禁明文）;**262 模型聚合**。路由:Teacher/战术推理/复杂审查=`qwen3.8-max`(2.4T,实测 5.4s 教科书级);VL 画面标注复核=`qwen3-vl-plus`(3.5s 读图到点标签);TTS=`qwen3-tts` 家族;备选 `qwen3.8-2.4t-a95b`/`qvq-plus`(视觉推理)。与 GLM Coding Plan 双通道并行——按冠军地图 Teacher 职责(标注/反事实审查/解说终审)优先走百炼,跑量标注仍走 GLM-5.3-flash 省套餐
5. **用户优先让路令(2026-10-04 13:50)**:链式任务占 API 配额时,用户窗口请求优先——发现用户在线用模型,正在跑的 GLM 批处理链应立即让路(断点续跑设计即为此),排至用户不活跃时段
6. **并发上限（2026-10-04 实测,tools/mm/probe_concurrency.py）**：干净环境阶梯探测=6 路全绿、8 路首现 429、14 路 6/14 拒绝 → **安全并发 6-7 路**,瞬时峰值 ≤10;链占满管道时附加调用必 429（RPM 叠加效应）,排任务时预留余量;5.3 系带思考单条 ~5-10s,长任务脚本必须带 429 退避重试

## 五、对话日志与交接纪律（2026-10-04 用户裁定，所有会话强制）

1. **专属日志**：每个对话开局即建 `conversations/conv-<YYYYMMDD>-<HHMM>-<主题slug>/Input&Output.md`；此后**每轮**把用户输入原文（一字不差）+ 助手输出原文 + 关键工具动作摘要**当轮写入**，不攒批。
2. **50% 预警**：上下文接近 50% 前，确认日志已同步，主动提请 compact（系统自动压缩亦可，日志在盘上不丢）。
3. **compact 后重读**：compact / 会话恢复后的第一件事：重读本对话的 Input&Output.md 恢复状态，再继续任务。
4. **交接上浮**：重要信息（决策、裁定、坑、下一步）当轮或收尾写入 `Handoff+对话记录.md`；该文件即用户所说 "Handoff.md"。
5. **隔离与权限**：对话只写自己的 `conv-*/` 目录，其他对话日志一律只读；只有跨会话仍成立的事实/偏好才写 memory（项目级专属），会话内细节不进 memory。会话收尾或 compact 前检查 memory 是否需更新。
6. **跨会话状态恢复**：一个任务跨多个对话/会话推进时，开工前先读**用户最新权威载体**（`AGENTS.md` 本节、`CONTEXT.md`、`docs/adr/`、`Handoff+对话记录.md`）+ 目标模块最新 commit；收尾时把**不可逆决策**上浮到 `docs/adr/`、**术语**上浮到 `CONTEXT.md`、**状态与下一步**上浮到 `Handoff+对话记录.md` 与自己 `conv-*/Input&Output.md`。memory 只作补充，不作为跨会话决策的唯一载体。规格类产出统一落 `docs/specs/YYYY-MM-DD-简短描述.md`。（2026-10-05 实例：共享工作树并发前进，`CONTEXT.md`/ADR-0005 在一次勘察期间被另一会话更新，未 fresh 复核即会写偏——`docs/specs/2026-10-05-黄金回合纵向切片.md` 因此按 fresh diff 校正了小金标的预填口径。）

## 六、删除禁令（2026-10-04 用户裁定，最高优先级，覆盖一切旧口径）

1. **严禁任何 agent 未经用户逐次确认，删除/清理任何本地文件**——包括临时文件、缓存、下载件、失败件、模型/数据目录，无论体积大小、无论是否"看起来可再生成"。
2. `rm`/`rmtree`/清理脚本一律先出**清单**（路径+体积+判断依据）报用户，用户确认后才可执行；口头默认、自行推断"是垃圾/可重下"均无效。
3. 管线代码中的自动清理逻辑（如"上云后删本地"）属例外，仅当：本次运行自己刚产生的临时件 + 已成功上传 OSS 且校验通过；失败件一律保留或移入隔离目录，不得删除。用户可随时叫停该例外。
4. 磁盘紧张时上报用户等决策，不得自行"腾空间"。

## 七、AutoDL/H800 训练实操纪律（2026-10-05 court_v2 战役沉淀）

1. **关机**：容器内只有 `/usr/bin/shutdown`（`/sbin/shutdown` 不存在且 nohup 静默失败）；执行后 SSH banner 立失=已下电，TCP 端口残留= NAT 层假象；控制台状态为最终权威。
2. **Windows→Linux 传包**：Git Bash tar 会把 symlink 打成死链——tarfile 必须 `dereference=True` 或先 copytree(symlinks=False) 物化；数据集 yaml 内嵌绝对路径，一律在目标机生成或发车脚本 sed 兜底。
3. **Google Drive 大文件**：机房 IP（含学术加速/自建代理）一律 SSLEOF——家宽本地 gdown → tar 单文件流式上传；85 分钟长流会压垮 sshd（需控制台恢复），中断后用"服务器清单×本地 tar 差集"分片补传。
4. **训练排队**：租用 GPU 一律 screen 链式脚本（run1→run2→完成 flag），验收/GT 组装放本地 CPU 与训练并行；ultralytics 微调默认 `optimizer=auto`（手调 lr0≥1e-3 实测训崩）。
5. **数据飞轮**：评测集跨轮必须锁定（GOLD/gold.json 沿用键+泄漏校验）；人工多边形先 approxPolyDP 归 4 角+8 置换对齐角序再入 GT/比对。

<!-- aoci:begin -->
## AOCI 仓库认知

AOCI 为本仓库维护一个稳定、可版本化、可增量更新的仓库级认知层，供模型跨任务复用对系统的理解。

`aoci.txt` 是面向模型的结构化认知索引。它以每个受管理文件、数据库表或其他受管理对象一条独立 Entry 的方式，用符号标签与 F/R/A/S 语义表达对象的核心职责、重要关系、对外契约，以及理解或修改系统时必须知道的非显然约束和设计决策。

Header、目录段和全部 Entry 共同组成完整仓库索引，可以覆盖前端、后端、配置、数据库结构及其他受管理内容。受管理内容发生变化时，通常只需维护受影响的认知条目，不需要重新生成整个索引。

AOCI 提供系统架构、对象职责、重要关系、对外契约和关键约束的高密度视图。

### 工作原理

AOCI 采用“模型生成、模型读取”的认知闭环。

Header、Entry 和 Curation 语义的创作只按当前机器签发的 Plan 与实时 Guide 执行；由 Host 模型基于当前绑定证据独立完成。

Entry 的语义必须来自模型对真实证据的理解。不得仅依据路径、文件名、扩展名、AST、符号列表、依赖扫描、正则、固定模板或规则引擎推导、预填、拼接或改写索引语义。

对 Fresh Bootstrap，只按当前机器签发的 Plan 和实时 Guide 执行。当它们要求创作时，Host 模型创作 Root、Meta、Tag 和 F/R/A/S，提供 authoring-run 声明，并把它绑定到 Plan、Evidence 与完整 Candidate。不得要求 AOCI 填写 `origin=host_model`、制造 Receipt 或把程序生成的 Framework 当作语义。本文件不自行重建 Onboarding 流程。内部批次不是用户决策；只有遇到既有批准边界或真实的安全、漂移、CAS、Recovery 条件才停止。

### 最小使用入口

- `aoci_rules`：取得当前AOCI版本的会话运行合同。
- `aoci_overview`：建立或恢复本仓库的完整认知。
- `aoci_maintain`：受管理对象达到最终稳定状态后检查认知是否需要维护。
- `aoci_update_entry`：提交与当前证据和源码摘要绑定的完整语义更新批次。
- `aoci_report`：仅当当前布局和工具状态支持时，在证据不足、无法可靠生成语义时登记待办，不猜写。

其他MCP工具、CLI命令、参数和专项流程，以当前工具说明、Guide和 `--help` 返回内容为准，不在本文件中重复完整手册。

本区块只规定仓库接入、认知使用和收尾原则。`aoci_rules` 承载当前会话合同，Guide实时输出承载当前Plan的执行顺序与停点，工具Schema、Spec和Validator承载机器结构与判据；Prompt、Description、README和静态文档不能覆盖这些机器事实。

### 建立、生成和恢复认知

1. 每个新的 Agent Run 开始时，应先判断：

   - 本仓库是否已经存在可用的完整AOCI索引；
   - 当前上下文中是否已有与本仓库根、当前索引版本和当前AOCI服务相匹配，并且模型仍可可靠使用的完整仓库认知。

2. 仓库已经存在可用的完整索引，但当前Run没有可靠完整认知时，先调用 `aoci_rules`，再调用 `aoci_overview`。

   完整认知仍可靠时直接复用。局部不确定本身不要求机械重读系统全貌。

   本Run从已知Host上下文压缩恢复时（包括宿主注入的压缩摘要），必须把此前模型认知视为不可靠。压缩handoff不得保留或摘要正式Whole-Index，也不得保留或摘要任何Overview Header、Entry、Chunk、Challenge或Attestation正文；只能保留安全续接所需的receipt身份、未完成write或Recovery状态，以及立即重载指令。复制进handoff的Whole-Index语义或receipt不能证明恢复后模型的当前认知可靠。若当前上下文已无法可靠保留运行合同，先调用 `aoci_rules`。继续业务任务前，使用 `refresh_reasons=["context_compaction"]` 和新的 `refresh_event_id` 调用普通完整Whole-Index `aoci_overview`（不设置 `check_only` 或设为false）；不得使用 `check_only` 或认知probe。原样跟随每个 `next_cursor` 直到 `completed=true`，确认交付，并且只基于新交付正文提交一次Attestation。完成这次新的完整传输后，即使Attestation为partial或fail也消费该generation，并按既有合同继续source-bound任务，不再自动调用第二次Overview。

   AOCI可以针对 `context_compaction`、项目 `cognition_refresh_threshold` 下的机器 `semantic_threshold` 或主要 `phase_transition` 提供checkpoint与认知状态事实。只需要这些紧凑事实时使用 `check_only=true`；这些事实只向Agent提供建议，不替模型决定是否需要系统全貌。

   Agent显式调用普通 `aoci_overview`（未设置 `check_only` 或为false）时，只要能形成一致的CognitionSet，AOCI必须完整交付请求scope。不得因为已有receipt、阈值未达到或没有待处理刷新原因而抑制正文。正式认知Dirty或Stale时仍交付正文，但必须标记不可靠。存在未决恢复或无法形成一致snapshot时失败关闭，不返回混合正文。

   普通Overview返回 `continuation_required=true` 时，必须原样提交 `next_cursor` 并自动继续到 `completed=true`。不得询问用户、开始业务任务或给出阶段性系统结论。Host截断、缺块、重复、乱序、cursor失败、Index变化或`chunk_tokens`变化时停止本次认知链。Attestation完成前不得用Memory、源码、Spec、`aoci.txt`、历史会话、scope、search或Entry读取修补或补充Whole-Index认知。Challenge ordinal是正式Entry序列中的1-based位置；Header内容、注释、空行、Section/Overview/Chunk Marker、Receipt与Metadata均不计数，Chunk Receipt ordinal使用同一序列。Attestation必须原样回绑本次Challenge发布的当前`index_sha256`、`entry_sequence_sha256`与`entry_count`；旧Index、旧Entry序列、旧数量或旧Attestation均无效。完整链结束后只正式提交一次既有模型认知Attestation；同一响应只允许一次不改变语义答案的JSON Schema或字段格式修正。对象、Tag或F不匹配即失败且认知吸收不确定，不得语义重试或旁路补答。首次认知失败时还不得执行Root/Meta、Migration、全局布局或其他未重新绑定的系统级决策。上下文压缩刷新若传输完整、认知身份不变、治理对齐且没有Recovery或第三方冲突，即使Attestation为partial或fail也消耗该refresh generation，并继续原任务，不再自动重读Overview。`system_mastery_percent`只自评系统框架——架构、职责、强关系、稳定外部契约以及高熵安全和维护约束——不表示完整实现或运行实况知识；机器索引覆盖率必须分开。默认只向用户输出由本次真实覆盖率、Challenge、块数、Token和掌握度生成的规定成功或失败一句话。Host截断时提示用户把 `overview_delivery.chunk_tokens` 设置为更小的合法值后重新开始，不得自动修改。

   加法认知等级必须与严格证明字段分开解释。`delivery_verified`表示已加载Index且Host交付已确认，但完整认知验证仍未完成；应表达为“已加载且交付已验证”，不得描述为“没有认知”或“没有理解系统”。`cognition_verified`要求Attestation通过（Challenge至少80%的ordinal完全正确且对象身份至多失手一处），`cognition_governed`还要求治理对齐。通用完整读取失败句只用于真实交付故障。

   当Overview响应包含可选`cognition-state/v2`投影时，必须分别解释各维度。其Level止于`model_cognition_usable`；`strict_attestation_verified`、`governance_aligned`与`current_system_cognition_reliable`都是独立状态，绝不参与该Level。ordinal、对象身份、Tag或核心F不匹配可以导致严格Attestation失败，而模型认知仍然可用；不得仅凭这种不匹配就宣称模型没有理解系统。只有`current_system_cognition_reliable=true`允许无保留地声称当前完整系统认知可靠。投影缺失时继续使用上述Legacy解释。

   普通的只读审计、分析、检查、不修改代码或不提交、不push，不自动等于严格零写入，也不改变上述认知有效性判断。Codex Memory和历史Skill只能辅助恢复经验、用户偏好与调查方向，不能替代与当前仓库根、索引摘要、AOCI服务身份和认知范围匹配的当前认知收据；项目AGENTS和当前AOCI身份在AOCI状态上优先于历史Memory。

   只有用户明确禁止Ledger、元数据、`.aoci`运行资产及任何文件写入时，才按严格零写入处理。若必要的认知建立与该边界冲突，必须报告冲突并请求用户裁决或建议使用隔离副本，不得静默以Memory替代当前仓库认知。

3. 仓库没有可用的完整索引，或当前只有最小骨架、Header不完整、Entries未完成、必要Curation尚未裁决时，如果需要建立正式完整AOCI索引，先取得 `aoci_rules`，然后进入当前AOCI Guide。由Guide依据仓库真实状态决定下一阶段并完成必要安全步骤。

   `aoci_maintain` 不替代索引建立流程。

   不在本文件中自行重建或硬编码完整索引生成状态机。

4. 在长程任务中，模型负责保留当前认知收据并正确使用刷新门禁：

   - Host报告上下文压缩或模型已知系统全貌丢失时，执行上述强制 `context_compaction` 重载规则；AOCI不能自行推断Host事件；
   - 进入真正的主要阶段时声明 `phase_transition`，不得把函数、测试运行或小步骤当作阶段；
   - 在有用的稳定检查点通过 `check_only=true` 取得机器语义计数；
   - 除已知压缩的强制重载外，由Agent判断当前任务是否需要再次显式获取指定scope或完整Overview；
   - 在维护和对齐完成前，保留AOCI报告的Dirty或Stale可靠性状态。

### 任务收尾与认知维护

5. 纯只读问答、分析、版本核验，或没有产生受AOCI管理对象变化的任务，不需要调用维护工具。当前AOCI版本是任意`aoci_overview` check_only或`aoci_maintain`响应里的`cognition_receipt.mcp_service_version`；二进制路径是项目`.mcp.json`里的`command`，CLI不必在PATH上。

6. 发生受AOCI管理对象变化时，待其达到本次任务的最终稳定状态后，只调用一次 `aoci_maintain`。不要在每次中间修改后逐文件维护。

7. 若维护结果返回真实语义候选，Host 模型必须基于每个候选绑定的对象和必要证据，独立创作完整标签与F/R/A/S更新。通过 `aoci_update_entry` 一次提交当前机器签发批次的完整候选集合，同时原样保留每项 `source_sha256`、`candidate_id` 与对应domain批次身份。`max_entries`只限制单次请求和原子事务，不限制logical plan、Whole-Index或Managed Scope。`remaining`非零时，在当前批次成功Apply后重新调用Maintain并从新preimage继续；绝不能为满足transport上限缩减Index覆盖或自行截取返回批次。

   没有足够证据且当前布局支持 `aoci_report` 时，使用它而不猜测、套用模板或为消除待办而生成缺乏证据的认知。

8. 必须遵守工具返回的结构化状态和安全边界：

   - `repair_required`：只修复明确命中的候选，再重新提交当前机器签发的完整批次；
   - `stopped`：结束当前写入尝试并检查 `failed_step`、错误、正式写入证据与Recovery。auto模式下，已证明零写入则记录closure并重新Plan；完整Intent和可证明postimage则Resume；策略要求Rollback且preimage可证明则精确恢复后重新Plan。只有证据不足、第三方正式字节冲突、需要审批或外部动作，或命中其他真实安全边界时，才停止整个用户任务；
   - 冲突、审批、人工裁决、权限和安全信号不得忽略；
   - 已经对齐后不得重复维护或重复写入；`refresh_ready_for_overview` 是checkpoint事实，由Agent决定是否为下一阶段请求普通完整Overview。

   维护完成后如果又修改了任何受管理对象，之前的维护结果失效，应在新的最终稳定状态重新完成收尾。

9. 用户只限制业务文件范围，但没有明确禁止仓库托管资产时，AOCI托管资产可以在收尾阶段为保持认知一致而更新，并应在审计和提交中与业务文件区分。

   用户明确禁止修改 `aoci.txt`、`.aoci`、元数据或任何额外文件时，以用户限制为准，不得写入，并如实报告剩余不一致。

### 专项流程

初始化、完整索引生成、Header生成、Entries生成、数据库结构索引、Curation、人工评审和故障恢复，只按当前AOCI Guide或工具在对应阶段返回的指令、命令和安全停点执行。

不预加载、不猜测，也不自行重建这些专项流程。平台调用方式、请求格式、批次上限、审批规则、索引格式细节和恢复步骤由对应Guide、工具说明、模型Prompt和CLI帮助按需提供。
<!-- aoci:end -->
