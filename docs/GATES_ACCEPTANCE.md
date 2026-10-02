# GATES_ACCEPTANCE.md — 门禁、验收与赛日 Runbook

> 版本：v1.0 ｜ 生成：2026-10-02 ｜ 上游：[README.md](./README.md)（口径）｜ 需求：[PRD.md](./PRD.md)｜ 选型：[TECH_STACK.md](./TECH_STACK.md)｜ 数据：[DATA_CONTRACT.md](./DATA_CONTRACT.md)
> 用法：每日开工/收工只看本文档；门禁不绿不放行；**AWS 未开通是当前唯一红色阻塞项**。

---

## 0. 团队分工与 Owner 矩阵

> 依据《夺冠作战手册》§7 分工微调。角色代号：**轨道A** = 用户423773 + 亮哥（数据/指标/语料，比赛日"人工校对官"）；**轨道B** = 咔咔段（AWS/Agent/渲染/前端）；**演示官** = 待指定（口才最好的人，专职路演）。

| 模块 | Owner | 协同 | 交付物 |
|---|---|---|---|
| L1 感知（检测/跟踪） | 轨道A | 轨道B | tracks 数据进 JSON 总线 |
| L2 空间（标定 M0–M7） | 轨道A（映射表 HITL）| 轨道B（管线） | segments（H/门控） |
| L3 身份（八模块+HITL 工具） | 轨道A | 轨道B（工具工程） | identity 字段+校对工具 |
| L4 事件（四源投票器） | 轨道A（规则/词检）| 轨道B（工程） | events |
| L5 指标（官方优先/自算兜底） | 轨道A | — | metrics |
| L6 语义（Bedrock 五段式） | 轨道B | 轨道A（语料） | narration |
| L7 TTS/混音 | 轨道B | — | 音轨 |
| L8 渲染（Remotion+OpenCV） | 轨道B（咔咔段） | — | O1 成片 |
| L9 部署（CDK/AgentCore） | 轨道B | — | O2/O3/O4 |
| 前端五交互 | 轨道B | — | O2 |
| 路演剧本 | 演示官 | 全员 | 技术轮+高管轮稿 |

**三人互备（S30 解法）**：另两人各必须会 `cdk deploy`、管线触发、HITL 工具（照本文 Runbook 可执行级别）。互备演练安排在 10/6 演练 1。

---

## 1. Gate 0（T0 = 10/2 当日，全项过才进 T1）

