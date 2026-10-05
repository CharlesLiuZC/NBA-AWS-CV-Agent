# 2026-10-05 冠军路线缺口分析包

本目录把两份核心方案、冠军路线地图、当前代码和真实产物收敛为一套可直接执行的架构与任务基线。它是分析设计交付，不是生产实现、训练、部署或外部服务验收。

## 阅读顺序

1. [`00-冠军路线缺口与完整技术实施方案.md`](./00-冠军路线缺口与完整技术实施方案.md)：最终架构决定、模块职责、接口、降级和迁移路线。
2. [`01-接口与数据契约现状.md`](./01-接口与数据契约现状.md)：字段级契约冲突、版本策略和 DTO 对齐。
3. [`02-模块缺口与Gate证据矩阵.md`](./02-模块缺口与Gate证据矩阵.md)：当前代码/产物证据、E0–E4 等级和 Gate 边界。
4. [`03-分阶段实施任务与验收标准.md`](./03-分阶段实施任务与验收标准.md)：P0/P1/P2、五日排期、Owner、估时、退出条件、验证命令和比赛日 runbook。
5. [`04-权威资料核验与方案勘误.md`](./04-权威资料核验与方案勘误.md)：模型、论文、NBA/AWS 指标、AgentCore 的一手资料核验及内部勘误。
6. [`05-交付校验记录.md`](./05-交付校验记录.md)：最终离线校验结果、共享源码时点差异和实际/建议验证边界。
7. [`contracts/nba_world_contracts.schema.json`](./contracts/nba_world_contracts.schema.json) 与 [`contracts/examples/`](./contracts/examples/)：拟议机器合同和合法示例。
8. [`必要证据清单.json`](./必要证据清单.json)：实现/验收时需要收集的最小证据索引。

## 一眼结论

- 用户裁定的 Gate1 予以保留；当前直接证据支持真实 run 的逐帧 WorldState JSON，但同一产物的 `court_xy` 为 0/4,468，平均约 6.0 人/帧，因此“强事实状态”和“下游同源闭环”仍未完成。
- WorldState v2 是唯一事实源。v1 的 ft 语义不变；v2 canonical 的线上枚举值为 `court_m_fullcourt`（x 宽、y 长），raw/native ft 留在 provenance/compat。派生 DTO 各自保留 1.0.0 版本并回指 WorldState 2.0.0，不随事实源版本自动一起升级。旧 Annotation JSON 只作为可重建兼容视图。
- 共享状态生成十个轻量局部观察；不可见 actor 的派生 Graph/Space/Pressure 也必须按可见邻域和允许历史重算，不能间接泄漏隐藏状态。
- Policy 动作倾向、动作概率、xFG 和 value 分开；第一版 RulePolicy 与 0.5–1.5s rollout 可独立交付，未校准 DV、GravityProxy、Student、TTS 和 AWS 都不得阻塞基础闭环。
- 广播单视角按 2D 真值、2.5D 近似处理；foot anchor、H 生命周期、空中球、180° 身体轴、裁判和 unknown slots 都进入合同与测试。
- 正式数据 schema 当前未知。比赛日按 game_id+日期+正式 roster、schema discovery、单位/粒度和 exact event join 接入；歧义 quarantine/null，公开 API 不冒充主办方数据。
- 播放时间用 `TimelineSegment(type, source_range, output_range, occurrence_id, rate)`；output 连续前进，source 可定格或倒回，同一 source 可多次播放，因此不要求全局可逆。
- 10 月 9 日冻结。10 月 8 日晚未过自身 gate 的增强项关闭 feature flag，规则、本地 bundle 和字幕路径必须完整。

## 本次实际做过的验证

- 四份必读文档已逐字检查；两份用户附件与仓库副本 SHA-256 一致。
- 当前 742 帧 WorldState/cone/graph 产物做了只读逐行解析与字段计数。
- 当前主工作树 `cv/tests agent/tests` 本轮结果为 44 passed；此前隔离修复副本的 69 项不计入当前主源结果。
- 代码入口、旧合同、renderer/commentator/AWS CDK 做了只读审计。
- 外部高风险主张只用模型厂商文档、模型卡、原论文、NBA/AWS 官方资料核验。
- 拟议 JSON schemas/examples 做离线解析/校验；具体结果记录在 01 文档和本目录日志更新中。
- 最终契约校验为 schema 自检通过、合法示例 11/11、结构负例 6/6 被拒绝、语义负例 2/2 被拒绝；主协调又独立复核 schema 和 11 个合法示例，均为 0 issues。
- Markdown 相对链接、变更范围和文本一致性在定稿时离线检查。

本次没有训练、全视频运行、模型/API 调用、云部署、凭据读取/打印、生产代码修改或文件删除。03 中的 CLI、测试、训练和部署步骤是后续实施合同；不能当作本轮已执行证据。

随附 ZIP 只包含本分析目录中的 Markdown/JSON 契约与验证说明，不包含仓库源码、视频、环境文件或凭据。`00/README` 中指向 `docs/CHAMPION_ROADMAP.md` 等锚点的相对链接依赖原仓库目录；推荐将 ZIP 解压回 `docs/champion_gap_analysis/2026-10-05/` 对应位置阅读，以保留这些链接。

## 输入锚点

- [`docs/CHAMPION_ROADMAP.md`](../../CHAMPION_ROADMAP.md)
- [`NBA_AWS_10月5日至10月9日_冠军路线研发作战手册.md`](../../champion_plan/NBA_AWS_10月5日至10月9日_冠军路线研发作战手册.md)，附件/仓库 SHA-256：`1DC649F3B41169BE29D73F719BEA9E5745D1ECFEE9232F3EA38F6EB7B9E2662F`
- [`NBA_AWS_CV_Agent_本次对话完整逐字稿.md`](../../champion_plan/NBA_AWS_CV_Agent_本次对话完整逐字稿.md)，附件/仓库 SHA-256：`33F4C8B8E6C155664C215C9F9215A701123C748EF1EABA724BE21CA34A8BC304`
- 分析时 Git HEAD：`1190dc1ad19972ed39621e5f763e6d7ad571048c`；交付复核时共享 HEAD：`0d7ea20fc91f25d874e92d5b999213cff0e773cf`。

共享工作树在原审计窗口后出现 `world_model/player_agent.py` 与 `world_model/ball_possession.py`。本包只对它们做了有界存在性/内容/hash 复核，没有执行或接入验收；它们当前仍不满足拟议 v2 的局部派生防泄漏、概率语义和持球 unknown 合同，不能据“文件存在”判定 PlayerAgent、Policy 或球状态 Gate 完成。

## 实施时的变更纪律

- 在现有 dirty 工作树上只增量修改已分配文件，不覆盖其他会话内容。
- 新 player-agent 放 `agents/player/`，反事实放根 `counterfactual/`；保留现有 `agent/commentator/`。
- AWS 在现有 `aws/cdk/`、`aws/api-lambdas/`、`aws/tool-lambdas/`、`aws/agent-runtime/`、`aws/pipeline-worker/` 上修，不另起重复目录。
- 任一阶段写入新 run 目录并生成 manifest/checksum；失败件保留。
- 未经用户逐次确认不删除文件、临时件或缓存。

