# NBA×AWS CV Agent

> **让 AI 像球员一样看比赛** —— 把 NBA 官方单机位转播还原成"决策现场"：每位球员是一个有限感知的 Agent，自研 BasketJEV 模型重建"他为什么在这一秒做出这个决策"，用真实比赛画面验证，以专业战术讲解级的画面叠加与同步解说交付。

![CI](https://github.com/CharlesLiuZC/NBA-AWS-CV-Agent/actions/workflows/aws-ci.yml/badge.svg)
![Team](https://img.shields.io/badge/Team-41-blue) ![Code](https://img.shields.io/badge/Broadcast%20Code-12-orange) ![Decision](https://img.shields.io/badge/BasketJEV-91.4%25%20acc-green) ![Commentary](https://img.shields.io/badge/%E8%A7%A3%E8%AF%B4LoRA--45.7%25-brightgreen)

**为什么不一样：**

- **球员 Agent 化**：`world_model/player_agent.py` 只读注意力锥裁剪后的局部观测（可见队友/对手/空档/压迫，严禁读全局真值）——要理解他为什么这么传，先承认他没看见右底角的空位；决策预测 acc **91.4%**（显著性 Welch t=+2.34σ，16 连全量）
- **不是数字仿真，是决策前缀重建**：BasketJEV 用球员历史数据+T0-2s 感知窗口+概率决策输出还原决策现场，再用真实画面对照验证——张量版超 LLM 文本同任务 **+41 个百分点**，边界清晰可答辩
- **会撤回比会画图更重要**：六类 metamorphic 撤回测试锁定——抽掉证据，结论自动退场（withdrawn 的结论绝不重新出现在画面上）；每句解说词标注 O观测/D派生/S情景/F官方 四类话语来源

**Team 41** · Broadcast Code 12 · 珠海初赛 2026-10-10 / 澳门决赛 2026-10-11
详细技术叙事：[`docs/specs/2026-10-09-项目核心思路全景阐述.md`](docs/specs/2026-10-09-项目核心思路全景阐述.md)

---

## 🏀 最终成品

**真实 CCTV 转播帧上的原生成片**（native 渲染引擎，非 mock）：2560×1440@30 H264/AAC，13.7s/411 帧，音画对位滞后 ≤5.02ms，成片 SHA 溯源。

| 成品 | 说明 | 证据 |
|---|---|---|
| <img src="docs/assets/readme/dense_labels_frame.png" width="480" alt="真实叠加成片帧"/> | **成片实帧**（2560×1440@30 H264，13.7s/411 帧）：逐人实名标签（Sengun/Tate/Amen/Irving/Doncic）+引线对位——音画对位滞后 ≤5.02ms，成片 SHA 溯源 | `artifacts/broadcast_graphics_engine_20261009/render61_completion_report.json` |
| <img src="docs/assets/readme/approved-arrow.png" width="360" alt="受信箭头渲染"/> | 走廊式箭头：只在 typed immutable 证据链齐备时才画方向 | `artifacts/pytest-graphics-contracts-61-arrowfinal-20261009/` |
| <img src="docs/assets/readme/illustrative_spatial.svg" width="360" alt="空间控制示意"/> | 高斯空间控制场：每一块球场空间属于谁 | `world_model/gaussian_control.py` |
| <img src="docs/assets/readme/illustrative_paths.svg" width="360" alt="跑位路径示意"/> | 战术讲解式跑位路径叠加 | `world_model/space_control.py` + `viz_pack/` |

| 交付物 | 硬数字 |
|---|---|
| 叠加成片引擎 | 201 PASS 合同测试（图形引擎 Root 验收），音画对位 ≤**5.02ms** |
| 可视化包 `viz_pack` | 计划即合同：同一份渲染计划产出成片与网页 viewer，20 用例全绿 |
| 解说生成 | omni LoRA v9：解说损失 4.156 → **2.256（-45.7%）**，hero 回合三件套 19/19 |
| 决策模型 BasketJEV | acc **91.4%**，vs v2 显著性 t=+2.34σ/+3.95σ（12 seed 双确认） |

## ⚡ Quickstart（2 步）

```bash
# 1) 安装
pip install -r cv/requirements.txt        # Python 3.12
# 2) 跑通：真实比赛片段 → 感知链 → 可视化包 → 合成回真实帧
python cv/scripts/run_pipeline.py --profile bench --max-seconds 20
python -m viz_pack facts --run-dir artifacts/runs/<run_id> --out artifacts/vizpacks/<run_id>
python -m viz_pack compose --pack artifacts/vizpacks/<run_id> --video <比赛mp4>
```

<details>
<summary>训练/解说线入口（点击展开）</summary>

```bash
# BasketJEV 决策模型（H800 训练链）
basketjev/scripts/auto_night2.sh           # 过夜链：mmap→finetune→calibrate→evaluate
# 解说 LoRA（Qwen2.5-Omni 基座）
python /root/autodl-tmp/v9/train_omni_lora.py --adapter v9
# 知识库检索（双层 RAG）
python knowledge_base/scripts/query_aws_kb.py "<问题>"
```

</details>

## 🧠 核心思路：决策前缀的重建

传统路线两个极端都走不通：纯 CV 事件检测知道"发生了什么"但不知道**为什么**；纯 LLM 讲故事没有画面证据。我们取中间态——在决策时刻 T0，重建"他看到了什么、知道什么、最可能怎么选"：

1. **确定性感知**：球场边界（court48 关键点+单应变换进球场平面）、球员骨骼（YOLO-pose+ByteTrack，切镜检测防轨迹串段）、球衣归属、裁判、球位置——画面里固定的东西全部视觉模型检测；三源融合（pose/记分牌/音频）三选二才起判，conf<0.6 只叠加不解说；
2. **球员 Agent 化**（创新①）：10 名球员=10 个 Agent。`PlayerObservation` 从 FrameState 裁剪出每人的可见世界（注意力锥≤90° 周边视觉），叠加身体/技术画像与**高斯空间控制场**（24×13 网格，自研推导、永不冒名官方 Gravity），`value.py` 给出候选动作的决策价值（openness/risk/gravity_pull；官方 xfg 恒 N/A 禁猜）；
3. **BasketJEV 决策还原**（创新②，自研）：张量化的 `[T0-2s, T0]` 感知前缀 → 决策分布 → 真实比赛画面对照验证。**边界：不是数字孪生/物理仿真**——是"历史数据+当下感知+概率输出+画面验证"的数据驱动还原。

## 🏗️ 系统架构

```mermaid
flowchart TB
    V["NBA 转播视频(单机位)"] --> CV["cv/ 确定性感知链<br/>YOLO-pose+ByteTrack · court48单应标定<br/>球衣归属 · 裁判 · 球 · 三源融合(三选二)"]
    CV --> WM["world_model/state_builder<br/>唯一writer · WorldState JSONL · 双时间轴"]
    WM --> PA["world_model/player_agent<br/>球员Agent×10 有限感知(注意力锥裁剪)"]
    PA --> GC["gaussian_control + space_control<br/>高斯空间控制场 24×13"]
    PA --> VAL["value.py 决策价值<br/>openness/risk/gravity_pull"]
    WM --> WR["WindowRace 时间竞争包络<br/>球先到 vs 防守先到(三值verdict)"]
    VAL --> BJ["basketjev/ BasketJEV<br/>决策还原 acc 91.4%"]
    BJ --> VIZ["viz_pack/ 计划即合同<br/>叠加成片+网页viewer+SRT/VTT"]
    WR --> VIZ
    WM --> NAR["agent/commentator<br/>多层RAG(GraphRAG+NaiveRAG) 人格化解说"]
    VIZ --> AWSX["aws/ CDK 三栈<br/>S3 versioned RunBundle+current pointer<br/>CloudFront 交付 · ClaimGate 证据链"]
    NAR --> AWSX
```

<details>
<summary>纯文本版架构图（可按图 grep 代码）</summary>

```
NBA 转播视频 ──→ cv/rtchain 感知链(YOLO-pose+ByteTrack / cv/spatial 单应标定 / cv/identity 球衣归属)
                   │  有界队列(背压) · cv/events 三源融合(pose/记分牌/音频 三选二)
                   ▼
              world_model/state_builder (唯一 writer, 双时间轴 source_t/occurrence)
                   │
        ┌──────────┼─────────────────┐
        ▼          ▼                 ▼
  player_agent×10  WindowRace     BasketJEV (basketjev/)
  (attention_cone  (联合情景包络   (T0-2s感知→概率决策→真实画面验证)
   有限感知裁剪)    三值verdict)
   ├ gaussian_control 高斯空间控制场
   └ value.py 决策价值(xfg恒N/A)
        └──────────┼─────────────────┘
                   ▼
     viz_pack (计划即合同) ──→ native成片 + 网页viewer + SRT/VTT
     agent/commentary (knowledge_base/ 双层RAG) ──→ 人格化解说(四级降级链)
                   ▼
     aws/ CDK 三栈 ──→ S3 versioned RunBundle → CloudFront(ClaimGate)
```

</details>

## ☁️ 为什么全押 AWS：从分散算力到一体化流水线

本项目经历过两种工程形态的完整对比——这是最痛也最有说服力的迭代：

**Before（分散模式，2026-10 初）**：在 AutoDL / 恒源云等算力平台间反复租卡（抢卡难、实例更换即资产丢失），数据靠 tar/scp/aria2 在本地与云端之间大流量往返（一次迁移压垮过 sshd、踩过 symlink 死链、中断后分片补传），存储散落在各平台临时盘 + OSS + 本地多块盘——数据选型、存储、训练、公共数据调用彼此割裂，每换一个环节就换一套工具和账号，工程精力被平台间的"搬运"吞掉。

**After（AWS 一体化，现行架构）**：

```mermaid
flowchart LR
    subgraph BEFORE["分散模式(过去)"]
        direction LR
        A1["AutoDL/H800 租卡"] <--tar/scp 往返--> L1["本地盘"]
        A2["恒源云租卡"] <--aria2 断点补传--> O1["OSS 临时桶"]
        L1 <--"到处找工具"--> O1
        A3["4090 实例"] <-.-> A1
    end
    subgraph AFTER["AWS 一体化(现在)"]
        direction LR
        S3["S3 统一数据湖<br/>versioned RunBundle<br/>(唯一权威源 current pointer)"] --> SM["训练/推理<br/>(SageMaker/EC2 实测)"]
        SM --> SF["StepFunctions 编排<br/>InputManifest→RunBundle"]
        SF --> AC["Bedrock + AgentCore<br/>解说Agent(同码换模型)"]
        AC --> CF["CloudFront 交付<br/>ClaimGate 证据链"]
    end
    BEFORE == "CDK 一处 IaC 定义全部" ==> AFTER
```

一体化带来的真实变化：
- **一处定义**：CDK 三栈 IaC 描述全部基础设施（`aws/cdk/app.py`），CI 里 synth+模板校验即验证——不再手工在各平台控制台间切换；
- **单一权威源**：所有分析产物是 S3 versioned RunBundle + current pointer（If-Match 条件写），训练数据/模型/发布件同源可溯——不再"同一份数据存了五个地方"；
- **训练已实测上云**：omni v7 解说模型在 AWS 完成自主训练收官；决策/感知模型训练链（H800）与 AWS 侧通过统一 manifest 对接；
- **自动化流水线**：StepFunctions 编排感知→分析→渲染→发布，失败可从任意环节重放（Run 生命周期幂等）——不再人工盯着五六个平台的任务队列。

> 措辞纪律：CDK synth 通过 ≠ 云端调用证据；上述 AWS 侧能力以 IaC+CI 实测为准，云端部署按主办方配给时序推进（事实与目标态分开陈述）。

## 📊 指标一览（全部可溯源）


| 域 | 指标 | 数值 | 证据件 |
|---|---|---|---|
| 感知 | court48 / shottype_cls / referee / ball | 0.995 / 0.996 / 0.988 / 0.909 | 训练 run 报告 |
| 决策 | BasketJEV v3B acc | **91.4%**（t=+2.34σ/16 连） | `artifacts/audits/h800_harvest_1009/` |
| 架构对照 | 张量 vs LLM 文本同任务 | **+41pp**（93.2% vs 52%） | 阶梯实验记录 |
| 解说 | omni LoRA v9 损失 | **2.256（-45.7%）** | `artifacts/audits/v9_eval/v9_eval_judgment.json` |
| 画面 | 音画对位滞后 | ≤**5.02ms** | `render61_completion_report.json` |
| 知识库 | 双层 RAG 语料 | 7536 篇/4700 万字符/47 场英文转写 | `knowledge_base/` |
| 治理 | CI / AOCI 认知索引 | 11 步全绿 / 365 Entry | `.github/workflows/aws-ci.yml` |

## 📈 训练与实验可视化（全部真数据重绘）

以下图**不是示意图**：每张由仓库内原始训练产物（loss 曲线 JSON / 逐 seed eval 报告 / 锁定评测矩阵）用 matplotlib 重绘，图右下角标注数据源路径，可逐数字溯源。

| 图 | 说明 | 数据源 |
|---|---|---|
| <img src="docs/assets/readme/loss_convergence_bands.png" width="440" alt="loss 收敛带"/> | **loss 收敛带**：v2（8 seeds，蓝）vs V3-B（12 seeds，橙）训练损失——半透明带=逐 seed 震荡范围，实线=均值；V3-B 收敛更深更稳 | `loss_curves_all.json`（20 条全量曲线） |
| <img src="docs/assets/readme/seed_significance.png" width="440" alt="seed 显著性"/> | **seed 显著性双面板**：每个点=一次独立 seed 全量评测；V3-B 对 v2 的提升经 Welch t 检验——acc **t=+2.34σ**、macroF1 **t=+3.95σ**，16 连全量双确认 | `SEED_VARIANCE.txt`（8+12 seed 逐个 acc/F1） |
| <img src="docs/assets/readme/v9_commentary_ladder.png" width="440" alt="解说阶梯"/> | **解说 LoRA 阶梯**：baseline 4.156 → v4 → v5 → v9b → v9 **2.256**，全场最优 **-45.7%**（锁定评测集，跨版本可比） | `v9_eval_locked2.json`（阶梯 5 值） |
| <img src="docs/assets/readme/perception_models.png" width="440" alt="感知模型对比"/> | **感知模型 vs 旧资产基线**：court48 **0.995** / shottype **0.996** / referee **0.988** / ball **0.909**——四个自训练模型全部越过旧资产可用线 | 各模型训练 run 报告（m7_*.json） |
| <img src="docs/assets/readme/loss_landscape_v3b.png" width="440" alt="loss 超平面"/> | **loss 超平面**：V3-B 决策模型在两个主权重方向张成的曲面上，收敛点落在深谷——训练动力学可视化 | H800 训练节点 viz 产物（v3b, seed 1315） |
| <img src="docs/assets/readme/capability_radar.png" width="380" alt="六维能力雷达"/> | **六维能力雷达**：感知/决策/解说提升/画面同步/知识库/治理——各维取自上表实测数字归一化，无自评虚高 | 上表指标一览归一化 |

![AWS GPU 训练看板](docs/AWS_GPU_TRAINING_DASHBOARD.png)

## 🛠️ 技术栈

| 层 | 技术 |
|---|---|
| 感知 | YOLO11（pose/detect/cls，自训练×4 模型）· ByteTrack · PySceneDetect · OpenCV · 单应标定 |
| 世界模型 | 纯 Python 可审计推导（注意力锥/高斯空间控制/决策价值/WindowRace 包络） |
| 决策/解说 | BasketJEV（自研张量模型）· Qwen2.5-Omni LoRA（Thinker q/k/v/o r16）· LAYA 教师蒸馏 |
| 知识库 | LightRAG（GraphRAG）· 向量检索 v11（≈84k）· enwiki/47 场转写语料 |
| 标注飞轮 | 自建云端标注器 + CVAT · 千问3.8-VL/GLM-5.3-flash 辅助标注 · 人工复核三级闭环 |
| 云 | AWS CDK 三栈 · StepFunctions · S3 versioned+current pointer · Bedrock/AgentCore · CloudFront |
| 质量 | pytest 四环境共绿 · mutation testing（AST 变异+覆盖门）· metamorphic 撤回测试 · GitHub Actions 11 步 |

## 📁 项目结构

```
cv/            感知链与事件融合(rtchain/events/identity/spatial)
world_model/   唯一 writer 世界模型(state_builder/player_agent/gaussian_control/value)
basketjev/     自研决策模型(训练/评测/基线/数据管线)
viz_pack/      可视化包构建器(计划即合同:plan/raster/frontend/manifest)
agent/         解说 Agent(commentator/personality/MCP 工具层)
knowledge_base/ 双层 RAG 语料与检索(7536 篇)
aws/           CDK 三栈(cdk/api-lambdas/pipeline-worker/agent-runtime/web)
tools/         标注/训练/审计工具链(30+ 脚本)
tests/ cv/tests/ aws/tests/   四环境测试面
docs/specs/    技术方案与审计存档
```

## ✅ 测试与质量门禁

- **CI 11 步**：依赖安装 → AOCI 认知三卷 → compileall → pytest（四环境收集面）→ agent 离线测试 → aws 单测 → docker 双镜像 → CDK synth → 模板/工作流校验，全绿；
- **mutation testing**：`tools/quality/mutation.py` AST 变异体 runner——只有 JUnit 断言失败才算 kill，import/超时/运行时错误单独分类，基线覆盖门拒绝未触达变异点；
- **撤回测试**：六类 metamorphic（证据移除/几何失效/身份遮蔽/假设扰动…）——claim 必须随证据撤回，产品端 WITHDRAWN 结论有隐藏门控；
- **话语纪律**：四类话语（O/D/S/F）+ `relative_score`≠概率 + 无校准证据的 `calibrated_probability` 恒 null——自研指标永不冒名官方 Gravity/xFG。

## 🔄 数据与训练工作流

```
自建标注平台(云端) + CVAT 分工标注
        ↓ 视觉模型预标注 → 千问3.8-VL/GLM-5.3-flash 辅助 → 人工复核
黄金集收割(golden_harvest) → 重训(golden_retrain) → 低置信队列(golden_queue)
        ↓ 锁定评测集(键+泄漏校验)跨轮验证
4 感知模型 + BasketJEV + 解说 LoRA(H800 过夜链: mmap→finetune→calibrate→evaluate)
```

## 🧩 与同类工作的差异

参照 [BasketEvent](https://github.com/zhangyu2003/BasketEvent)（转播事件理解数据集+基线，已做三份外部评估审计）：BasketEvent 停在"**事件识别**"；本项目向前两步——**球员 Agent 化的决策前缀重建**（有限感知+身体画像+概率决策）与**证据撤回机制**。项目裁定：BasketEvent 不进训练链（保持主链零污染），赛后作 Teacher 参照。

## 📖 深读文档

- [项目核心思路全景阐述](docs/specs/2026-10-09-项目核心思路全景阐述.md) —— 230 行叙事母版（感知→世界模型→BasketJEV→知识→AWS→可视化）
- [README 高分写法报告](docs/specs/2026-10-09-README高分写法报告.md) —— 万星 README 标杆规律
- [提交链接评审动线与成品页改造方案](docs/specs/2026-10-09-提交链接评审动线与成品页改造方案.md)
- [冠军产品架构与决赛方案](docs/specs/2026-10-06-冠军产品架构与决赛方案.md) —— 证据导演总纲

## 📄 团队与许可

**Team 41** — NBA×AWS 黑客松（2026-10 珠海初赛/澳门决赛）。感知与训练、可视化引擎、解说 Agent、AWS 云架构、质量审计五线并行开发；里程碑与分工见 `agent/REPORT_BOARD.md`，架构决策见 `docs/adr/`。

> 本仓库所有指标附可复现证据（审计件/测试/判定矩阵）；措辞区分"实测"与"目标态"——CDK synth 通过 ≠ 云端调用证据，AWS 云端部署按主办方配给时序推进。