| # | 检查项 | 方法 | 通过标准 | 状态 |
|---|---|---|---|---|
| G0-1 | **AWS 权限：Bedrock + AgentCore** | `aws bedrock list-foundation-models --region ap-southeast-1`；确认 Sonnet 4.6 / Qwen3-235B 在区 | 两个模型 id 可见 | ⬜ |
| G0-2 | **AWS 权限：CDK bootstrap**（v3.0 复核漏查项，受限账号最常见拒点） | `agentcore deploy --dry-run` 或 CDK bootstrap 状态检查 | 无 AccessDenied；失败当天升级账号管理员 | ⬜ |
| G0-3 | **网络连通性 + RTT** | 现场网络（家庭/会场模拟）ping + API 调用到 ap-southeast-1 | RTT ≤150ms 且稳定 | ⬜ |
| G0-4 | **Windows CLI 坑清理** | `pip uninstall bedrock-agentcore-starter-toolkit` → `npm i -g @aws/agentcore`（Node 20+） | `agentcore --version` 正常响应 | ⬜ |
| G0-5 | **Repo 审计 + 建 git 基线** | 本工作区（`D:\Desktop\NBA AWS`）当前无 git；确认 `CharlesLiuZC/NBA-AWS-CV-Agent`（GitHub）是私有还是未建；建立 git 基线 + 推私有仓库 + Portal 绑定 | HEAD/分支/锁文件就绪 | ✅ 基线已推送（2026-10-02，commit ad49ab4，main 分支；.gitignore 已排除数据/权重/会话日志/逆向产物；Portal 绑定待 AWS 账号） |
| G0-6 | **本工作区证据归档** | `_annot/work/tracks.jsonl`（2Hz 抽稀、conf 0.27–0.87）、`_annot/work/identity.json`（6 人 HITL：Amen Thompson/Clint Capela/Naji Marshall/Klay Thompson 等）、`_annot/batch_state.json`（117 窗口）、`_annot/batch/features_all.csv`（全场特征矩阵）、`_annot/out/yolo_export/labels/`（57 txt）、`runs/pose_finetune/weights/best.pt`（Box mAP50 0.847/Pose 0.837）→ 复制/登记到 `artifacts/audits/gate0/` | 证据清单可复查 | ✅ 落档 `artifacts/audits/gate0/DATA_ASSETS_AUDIT.md`（2026-10-02） |
| G0-7 | **benchmark 框架** | 搭 640/960 双档 benchmark 脚本；观测重心 = state age p50/p95 + 队列行为（**不是裸 mAP/FPS**） | 脚本可跑出首份报告 | ✅ 框架就绪 + 首份报告已归档（2026-10-02，`artifacts/benchmarks/bench-20261002-145908.json`：640@10Hz 零丢帧 age p50=32ms；逐帧档 29.8fps > 25fps 源） |
| G0-8 | **schema v0.1 定稿** | 本目录 DATA_CONTRACT.md 即定稿；落 `schemas/annotation.schema.json` | 校验器对样例 JSON 通过 | ⬜ |
| G0-9 | **素材授权与域偏移核查**（v3.0 §15 口径【待取证-v3.0原文】） | 盘点 `videos/` 51 段 CCTV 源与腾讯转播的域差；确认 2 训练段+1 holdout 段权威划分 | 划分表落档 | ✅ 完成（2026-10-02）：域偏移实证（480p 腾讯域 players/frame≈0.1 vs 1080P CCTV 域 2.9）；权威划分 v2：TRAIN-A/B + HOLDOUT(t=9600–9700 冻结) 见 `artifacts/audits/gate0/DATA_ASSETS_AUDIT.md` |
| G0-10 | **P0 模型下载启动** | TECH_STACK §13 六项（faster-whisper large-v3 空壳必补） | 下载任务后台启动 | ⬜ |

**红线提醒**：10/2 必须发出 AWS 账号申请（若未发）；**10/5 仍无 AgentCore 真实调用 → 升级高危**（HANDOFF 口径）。

---

## 2. 每日门禁 D1–D8（每个都是假设验证，不过则砍）

| # | 假设 | 验证方法（10/4 前自账号/本地） | 通过标准 | 不过则 | Owner | 日期 | 状态 |
|---|---|---|---|---|---|---|---|
| D1 | AgentCore+CDK 双路径可部署 | `agentcore deploy` 跑通 hello-agent（CodeZip 免 Docker）；alpha L2 `cdk synth` 无错 | 双路径至少一条稳 | 主线切稳的那条；双败=架构级事故，立即上报 | 轨道B | 10/3 | ⬜ |
| D2 | 检测+跟踪真实转播够用 | 两队各 10 段 48s 片段，测 ID switch 率/帧率；ByteTrack vs Deep-EIoU 对比 | 主轨迹段 ID switch ≤2 次/段 | 换 tracker 重测；仍败→L2 半自动 | 轨道A | 10/3–10/4 | ⬜ |
| D3 | 标定精度够（自动主路径） | 自动运动标定 vs 手动单应对比：重投影误差+战术板目视；门控 coverage/脚点误差 | 重投影 ≤8px；coverage ≥90%；脚点 ≤0.60m【待取证-v3.0原文：数值出处】 | 人工 fallback 标注 `origin=manual`（**不得为唯一主路径**） | 轨道A | 10/4 | 🔶 首轮实现+验证完成（2026-10-02）：管线全通（keypoints 模式，ECC 实测停用）；首个 valid 段 reproj p50=7.9px≤8 ✓；阵地战段 coverage 0.5-1.0；**未整体达标**——映射表需再精化（mid/low 点位语义）+检出增强，见 TECH_STACK §2 L2 实测结论。**L2↔L4 集成完成（2026-10-02 晚）**：`detect_events.py` 单命令内联标定（`spatial/alignment.py` 切镜分段索引）→ 姿态事件 foot（踝点优先）投影三带过滤（场外 2-60ft 丢 / >60ft 单应外推爆炸=无证据保留 / 场内 dist≤35ft）+ 同段 1.5s 庆祝连发抑制 → 150s 实战段姿态候选 22→11（估误报 2-4 个 <5 ✓），3 个 conf=1.00 双源 make 全保留（2 个带 zone），zone 覆盖 9/14（其余按 I-2 诚实置空）；证据 `artifacts/runs/20261002-164143-0362da728ad6/events-l2l4.json` |
| D4 | 号码 OCR 投票后可用 | 1080p 裁剪测试集 | 投票后准确率 ≥95% | 降级为"名单先验+HITL 专岗" | 轨道A | 10/4–10/5 | ⬜ |
| D5 | Remotion 48s 渲染 <5min 且网页同步 | 渲染+前端联调；**云端实渲中文+数字+粗体样片**（arm64 Lambda） | 达标且音画无漂移、无方块字 | 切 OpenCV 渲染为主线 | 轨道B | 10/5 | ⬜ |
| D6 | 事实校验 pass 拦得住数字错误 | 20 条含错文案金标集 | 拦截率 ≥90% | 校验规则加严；仍败→解说词人工终审 | 轨道B | 10/6 | ⬜ |
| D7 | 端到端 <30min | 两队各一次全流程彩排 | 达标且无人工干预崩溃 | 检查并行度（感知与语料准备并行化） | 轨道B | 10/6–10/7 | ⬜ |
| D8 | HITL 校对闭环 <20min | 注入 3 类典型错误演练 | 修完→重渲染→上线 ≤20min | 校对工具简化到"只改 JSON 不重渲整片" | 轨道A | 10/7 | ⬜ |

