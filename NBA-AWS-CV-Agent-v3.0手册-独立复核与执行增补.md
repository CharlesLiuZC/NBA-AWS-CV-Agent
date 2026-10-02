# NBA-AWS-CV-Agent v3.0 工程执行手册 — 独立复核与执行增补

> 复核日期：2026-10-02 ｜ 复核人：WorkBuddy（本工作区侧）
> 复核对象：《NBA-AWS-CV-Agent_冠军冲刺工程执行手册_v3.0.md》+ 配套《repository-audit.md》
> 关系：本文是对 v3.0 的**事实核查 + 证据桥接 + 执行补强**，与前一份《技术实现深度分析-主报告》（基于旧版路线图）配合使用。
> **总口径：执行以 v3.0 为准；前份报告的模型生态与标定技术细节继续有效。**

---

## 0. 结论先行

1. **v3.0 与我的前份报告在工程判断上高度收敛，且比旧版路线图严格得多**：我指出的 4 个缺失模块（球、事件、队伍归属、镜头切换）v3.0 全部覆盖并给了更严谨的处理（球 `z_state=unknown`、指标置空机制、转场强制 reset）。姿态降级为 P2、指标只做代理且不冒充官方——与我前份报告的核心建议一致。**按 v3.0 执行，不需要返工。**
2. **v3.0 的事实核查基本全部通过**：TrackTrack 默认追踪器、AgentCore 调用链、NBA glossary 定义、AWS 官方博客——今日逐项独立验证为真（证据见 §2）。其"独立核查"质量可信。
3. **v3.0 最大的盲区是它的编写环境看不到本工作区**：repository-audit 显示其 `sources/` 为空、目标仓库 404。它标注"未实测/未取证"的关键事项，**本工作区（D:\Desktop\NBA AWS）有实际证据**（§3）——"已有初步球员追踪"为真，且性能数据可对 Gate 0 直接复用。
4. **两处需要今日就动的补强**：① AgentCore 部署走 **CodeZip（默认，免 Docker）** 可绕开 Windows 容器构建坑，但注意旧 pip 包 `bedrock-agentcore-starter-toolkit` 会 shadow 新 CLI；② Region 直接锁定 **ap-southeast-1（新加坡）**——AgentCore 已在 15 区域可用，新加坡是广州到 AWS 的最低延迟点。
5. **吞吐预期有了同型号实证**：Ryzen 9 7940HX + RTX 4070（8GB）上 YOLO11n 实测 62–65 FPS（同行评审 benchmark）——640@10Hz 分析目标大概率轻松达成，瓶颈更可能在解码/标定/队列，benchmark 重点应放在端到端 state age 而非裸推理。
6. **AWS 权限是唯一的红色阻塞项，且 v3.0 的 Gate 0 漏查一项**：除 Bedrock/AgentCore 权限外，必须当日验证 **CDK bootstrap 权限**（`agentcore deploy` 底层走 CDK；受限账号常见拒点）和**现场网络到 AWS 的连通性**。

---

## 1. v3.0 vs 前份深度分析报告：结论对照

