# HANDOFF — NBA AWS 黑客松工作区

> 更新时间：2026-10-02 13:05 ｜ 新会话先读本文件再行动

## 项目目标
腾讯云深度赛场黑客松：赛方腾讯体育 NBA 官方转播输入 → 本地实时 CV（检测/跟踪/运动标定）→ 带 freshness 的球场状态 → 代理指标 → 事件事实快照 → **真实部署的 AWS Bedrock AgentCore Runtime** 实时解说。
**硬约束（用户确认 P0）**：AgentCore 真实部署调用 + 现场实时处理；第 3 段验证视频首次运行逐帧在线计算，禁预生成/缓存冒充实时。

## 执行基准文档（重要）
- **以《NBA-AWS-CV-Agent_冠军冲刺工程执行手册_v3.0.md》为执行基准**（在 `C:\Users\Charles\.codex\.chatgpt-projects\g-p-6abd33523b38819184c27c2cfe957883\outputs\nba-aws-cv-agent-v3\`，含 docs/ 与 research/ 配套）。
- 本工作区两份分析为其补充：`NBA-AWS-CV-Agent-v3.0手册-独立复核与执行增补.md`（事实核查+证据桥接+7 条补强）、`NBA-AWS-CV-Agent-技术实现深度分析-主报告.md`+`资料总索引.md`（模型生态/标定技术参考库，基于旧版路线图，时间线部分已作废）。

## 时间线（v3.0 口径，勿用旧版）
10/2 T0 Gate 0 → 10/3 T1 实时链+最小 AgentCore 部署 → 10/4 T2 自动标定门禁+全链首通 → 10/5 T3 10 分钟 soak+参数冻结 → 10/6 T4 演练 1 → **10/7 T5 候选版** → **10/8 T6 冻结+演练 3** → 10/9 出发。

## 当前状态（10/2）
- ✅ 感知层已跑通（本机证据）：`_annot/work/tracks.jsonl`（bbox+kpts17，160 帧/9s≈17.8fps，conf 0.74–0.87，0.5s 抽稀）；`_annot/out/yolo_export/labels/`；`videos/` 51 场；`_corpus/` 10818 jpg。
- ✅ v3.0 事实核查完成：TrackTrack 默认 tracker 属实（须显式 bytetrack.yaml+锁版本）；AgentCore npm CLI @aws/agentcore + CodeZip 免 Docker + InvokeAgentRuntime 属实；NBA glossary（GRAV=above expected、仅前场计算、20ft 分界）与 AWS Leverage Score 博客均核实。
- ⬜ 今日 Gate 0：①本工作区 Repo 审计+建 git 基线；②640/960 benchmark 框架；③AWS preflight **加验 CDK bootstrap 权限**，Region 锁 **ap-southeast-1 新加坡**；④live 源 A/B adapter；⑤schema v0.1。
- ⬜ Windows 坑：先 `pip uninstall bedrock-agentcore-starter-toolkit`（会 shadow npm agentcore CLI）。

## 关键决策（已定论，勿反复）
1. 检测 YOLO11 + 显式 `tracker="bytetrack.yaml"` + 锁 ultralytics 版本（默认 tracker 已变 TrackTrack，勿依赖默认值）。
2. 实时不变量：播放/分析解耦、有界队列丢旧帧、转场强制 track reset、空中球 `z_state=unknown`、状态超龄 stale 不展示、云端不回写 CV 真值。
3. 指标只做代理且禁止冒充官方：`nearest_defender_distance_m / space_creation_delta_m / gravity_proxy_eq_defenders`（λ=1.5m 待校准）；形态向官方对齐=仅前场计算+above-expected 表达+20ft 拆分。
4. RTMPose/球专用检测=P1/P2；砍范围顺序：姿态→球→第三指标→动画→实名→知识库；永不砍：live 标识、有界队列、freshness、迟到丢弃、AgentCore 真实调用、质量置空、10 分钟 soak、3 次演练。
5. 标定：自动运动标定为主（逐帧有效性门控，coverage≥90%、重投影 ≤8/15px、脚点误差 ≤0.60m），人工关键帧只能 `origin=manual` 明示 fallback，不得是唯一主路径。
6. 硬件：蛟龙 16 Pro（7940HX+RTX 4070 Laptop 8GB）主链；YOLO11n 同型号实测 62–65 FPS，瓶颈在解码/标定/队列不在检测；TensorRT engine 必须本机导出。
7. 数据纪律：2 段训练+1 段验证/测试为权威划分；CCTV 51 段仅外部开发候选（先核查授权与域偏移）；第三段禁预生成答案，冻结后首跑。

## 风险与坑
- **AWS 未开通=唯一红色阻塞**：10/2 必须发出申请并验 CDK bootstrap；10/5 仍无真实调用则升级高危。
- v3.0 编写环境看不到本工作区（其 sources/ 为空、GitHub 404）——其"未实测"清单以本工作区证据为准（见复核增补 §3）；目标仓库 CharlesLiuZC/NBA-AWS-CV-Agent 404=私有或未建，Gate 0 重查。
- Bash 工具在本机不稳定（ls/head command not found）→ 用 Glob/Read/Write/PowerShell 替代。
- 现场网络到 AWS 连通性不可假设，列入 10/3 网络预案。

## 关键文件地图
- 执行基准：v3.0 手册（Codex outputs 目录，路径见上）
- 复核增补：`NBA-AWS-CV-Agent-v3.0手册-独立复核与执行增补.md`
- 技术参考：`NBA-AWS-CV-Agent-技术实现深度分析-主报告.md`、`...-资料总索引.md`
- 战略背景：`夺冠作战手册.md`、`技术路线全景与决策文档.md`（JSON 总线+D1-D8 门禁）、`人体骨骼与球路预判-全渠道技术检索.md`（球检测结论）
- 数据：`_annot/`、`videos/`、`_corpus/`；取流链路：`progress.md`、`work/`、`out/`

## standing 规则（Charles 设定）
务实高效；每轮结束更新本 HANDOFF；上下文近界先 compact；大文件放 D 盘；PowerShell 语法优先；Python 输出带 PYTHONIOENCODING=utf-8。