**裁决规则**（技术路线 §7）：D1–D4 不过 → **砍王牌保主线**（先砍 Ghosting 再砍 Play Finder）；D5 不过 → 切 OpenCV 渲染；D7 不过 → 检查并行度。

**附加门禁（v3.0 特有，与 D 门禁同级）**：
- **Soak 门（10/5 T3）**：连续 10 分钟 live 源播放，队列不涨、无 OOM、freshness 阈值内、播放零卡顿；
- **Holdout 真实在线门（10/8 演练 3 内）**：第 3 段验证视频**首次运行逐帧在线计算**，日志证明 `online_first_pass=true`（NFR-7）；
- **演练 3 次（10/6、10/7、10/8）**：全流程含发布与前端验证，每次演练 run 徽章 REHEARSAL 明示。

---

## 3. 每日冲刺表（10/2–10/9，v3.0 时间线口径）

| 日期 | 全队主线 | 关键产出 | 门禁 |
|---|---|---|---|
| 10/2 (T0) | Gate 0 全项 + schema v0.1 | git 基线、benchmark 框架、证据归档 | Gate 0 |
| 10/3 (T1) | 实时链（解耦/有界队列/freshness）+ 最小 AgentCore 部署 | hello-agent 真实调用日志 | D1 |
| 10/4 (T2) | 自动标定门禁 + 全链首通（视频→JSON→叠加预览） | 首个端到端 REHEARSAL run | D2、D3 |
| 10/5 (T3) | 10 分钟 soak + 参数冻结（λ=校准值锁定、阈值锁定） | soak 报告；冻结参数表 v1 | D4、D5、Soak |
| 10/6 (T4) | 演练 1（全流程+发布）+ 事实校验 pass + 三人互备演练 | CloudFront URL 首次全真发布 | D6、D7 |
| 10/7 (T5) | **候选版本**：五交互+王牌 A（Play Finder）+ 路演稿第一轮写完内部试讲 | 候选版 run + 路演 v1 | D8 |
| 10/8 (T6) | **冻结 + 演练 3**（含 holdout 真实在线首跑） | FINAL_ACCEPTANCE 候选 | Holdout 门 |
| 10/9 | 只修 bug；**离线演示包**（本地成片+`vite build` 静态包 file:// 可开+Agent 对话预录屏）；彩排"断网讲满 7 分钟"；赴珠海 | 离线包 + 冻结清单 | — |

**冻结纪律**：10/8 T6 冻结后只修 bug 不加功能；比赛日 16:00 二次功能冻结（S31）。

---

## 4. 赛日 Runbook（10/10，分钟级）

### 4.1 白天（07:50–18:00）——只做三件事