| 前份报告（基于旧路线图）的判断 | v3.0 的对应处理 | 复核结论 |
|---|---|---|
| 缺失模块①球检测 | P1 小球专用检测；空中球 `ball_image_xy` + `z_state=unknown`，不映射地面 | ✅ v3.0 更严谨（我连"不画伪轨迹"都没强调到这一层） |
| 缺失模块②投篮事件 | P0「一个可靠事件触发器」+ 持球/出手可人工锚定但来源可见；训练型投篮模型 P2 | ✅ 一致，v3.0 给了降级路径 |
| 缺失模块③队伍归属 | P0 轻量 team/攻守 assignment 或人工核验；**未知时指标置空** | ✅ 一致，v3.0 的置空机制是加分项 |
| 缺失模块④镜头切换过滤 | P0 转场重置；track 只在镜头命名空间内有效 | ✅ 一致 |
| 姿态降级为展示层/不上 133 点 | RTMPose 整体 P2，冻结后再说 | ✅ v3.0 砍得更彻底，认同 |
| 标定是最大风险，人工兜底第一天建 | P0 自动运动标定 + 逐帧有效性门控；人工关键帧只能 `origin=manual` 明示 fallback，**不得是唯一主路径** | ⚠️ v3.0 比我严格：人工兜底不能当主 demo 唯一标定来源。这条要在 10/3 门禁里死守 |
| Gravity 代理 Σexp(−λd) | `gravity_proxy_eq_defenders`，λ=1.5m 待校准 | ✅ 同族公式；λ 取 0.5–1.5m 都合理，用两段训练视频校准后冻结 |
| 时间线 10/7 冻结 | **10/7 候选版本、10/8 冻结、10/9 出发** | ⬅️ 以 v3.0 为准，前份报告的每日门禁表作废 |
| 「凡能离线预计算的绝不现场实时」 | **赛规硬要求第 3 段首次运行逐帧在线计算，禁缓存冒充实时** | ⬅️ v3.0 为准。我旧建议与赛规冲突处已全部让位：离线预计算只允许用于 DEV 剪辑演练，验收路径必须真实在线 |

## 2. v3.0 关键事实核查（2026-10-02 独立验证）

| # | v3.0 的论断 | 核查结果 | 证据 |
|---|---|---|---|
| 1 | ultralytics 默认 tracker 已变为 TrackTrack，必须显式 `tracker="bytetrack.yaml"` 并锁版本 | **属实**。v8.4.63 起新增 OC-SORT / Deep OC-SORT / FastTracker / TrackTrack 四款，内置共 6 款；TrackTrack（Shim et al., CVPR 2025，TPA+TAI）为不传参时的默认 | v8.4.171 官方 track 文档原文："TrackTrack is the default tracker" |
| 2 | AgentCore Runtime 调用为 `InvokeAgentRuntime`，IAM 需 `bedrock-agentcore:InvokeAgentRuntime` | **属实**。boto3 `bedrock-agentcore` client，`invoke_agent_runtime(agentRuntimeArn, runtimeSessionId, payload, qualifier)` | AWS AgentCore 官方 quickstart |
| 3 | `agentcore deploy` / `--dry-run` CLI 路径 | **属实但有更新**：CLI 现为 **npm 包** `@aws/agentcore`（Node 20+）；`--dry-run` 支持；**默认构建类型 CodeZip 打包 zip 上传 S3，不需要 Docker**（Container 类型才需要） | AgentCore CLI 官方文档 |
| 4 | Bedrock 模型访问需要申请 | **已放宽**：官方现口径"foundation models 默认开通"（Nova/Claude/Llama/Mistral）；非基础模型才需 model access 步骤 | AgentCore 官方文档 Prerequisites |
| 5 | Region 需在部署时核查 | **已查实**：AgentCore 在 15 区域可用（含 **ap-southeast-1 新加坡**、ap-northeast-1 东京）；Runtime/Memory/Gateway/Identity/Observability 全区域齐 | AWS AgentCore FAQ + endpoints 文档 + 区域支持表 |
| 6 | NBA glossary 对 xFG / Gravity 的定义 | **属实且更细**：xFG%="average NBA player…given player tracking details"；**GRAV=Average defensive pressure drawn above expected**；Gravity **只在 5 名球员+球都在前场且非篮板时计算**；内外线以 **20 英尺**分界；底层 DEF PS 为**专有算法** | nba.com/news/inside-the-game-stat-glossary（2025-10-21 版） |
| 7 | AWS 官方 NBA 技术文章存在，且官方系统能力远超本项目 | **属实**：该文（2026-01-22）讲 **Leverage Score**——LightGBM 胜率模型（3 季/3,700 场/50 万回合训练），每回合 3–5 个反事实情景并行推理，信用分配到 10 名球员；tracking **25fps**；xFG 三输入=**defender proximity + shot location + shooter skill**；Shot Difficulty 端到端延迟 10–12s | AWS for M&E Blog |
| 8 | v3.0 审计中"目标 GitHub 端点均 404" | **大概率是私有仓库或网络问题，不是生态消失**：今日同一台机器匿名抓 ultralytics(62,139★)/ByteTrack/mmpose/CVAT 的 API 全部正常。**建议 Gate 0 在蛟龙主机上重跑 repo 核查**，并确认 `CharlesLiuZC/NBA-AWS-CV-Agent` 是私有还是未建 | 本机 GitHub API 快照对比 |

