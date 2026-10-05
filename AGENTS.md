# NBA×AWS 黑客松 · 全局指令（所有 Agent 必读）

> 🏆 **冠军路线令(2026-10-05 04:00 用户裁定,最高优先级,全体 Agent/会话开局必读)**:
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