| 时段 | 动作 | 责任人 |
|---|---|---|
| 08:00 | 抽签结果 → 锁定考试视频分支（火箭 or 独行侠）→ 全队切换对应知识库/语料/预演数据；**在作品中做抽签标识**（合规要求） | 全员 |
| 09:00–12:00 | 端到端彩排第 1 次（同队自备视频全流程：上传→分析→标注→渲染→发布→前端验证），修管线 | 轨道B 主控 |
| 13:00–16:30 | 亮点打磨（高光定格/Copilot/图表联动）；**16:30 前完成彩排第 2 次并发布 CloudFront URL 到 Portal**（早交，之后不断覆盖更新） | 轨道B |
| 全天 | **每完成一个功能就 push**（20:00 只取最后一次 commit） | 全员 |

### 4.2 黄金 120 分钟（18:00–20:00）

| 时段 | 动作 | 责任人 |
|---|---|---|
| 18:00–18:10 | 拿到视频 → S3 上传 → 触发管线（Step Functions 应已预热） | 轨道B |
| 18:10–18:50 | CV 跑完 + 事件 JSON 生成；**人工校对官专职校对关键事件**（出手/进球/挡拆时间点对齐官方数据） | 轨道A（校对官） |
| 18:50–19:20 | 解说词生成+审校 → TTS → Remotion 渲染成片 → MediaConvert 字幕 → CloudFront 刷新 | 轨道B |
| 19:20–19:40 | 前端全链路自检（评分 AI 视角走一遍 RUBRIC.md）；URL 提交 Portal | 轨道B + 演示官 |
| 19:40–20:00 | **冻结**：不再改代码；19:45 前最终 commit；预录备份视频确认可播放 | 全员 |

**铁律：19:30 前完成首次提交，绝不卡 20:00。**

### 4.3 翻车预案（对应 PRD §6 降级链）

| 故障 | 动作 |
|---|---|
| CV 崩 | 降级链 L2（半自动）→ L3（预渲染模板+官方数据） |
| 渲染崩 | OpenCV 兜底（同一 JSON） |
| Bedrock 限流 | 模型路由自动切 Qwen3-235B |
| URL 崩 | 回滚上一个 CDK deploy（**每次 deploy 打 git tag**） |
| 网络 | 离线演示包（10/9 备好） |

---

## 5. 风险台账（S1–S31 摘要 + 本目录新增）

> 完整解法见《风险-技术解法全景映射.md》；此处只列**门禁可跟踪项**。

### 5.1 顶级风险（需每日站会过）

| ID | 风险 | 等级 | 对策落点 | 跟踪门禁 |
|---|---|---|---|---|
| **R0** | **Region 冲突**（裁定 ap-southeast-1 vs 赛规 us-east-1） | 红 | README §2.2 回退三条件 + 回退动作清单 | Gate 0-1/2/3；模拟环境实测 |
| R1 | AWS 账号未开通/权限不足（CDK bootstrap 拒点） | 红 | Gate 0-1/2；10/5 无真实调用升级高危 | Gate 0 |
| R2 | 官方数据格式/粒度未知 | 橙 | 适配器双版本预设（逐回合/赛季聚合）；自算全链路可独立成立 | T2 首通时验证 |
| R3 | 转播切镜致单应/跟踪断裂 | 橙 | M0–M7 + segment 命名空间 + 切镜静默 | D2/D3 |
| R4 | 身份错误→解说事故 | 橙 | 三级融合+HITL 3 分钟闭环 | D4/D8 |
| R5 | 现场网络到 AWS 不可假设 | 橙 | Gate 0-3 RTT 实测 + 离线演示包 | Gate 0、10/9 |
| R6 | v3.0 原文缺失（7 项待取证） | 黄 | README §3 清单；取得原文后 diff | 持续 |

### 5.2 工程/呈现风险速查

| ID | 风险 | 一句话对策 |
|---|---|---|
| S1 | GPU 配额/不可用 | CPU 降级版 RTMO-t 4worker（1–13min 可接受）+ 配额 Day0 提额 |
| S3 | IAM 漂移 | 一切 IAM 走 CDK 声明；管线心跳自检断点 10s 可见 |
| S5 | 现场依赖拉取失败 | ECR/S3 镜像与依赖预热；ffmpeg/KLT 全离线 |
| S9/S18–S25 | 呈现层翻车（字体/自动播放/SPA/免登录/首屏） | TECH_STACK §9.4 + 《风险映射》§6.2 十项检查表（赛日前打勾） |
| S23 | 标注密度爆炸 | 视觉密度预算纯函数检查（≤4 类标注+≤2 文字） |
| S26 | 现场断网 | 10/9 离线演示包 + 断网彩排 |
| S30 | 关键人单点 | 三人互备（§0） |
| S31 | 赛日手痒加功能 | 16:00 功能冻结；决赛后清单文档化 |