## 3. 证据桥接：v3.0「未取证」事项在本工作区的实际证据

v3.0 编写时其本地镜像为空。以下是对其"未实测/未确认"清单的桥接（证据均在本机 `D:\Desktop\NBA AWS`）：

| v3.0 存疑项 | 本工作区证据 | 对 Gate 0 的意义 |
|---|---|---|
| "已有初步球员追踪，未实测" | `_annot/work/tracks.jsonl`：frame/t/players[id,bbox,conf,kpts17] 格式，160 帧 9s 处理完（**约 17.8 fps 处理速率**），检测 conf 0.74–0.87；`_annot/work/track_log.txt` 记 TRACK_DONE | "初步追踪"为真 ✅；但注意：**0.5s 抽稀采样**（frame 0/1/2 对应 t=3880.0/3880.5/3881.0），并非逐帧全量——实时链需重测逐帧模式；tracker 算法、模型版本、权重 SHA 仍待按 Gate 0 取证 |
| "约 6 场 CCTV 1080p，未盘点" | `videos/` 下 51 个 mp4；`_corpus/` 10,818 张 jpg；`_annot/out/yolo_export/labels/` 已有 YOLO 格式标注（class 0=player） | 素材量大于聊天口径；**仍需按 v3.0 §15 核查授权与域偏移**（CCTV→腾讯转播），51 段不等于可训练复杂模型 |
| "仓库/代码不可审计" | `_crawl/`（44 py 爬虫）、`_pack/`（12 py）、`out/`、`scripts/` 在本工作区；取流链路（cKey AES-128-CBC 破解）见 `progress.md` | 真实代码资产在本地不在 GitHub 镜像；建议 Gate 0 的 Repo 审计直接在本工作区做，并尽快建 git 基线（HEAD/分支/锁文件当前都没有） |
| "知识库尚无有效产物" | `夺冠作战手册.md`、`技术路线全景与决策文档.md`（含 Annotation JSON 总线设计）、`人体骨骼与球路预判-全渠道技术检索.md` 等 8 份调研文档 | 知识库"无产物"的判断**不准确**——调研资产很厚；缺的是把 JSON 总线 schema 落成 v3.0 §13 的 `schemas/` 目录 |

## 4. 吞吐预期（同型号实证，供 10/3 benchmark 对标）

- **同行评审 benchmark**（ScienceDirect 2025，ADAS 场景）：Ryzen 9 7940HX + RTX 4070 8GB + Win11 环境下，**YOLO11n 62–65 FPS**（640 输入），YOLOv8n 65–75，YOLOv12n 70–73；YOLO11n mAP@50-95 80.6。
- 社区实测：RTX 4070 桌面版 YOLOv8n 约 2.3ms/帧（640，PyTorch）；TensorRT FP16 导出后 nano 级模型 1.2–3.2ms 档（RTX 3060/3070 数据外推）。
- **推论**：4070 Laptop 有功耗墙折损，但 **640@10Hz 分析大概率轻松**（检测只占 10–30ms/帧预算的小头）；真正要吃满预算的是**解码 + 标定逐帧更新 + 队列/渲染**。10/3 benchmark 按 v3.0 §8.1 执行，但把观测重心放在 **state age p50/p95 与队列行为**，不是裸 mAP/FPS。
- **TensorRT 注意**：engine 与 CUDA 版本/GPU 架构强绑定——**必须在蛟龙 16 Pro 本机导出本机用**，不能从别的机器拷贝。