**纪律红线**（违者全队通报）：repo 私有 + Portal 绑定只读授权（选错联系组委会 reset）；不嗅探比赛系统；不滥用账号；外部密钥只进 Secrets Manager 绝不进仓库；港澳通行证+签注提前确认。

---

## 6. 最终验收表（提交前 19:00 评分 AI 视角全跑一遍）

### 6.1 三个必须自证

- [ ] CloudFront URL 公网无痕窗口可打开（Chrome+Safari+手机三视角）
- [ ] `cdk synth` 无错；单 app 可重复部署；全部资源 Region=ap-southeast-1（或已按 README §2.2 回退）
- [ ] `agentcore invoke` 有真实响应日志（截屏归档）
- [ ] AgentCore 部署于 Agent 服务（Runtime+Gateway+Memory）

### 6.2 机器分自检

- [ ] 服务清单 12 必须 + ≥6 加分项真实在用（ARCHITECTURE.md 每项一行理由）
- [ ] 无硬编码密钥（扫描器跑过）；Secrets Manager 就位
- [ ] repo 结构符合 PRD §7.1"评分 AI 可读"形状
- [ ] README 第一屏：CloudFront URL + 一图架构 + 三个必须自证清单 + **无夸大宣传**（评委是内行）
- [ ] 最后一次 commit ≤ 19:45（20:00 只取最后一次）

### 6.3 人工分自检（准确度）

- [ ] 每个解说断言的数字可追溯到 Annotation JSON（事实校验 pass 日志）
- [ ] 每个指标叠加带来源徽标（官方/自算）
- [ ] 置信度可见；不确定项置空而非编造
- [ ] 抽签标识已在作品中呈现
- [ ] 比分牌/名单/号码与官方数据人工核对无冲突

### 6.4 人工分自检（观感）

- [ ] 高光定格放大无音画漂移（time_map 校验）
- [ ] 战术板 PiP 与主画面同步（招牌镜头）
- [ ] 五个必做交互全部可用
- [ ] 标注不遮挡球与持球人；视觉密度预算通过
- [ ] 中文无方块字（arm64 Lambda 实渲样片确认）；TTS 全名单试听通过（含两队全主力姓名读音）
- [ ] run 徽章 FINAL_ACCEPTANCE 正确显示

### 6.5 实时链自检（NFR-1–7）

- [ ] holdout 首次运行日志：`online_first_pass=true`、逐帧、时间戳与提交吻合
- [ ] 队列水位记录：全程有界、丢帧计数在日志
- [ ] state age p95 ≤500ms（渲染展示路径）
- [ ] 转场 track reset 生效（抽查 2 个切镜点）

---

## 7. 待取证清单（滚动维护）

| # | 项 | 状态 | 负责人 |
|---|---|---|---|
| 1 | v3.0 原文 7 项引用（README §3） | 待取得外部路径文件 | 用户423773 |
| 2 | 标定门禁数值出处（8/15px、0.60m、90%） | 随 #1 | 轨道A |
| 3 | MediaConvert 队列默认并发数 | 现场确认（夺冠手册遗留） | 轨道B |
| 4 | Polly Zhiyu Neural 确切状态 | 现场确认（Standard 兜底） | 轨道B |
| 5 | AgentCore CDK alpha 包 stable 与否 | `agentcore deploy` 路径则无此问题（D1 双路径已覆盖） | 轨道B |
| 6 | 考试视频是否含解说音轨 | 18:00 拿到即验（适配器已就位） | 校对官 |

## 8. 变更记录

| 日期 | 版本 | 变更 | 作者 |
|---|---|---|---|
| 2026-10-02 | v1.0 | 初版：Gate 0 十项、D1–D8 门禁、赛日 Runbook 分钟级、风险台账（含 R0 Region）、最终验收表 | 规划 agent |