## 5. v3.0 可补强的 7 个执行细节

1. **CDK bootstrap 权限列入今日 AWS Gate**：`agentcore deploy` 底层用 CDK  provisioning；赛方/公司受限账号最常见的拒点不是 Bedrock 而是 CDK bootstrap 角色。今日 preflight 加一项：`agentcore deploy --dry-run` 或 CDK bootstrap 状态检查，失败当天升级账号管理员。
2. **Windows CLI 坑**：若主机装过旧 pip 包 `bedrock-agentcore-starter-toolkit`，它会 shadow 新的 npm `agentcore` 命令（PATH 冲突，Windows 高发）——先 `pip uninstall bedrock-agentcore-starter-toolkit` 再 `npm i -g @aws/agentcore`。
3. **Region 建议直接锁 ap-southeast-1（新加坡）**：广州/赛场网络到新加坡 RTT 最低（典型 40–80ms），AgentCore 全功能可用；同时把"现场网络到 AWS 的连通性+RTT"列入 10/3 live 源 B 的网络预案（赛场 Wi-Fi 对 AWS 出站不可假设）。
4. **攻守半场方向判定补进 schema**：`nearest_defender_distance_m` 依赖攻守标签，但 v3.0 未写进攻方向怎么来。篮球每节换边，建议：`segment` 级 `offense_direction` 字段（left/right basket），来源 `manual_anchor|rule` 二选一，规则版=该 segment 内攻方球员 x 坐标中位数半场聚类；**未知时按 v3.0 惯例置空**，不猜。
5. **gravity_proxy 形态向官方对齐（零成本加分）**：官方 GRAV 是"above expected"、仅前场阵地战计算、20 英尺拆内外线。建议 proxy 也：① 只在 5 人+球过前场半线的帧计算；② 汇报值 = 球员均值 − 数据池均值（above-expected 形态）；③ 有余力按 20ft（6.1m）拆两档。这样解说词可以精确对齐官方口径而不越界宣称复现。
6. **runtimeSessionId 别每次新 UUID**：quickstart 示例每次 invoke 生成新 session，会丢掉会话连续性。解说若需要"上一个回合…这回合…"的连贯叙事，按 `segment_id` 固定 session id；segment 切换即换 id——恰好与 v3.0 的 segment 有效性门同构。
7. **演练 run 与验收 run 的 UI 隔离**：v3.0 已有 `cache_bypass_reason=competition_holdout`，补一条：UI 的 run 徽章把 `REHEARSAL` 与 `FINAL ACCEPTANCE` 也做成不可混淆的一等状态，防止彩排录屏被误当验收证据（评委真会倒放检查）。

## 6. 两份文档的分工（最终口径）

| 文档 | 角色 |
|---|---|
| **v3.0 工程执行手册** | **执行基准**：范围切割（P0/P1/P2）、实时不变量、质量门、冻结清单、风险台账——一律照此执行 |
| 前份《技术实现深度分析-主报告》 | **技术参考库**：模型生态快照（star/license/维护度）、标定技术细节（DeepSportRadar 基线/TVCalib/合成数据速成法）、rtmlib 免 mmcv 部署（P2 启用 RTMPose 时用）、Roboflow 球/球场关键点数据集（P1 小球检测用）、CVAT AI 预标注 |
| 本文 | 事实核查记录 + 证据桥接 + 补强项；与 v3.0 冲突处以 v3.0 为准 |

---

*复核完。下一步建议：今天（10/2）按 v3.0 Gate 0 表执行，把本工作区证据（§3）直接填进 `artifacts/audits/gate0/`，AWS 侧加验 CDK bootstrap 与新加坡 Region。*
