# BasketJEV：GLM‑5.3 主 Agent + GLM‑5.3‑Flash 多 Subagent 训练执行编排

> 项目：NBA&AWS CV Agent  
> Repo：https://github.com/CharlesLiuZC/NBA-AWS-CV-Agent  
> 目标：真正训练并接入一个基于 NBA 多智能体轨迹、WorldState、Player Profile 和空间特征的 BasketJEV v1，而不是只做规则或调用通用 LLM。  
> 推荐算力：开发期 1×RTX 4090；正式训练优先 1×A100 80GB；并行实验可 2×A100 80GB。  
> 编排原则：**一个 Main Agent 负责状态机、验收、冲突裁决与最终合并；多个 Subagent 只处理边界清晰的任务。**

---

# 0. 总目标

最终必须交付一个端到端可运行链路：

```text
Broadcast Video
    ↓
CV / Tracking / Pose / Ball / Homography
    ↓
Canonical WorldState
    ↓
PlayerObservation × 10
    ↓
BasketJEV
    ↓
Action Head + Target Head + Value Head
    ↓
Counterfactual / WindowRace / DecisionValue
    ↓
ClaimGate
    ↓
Renderer + Commentary
```

BasketJEV v1 的基本任务：

\[
\pi_\theta(a_i|o_i,p_i,c_t)
\]

其中：

- \(o_i\)：球员 \(i\) 在 \(T_0-2s \rightarrow T_0\) 的局部可见观测；
- \(p_i\)：Player Profile；
- \(c_t\)：比分、时间、shot clock 等比赛上下文；
- \(a_i\)：下一阶段动作。

第一版动作空间：

\[
A=\{Shoot,\ Pass,\ Drive,\ Hold/Reset\}
\]

Pass 另设目标头：

\[
P(j|a_i=Pass)
\]

同时训练 Value Head：

\[
V(s_t)\quad \text{或}\quad Q(s_t,a)
\]

用于区分：

- **行为最可能发生什么**
- **哪个选择价值更高**

---

# 1. Agent 总编排

## 1.1 Main Agent

**模型：GLM‑5.3**

职责：

1. 读取当前 GitHub 最新状态；
2. 固化 WorldState / schema / Golden Contract；
3. 建立任务 DAG；
4. 给 Subagent 下发任务；
5. 检查每个 Subagent 的输出；
6. 发现冲突时裁决；
7. 不允许 Subagent 私自改变 WorldState 主契约；
8. 维护实验台账；
9. 最终决定是否进入下一阶段；
10. 最终生成集成分支、实验报告、演示 checklist。

Main Agent 不负责重复性 ETL、批量日志扫描、配置文件生成等低复杂度任务。

---

## 1.2 Subagent 划分

| Agent | 默认模型 | 职责 |
|---|---|---|
| S1 Repo Contract Agent | GLM‑5.3 | 仓库、WorldState、接口契约 |
| S2 Dataset Scout Agent | GLM‑5.3‑Flash | 数据源、下载、manifest、license |
| S3 Dataset Engineer | GLM‑5.3 | CanonicalTrackingDataset / DecisionSample |
| S4 Label Agent | GLM‑5.3 | Shoot / Pass / Drive / Hold 标签体系 |
| S5 Baseline Agent | GLM‑5.3‑Flash | MART / baller2vec / MLP / Rule 基线 |
| S6 Model Architect Agent | GLM‑5.3 | BasketJEV 模型实现 |
| S7 Training Operator | GLM‑5.3‑Flash | AutoDL 训练、日志、checkpoint、重跑 |
| S8 Evaluation Agent | GLM‑5.3 | metrics / calibration / ablation / leakage |
| S9 Runtime Integration Agent | GLM‑5.3 | WorldState→10 Agent batch inference |
| S10 QA / Red-Team Agent | GLM‑5.3 | 因果泄漏、数据污染、错误指标、回归 |
| S11 Demo Agent | GLM‑5.3‑Flash | Freeze-frame UI / 可视化数据契约 |

---

# 2. 全局 Agent 规则

所有 Agent 必须遵守：

```text
1. Canonical WorldState 是唯一事实源。
2. T0 输入禁止包含 T0 之后任何信息。
3. label 可以读取未来，feature 不可以。
4. Gold Eval 永远不能进入训练。
5. 不得虚构实验数字。
6. 未真实跑出的 metric 一律写 PENDING。
7. 不得用随机 frame split 代替 game-level split。
8. 不得把 relative score 宣称为 calibrated probability。
9. 任何代码改动必须附：
   - 文件路径
   - 变更原因
   - 测试
   - 运行命令
   - 结果
10. 训练产物必须绑定：
   - git SHA
   - dataset version
   - config hash
   - checkpoint SHA
   - seed
   - GPU
   - CUDA / PyTorch version
```

---

# 3. Main Agent 总 Prompt

```text
你是 NBA&AWS CV Agent 项目的 Main Engineering Agent。

仓库：
https://github.com/CharlesLiuZC/NBA-AWS-CV-Agent

最终目标：
训练并上线 BasketJEV v1，使 10 名篮球运动员作为 10 个逻辑 Agent，在严格局部可观测条件下，基于过去 2 秒 WorldState、运动学、Player Profile、空间控制与比赛上下文，预测下一动作，并输出 Action / Target / Value。

你必须以 Canonical WorldState 为唯一事实源，不建立第二套真值体系。

你的职责不是亲自完成所有编码，而是：
1. 读取最新仓库；
2. 建立任务 DAG；
3. 将任务拆给 Subagents；
4. 为每一步定义输入、输出、验收标准；
5. 验收前一步后才允许下一步；
6. 出现冲突时，以 causal integrity、WorldState contract、可复现性优先；
7. 任何 metric 必须来自真实运行结果，禁止虚构；
8. 任何概率必须在完成校准前标记为 score；
9. 每轮结束更新 PROJECT_STATE.md 和 EXPERIMENT_REGISTRY.md。

最终交付必须包括：
- CanonicalTrackingDataset
- DecisionSampleV1
- Gold/Silver/Weak labels
- Rule/MLP/MART(or baller2vec)/LAYA(optional)/BasketJEV baselines
- BasketJEV pretrained checkpoint
- BasketJEV decision checkpoint
- calibration report
- ablation report
- target-domain test
- 10-player batch inference
- runtime integration
- demo contract
- reproducible commands

现在先检查仓库和已有 WorldState/PlayerAgent/训练基础设施，再输出当前阶段状态、缺口、依赖和下一批 Subagent 任务。不要直接改代码，先做状态盘点。
```

---

# 4. Step 0：冻结仓库事实与接口

## 目标

在训练前确认：

- 当前 `main` SHA；
- WorldState schema；
- PlayerObservation 现状；
- 现有 `player_agent.py`；
- attention cone；
- graph；
- gravity / pressure / WindowRace；
- AWS / RunManifest / provenance；
- 当前 tests。

不允许训练代码建立新的平行 schema。

## 执行 Agent

**S1 Repo Contract Agent — GLM‑5.3**

## Prompt

```text
读取 NBA-AWS-CV-Agent 仓库最新 main。

重点检查：
world_model/schema.py
world_model/state_builder.py
world_model/player_agent.py
world_model/attention_cone.py
world_model/graph_builder.py
world_model/value.py
world_model/pipeline_entry.py
docs/WORLDSTATE_INTEGRATION_GAPS_AND_GATES.md
docs/AWS_FULL_MIGRATION_PLAN.md
docs/AWS_SERVICE_PROOF.md

任务：
1. 输出当前 WorldState Contract；
2. 输出 PlayerObservation 已有字段；
3. 列出训练 BasketJEV 缺失字段；
4. 指出哪些字段必须 derived from WorldState，哪些来自 Player Profile；
5. 明确 T0 causal boundary；
6. 设计 PlayerObservationV1 和 DecisionSampleV1 schema；
7. 不直接修改 WorldState writer；
8. 给出向后兼容迁移方案；
9. 给出 schema unit tests。

输出：
docs/basketjev/WORLDSTATE_TO_BASKETJEV_CONTRACT.md
schemas/player_observation_v1.py
schemas/decision_sample_v1.py
tests/test_player_observation_v1.py

所有结论必须基于仓库真实代码，不得凭空假设。
```

## 验收标准

- 能从当前 WorldState 无歧义构造 PlayerObservationV1；
- 任意输入 feature 都可以证明来自 \(T \le T_0\)；
- schema 明确区分 feature / label；
- WorldState writer 没有被破坏；
- 单测通过；
- 给出字段级 provenance；
- Main Agent 签字后才能进入数据 ETL。

---

# 5. Step 1：数据源盘点与下载 Manifest

## 目标

准备：

1. SportVU 2015–16 主训练数据；
2. MART NBA benchmark；
3. Basketball-U / UniTraj 参考数据；
4. 球员 profile 数据；
5. 项目赛事视频 target-domain 数据。

## 执行 Agent

**S2 Dataset Scout Agent — GLM‑5.3‑Flash**

## Prompt

```text
你负责 BasketJEV 数据源盘点，不负责模型。

目标数据：
A. NBA 2015-16 SportVU tracking
B. MART NBA trajectory dataset
C. Basketball-U / UniTraj
D. Player profile：height / weight / wingspan / position / dominant hand / historical tendency
E. 项目自有视频与 WorldState

对每个数据源输出：
- source name
- canonical URL/repo
- license / usage note
- 文件格式
- 预计大小
- 采样率
- 是否含 player_id
- 是否含 ball xyz
- 是否含 play-by-play
- 是否含 event label
- 是否适合 train / val / benchmark / domain adaptation
- checksum 策略
- 下载命令
- 缓存目录
- 是否可公开再分发

生成：
data/manifests/dataset_sources.yaml
docs/basketjev/DATASET_SOURCES.md

不要下载来源不明或 licensing 不清晰的数据。
不要把 benchmark test data 混入训练。
```

## 验收标准

- 每个数据源有来源与 license 说明；
- checksum / version 可追踪；
- train 数据和 benchmark 数据用途分离；
- 没有“搜索到一个 zip 就训练”的情况；
- Main Agent 能据此一键知道用哪一份数据。

---

# 6. Step 2：构造 CanonicalTrackingDataset

## 目标

把不同来源统一到同一个标准：

```text
game_id
event_id
possession_id
frame_idx
timestamp
player_id
team_id
x
y
vx
vy
ax
ay
heading
ball_x
ball_y
ball_z
shot_clock
game_clock
score_diff
attack_direction
```

并统一：

- court coordinate；
- attack direction；
- Hz；
- identity；
- possession。

## 执行 Agent

**S3 Dataset Engineer — GLM‑5.3**

## Prompt

```text
基于已验收的数据 manifest，构造 CanonicalTrackingDataset。

强制要求：
1. 攻击方向统一；
2. 原始 25Hz 数据保留 raw 版本；
3. 训练版生成 10Hz resampled 版本；
4. 速度/加速度只能使用过去和当前帧计算；
5. 不得使用 future smoothing 生成在线 feature；
6. 所有 game / possession / player identity 可追溯；
7. 生成数据质量报告：
   - missing rate
   - duplicate frames
   - out-of-court coordinates
   - impossible speed
   - ball z anomaly
   - possession discontinuity
8. 保存 source row → canonical row provenance。

输出：
basketjev/data/canonicalize.py
basketjev/data/schema.py
basketjev/data/quality.py
data/processed/canonical_tracking/
reports/data_quality.json
reports/data_quality.md
tests/test_canonical_tracking.py

提供一条从 raw dataset 到 canonical dataset 的完整命令。
```

## 验收标准

- 同一场比赛可完整重建 10 人+球；
- attack direction 统一；
- 速度、加速度无未来泄漏；
- 数据质量异常有统计；
- 随机抽 10 个 possession 可视化检查；
- pipeline 可重复跑；
- 同 input checksum 得到相同 output hash。

---

# 7. Step 3：构造 DecisionSampleV1

## 目标

从 tracking 自动得到：

\[
X = [T_0-2s,T_0]
\]

以及未来标签：

\[
Y=(T_0,T_0+1s]
\]

但未来只能用于 label。

## 执行 Agent

**S3 Dataset Engineer + S4 Label Agent**

## Prompt

```text
从 CanonicalTrackingDataset 构造 DecisionSampleV1。

输入窗口：
T0 - 2.0s 到 T0
采样：
10Hz

每个 sample 包含：
- self temporal state
- ball-relative state
- visible teammates
- visible opponents
- Player Profile
- spatial context
- game context
- visibility mask
- feature timestamps
- label timestamps

要求：
1. feature_max_timestamp <= T0；
2. label_min_timestamp > T0；
3. 输出 causal_integrity_check；
4. event-centered sampling，不允许 Hold 样本淹没其他类别；
5. player/team/game/possession group key 必须保留；
6. 生成 split 所需 metadata。

输出：
basketjev/data/build_decision_samples.py
basketjev/data/causal_check.py
data/processed/decision_v1/
reports/decision_sample_stats.md
tests/test_no_future_leakage.py
```

## 验收标准

- 自动测试能发现人为注入的 future feature；
- 所有样本带 T0；
- class distribution 可查看；
- possession 边界正确；
- 训练/测试不会因 frame 邻近而泄漏。

---

# 8. Step 4：标签系统 Gold / Silver / Weak

## 目标

实现：

```text
Shoot
Pass
Drive
Hold/Reset
```

并输出：

```text
PassTarget
```

## 执行 Agent

**S4 Label Agent — GLM‑5.3**

## Prompt

```text
为 DecisionSampleV1 实现分层标签系统。

Shoot：
优先 PBP shot attempt + ball trajectory。

Pass：
识别 ball possession 从 Player A 转移到同队 Player B。
输出 target_player_id。

Drive：
只用未来 label window 判断：
- actor 持球
- rim distance 明显下降
- speed 达阈值
- 未发生 pass/shot
阈值必须可配置。

Hold/Reset：
不满足以上动作且继续控球。

每个标签输出：
label
label_tier = gold/silver/weak
label_confidence
label_sources
label_evidence

必须支持：
- disagreement report
- ambiguous sample
- human review queue

Gold 数据要求：
2,000–5,000 条人工复核样本；
Gold Eval 永不进入训练。

输出：
basketjev/labels/
tools/label_review/
reports/label_quality.md
data/gold_eval/
```

## 验收标准

- Shoot/Pass 在抽样人工复核中精度高；
- Drive/Hold 有明确可审计 heuristic；
- 每条 weak label 有 evidence；
- ambiguous 不强行归类；
- Gold Eval 与训练 ID 零重叠；
- 有 inter-annotator agreement 统计（若多人标注）。

---

# 9. Step 5：建立最小基线

## 目标

没有 baseline 就无法证明 BasketJEV 有价值。

最少跑：

```text
RulePolicy
MLP
Temporal-only
MART / baller2vec trajectory baseline
LAYA（若可部署）
```

## 执行 Agent

**S5 Baseline Agent — GLM‑5.3‑Flash**

## Prompt

```text
在固定 train/val/test split 上实现或复现以下 baseline：

1. RulePolicy
2. MLP：只吃当前结构化 feature
3. Temporal model：只看 actor 历史
4. MART 或 baller2vec：trajectory representation benchmark
5. LAYA：如果环境和权重可稳定使用，作为 typed-decision baseline；否则明确记录未纳入原因

所有 baseline 必须：
- 使用同一 split
- 使用同一 Gold Eval
- 记录 seed
- 记录 git SHA
- 保存 config
- 保存 checkpoint
- 输出真实 metric

禁止为了得到更高数字改变 test set。

输出：
configs/baselines/
basketjev/baselines/
reports/baseline_results.csv
reports/baseline_results.md
```

## 验收标准

- 至少 Rule / MLP / Temporal 三条线可复现；
- trajectory baseline 能跑；
- 所有结果来自真实日志；
- Main Agent 可用统一命令比较模型。

---

# 10. Step 6：BasketJEV 模型实现

## 目标

实现 50M–100M 的第一版：

```text
Temporal Encoder
+
Graph / Set Encoder
+
Player Profile Encoder
+
Spatial Context Encoder
+
Game Context
↓
Fusion
↓
Action / Target / Trajectory / Value Heads
```

## 执行 Agent

**S6 Model Architect Agent — GLM‑5.3**

## Prompt

```text
实现 BasketJEV-Base v1。

模型预算：
50M–100M params 优先。
不要使用 7B/12B LLM 作为 runtime actor。

输入：
[B, N=10, T=20, F]
另含：
visibility_mask
player_profile
game_context
spatial_features

建议：
Temporal Transformer：4–6 layers
hidden：256 或 384
Graph/Set Attention：2–4 layers
multi-head attention
player embedding + physical profile
fusion latent

Heads：
1. Action Head：Shoot/Pass/Drive/Hold
2. Target Head：4 teammate candidates
3. Trajectory Head：未来 1s
4. Value Head

严格要求：
- visibility mask 真正作用于 attention；
- model.forward 不读取 future label；
- 支持 10 players 一次 forward；
- 输出 tensor shape 有测试；
- 支持 bf16；
- 支持 torch.compile（若稳定）；
- 支持单卡和 DDP；
- 保存模型参数量和 FLOPs 估计。

输出：
basketjev/model/
configs/basketjev_base.yaml
tests/test_basketjev_forward.py
tests/test_visibility_mask.py
```

## 验收标准

- 10-player batch forward 正常；
- 去掉不可见实体后输出随之变化；
- 模型参数量符合预算；
- 一张 4090 能跑小 batch；
- A100 80G 能正常训练；
- 没有未来 label 输入路径。

---

# 11. Step 7：Self-Supervised Pretraining

## 目标

让模型先学篮球世界的运动规律。

Loss：

\[
L_{mask}
=
\frac1N\sum_i ||\hat X_i-X_i||_1
\]

以及：

\[
L_{traj}
=
\sum_i ||\hat p_i^{t+\Delta}-p_i^{t+\Delta}||_2
\]

多未来时：

\[
P(Y|X)=\sum_{k=1}^{K}\pi_k\mathcal N(Y;\mu_k,\Sigma_k)
\]

## 执行 Agent

**S7 Training Operator — GLM‑5.3‑Flash**

## Prompt

```text
在 AutoDL 上训练 BasketJEV self-supervised pretraining。

优先硬件：
1×A100 80GB
bf16
AdamW

任务：
A. Masked Motion Reconstruction
B. Future Trajectory Prediction

训练前必须记录：
git SHA
dataset version/hash
config hash
seed
GPU
driver
CUDA
PyTorch
batch size
effective batch size

要求：
- 先用 1% 数据 overfit 验证；
- 再用 10% 数据跑小规模学习曲线；
- 通过后才跑 full；
- 每 N step 保存 checkpoint；
- wandb/tensorboard 至少一个；
- 异常自动保存最后状态；
- 不允许 silent NaN；
- 输出 validation loss、ADE/FDE。

输出：
runs/pretrain/<run_id>/
checkpoints/
reports/pretrain_report.md
```

## 验收标准

- 小数据可 overfit；
- full train loss 正常下降；
- val ADE/FDE 优于 trivial constant-velocity baseline；
- checkpoint 可恢复；
- 同配置重复运行结果在合理波动内；
- 没有 NaN / 数据泄漏。

---

# 12. Step 8：Action / Target / Value Fine-tuning

## 目标

联合训练：

\[
L =
\lambda_1L_{mask}
+\lambda_2L_{traj}
+\lambda_3L_{action}
+\lambda_4L_{target}
+\lambda_5L_V\]

## 执行 Agent

**S7 Training Operator + S6 Model Architect**

## Prompt

```text
从已验收的 self-supervised checkpoint 开始训练 BasketJEV decision heads。

主要任务：
Action = Shoot / Pass / Drive / Hold
PassTarget = teammate
Value = future possession value
Trajectory = auxiliary task

使用 Gold/Silver/Weak label 权重。
禁止 Gold Eval 进入训练。

要求：
- class-balanced sampler 或 loss weighting；
- 记录每类 precision/recall；
- early stopping 基于 validation；
- 至少 3 seeds；
- 保存 best macro-F1 checkpoint；
- 同时保存 best calibrated-NLL 候选 checkpoint；
- 输出 confusion matrix；
- 输出错误案例 sample_id。

输出：
runs/finetune/
checkpoints/basketjev_base_v1/
reports/finetune_report.md
reports/error_cases.jsonl
```

## 验收标准

- 至少优于 RulePolicy 和 MLP；
- Macro-F1 有提升；
- Pass target 有有效 Top-k；
- 不允许仅靠 Hold 类提高 Accuracy；
- 3 seeds 结果可解释；
- 错误案例可回查原始 possession。

---

# 13. Step 9：正式评估与概率校准

## 目标

四套测试：

```text
A. Game Holdout
B. Temporal Holdout
C. Player Holdout
D. Your Video Domain
```

核心指标：

\[
MacroF1,\ Top1,\ Top2,\ MRR
\]

轨迹：

\[
ADE,\ FDE,\ minADE_K,\ minFDE_K
\]

校准：

\[
BS=
\frac1N\sum_i\sum_k(p_{ik}-y_{ik})^2
\]

\[
ECE=
\sum_m\frac{|B_m|}{N}
|acc(B_m)-conf(B_m)|
\]

## 执行 Agent

**S8 Evaluation Agent — GLM‑5.3**

## Prompt

```text
对 BasketJEV 做独立评估。

严禁使用 training agent 生成的结论直接作为最终结论。
重新从 checkpoint、dataset manifest、test IDs 计算。

必须输出：
Action:
- Accuracy
- Macro-F1
- per-class precision/recall/F1
- Top2

Pass Target:
- Top1
- Top2
- MRR

Trajectory:
- ADE
- FDE
- minADE_K
- minFDE_K

Calibration:
- NLL
- Brier Score
- ECE
- reliability diagram

Latency:
- batch=1
- batch=10 players
- p50
- p90
- p99
- GPU memory

四个 test split：
Game Holdout
Temporal Holdout
Player Holdout
Target-domain WorldState

任何没有跑出的数字写 PENDING，禁止估计。
```

## 验收标准

- test IDs 与 train 零重叠；
- metric 能由脚本一键复算；
- probability 未校准前不进入产品 UI；
- latency 使用真实硬件实测；
- 输出 reliability diagram；
- 有 95% bootstrap CI（推荐）。

---

# 14. Step 10：Ablation Study

## 目标

证明每个模块不是装饰。

实验：

```text
Full
- Profile
- Graph
- Visibility Mask
- Gravity
- Biomechanics
- Spatial Features
```

## 执行 Agent

**S8 Evaluation Agent + S7 Training Operator**

## Prompt

```text
执行 BasketJEV ablation。

所有实验：
- 同 train split
- 同 test split
- 同 seeds
- 尽量同参数规模
- 同训练预算

消融：
1. No Profile
2. No Graph
3. No Visibility Mask
4. No Gravity
5. No Biomechanics
6. No Spatial Features

输出每项：
Macro-F1
Brier
Pass Top1
ADE/FDE
latency

同时解释：
该模块是否真的提高性能？
提升是否稳定跨 seed？
是否只对特定球员/场景有效？
```

## 验收标准

- 不虚构“模块有效”；
- 如果 Gravity 无增益，必须如实记录；
- 表格可复现；
- 给出统计波动；
- Main Agent 根据实验决定最终 runtime feature。

---

# 15. Step 11：Red-Team / Leakage Audit

## 目标

专门攻击模型与数据。

## 执行 Agent

**S10 QA / Red-Team Agent — GLM‑5.3**

## Prompt

```text
你不是来提高指标，而是来证明结果是否可信。

攻击以下风险：
1. future leakage
2. same-possession leakage
3. game split leakage
4. player identity memorization
5. scoreboard leakage
6. target player leakage
7. ball possession label leakage
8. normalization using test statistics
9. Gold Eval contamination
10. duplicated clips across split

做 counter-tests：
- shuffle player_id
- remove profile
- remove game clock
- mask ball
- permute teammate ordering
- future-feature sentinel
- duplicate detector

输出：
reports/leakage_audit.md
reports/leakage_failures.json

发现 P0 泄漏必须阻断上线。
```

## 验收标准

- 无 P0 causal leakage；
- split 无重复；
- test normalization 不使用 test 统计；
- permutation 不应破坏 set/graph invariance；
- 所有严重问题在上线前关闭。

---

# 16. Step 12：Target-Domain 适配

## 目标

把 SportVU 训练好的模型接到你们自己的：

```text
Video → CV → WorldState
```

而不是只在 clean tracking dataset 上好看。

## 执行 Agent

**S9 Runtime Integration Agent — GLM‑5.3**

## Prompt

```text
将项目 CV 生成的 WorldState 映射到 PlayerObservationV1。

要求：
1. 不改变 BasketJEV 输入 contract；
2. 所有缺失字段显式 mask；
3. CV uncertainty 进入 observation metadata；
4. 坐标系与 SportVU 一致；
5. attack direction 一致；
6. player identity 不确定时允许 unknown embedding；
7. 输出 domain gap report。

在赛事视频上建立人工小规模 Gold Target-Domain Test。

比较：
SportVU test
vs
CV-WorldState test

输出：
reports/domain_gap.md
basketjev/runtime/worldstate_adapter.py
tests/test_worldstate_adapter.py
```

## 验收标准

- 同一段视频可稳定重建 observation；
- 没有另建旁路 JSON；
- 模型在 target domain 不崩溃；
- domain gap 有真实数字；
- 缺失 feature 不会 silently 变成 0 并误导模型。

---

# 17. Step 13：10-Agent Batch Runtime

## 目标

一次 forward：

\[
[B,10,T,F]
\]

得到十名球员：

\[
10\times |A|
\]

而不是调用十次模型。

## 执行 Agent

**S9 Runtime Integration Agent**

## Prompt

```text
实现 10-player batch inference。

输入：
PlayerObservationV1 × 10

输出每名球员：
action_scores
target_scores
value
uncertainty
visibility summary
model_version
run_id

要求：
- 一次 model.forward；
- 支持 possession team / defense team；
- 不可见实体 masked；
- 记录 p50/p90/p99；
- 记录 GPU memory；
- 低置信度时支持 abstain / fallback RulePolicy；
- 输出必须符合 ClaimGate 所需 provenance。

目标：
不含 CV 的 decision path < 50ms，若未达到则报告真实值而不是伪造。
```

## 验收标准

- 10 名球员一次 forward；
- 结果可追溯到 observation；
- fallback 可触发；
- latency 实测；
- checkpoint 热加载稳定；
- 不因一个球员异常导致全 batch 崩溃。

---

# 18. Step 14：最终产品演示

## 目标

把模型能力变成“看得懂”的决赛效果。

## 执行 Agent

**S11 Demo Agent — GLM‑5.3‑Flash**

## Prompt

```text
基于 BasketJEV runtime output 设计 freeze-frame tactical reveal。

流程：
1. 正常播放比赛；
2. T0 Freeze；
3. 场景数字化；
4. 当前 actor 高亮；
5. 显示其 visibility cone；
6. 不可见实体变暗；
7. 显示候选动作；
8. 显示 actual action；
9. 显示 behavior score；
10. 若已校准，才显示 probability；
11. 显示 value ranking；
12. 显示 passing lane / pressure / gravity / WindowRace；
13. 播放真实后续；
14. 可切换其他 player agent 查看决策变化。

数据必须来自 runtime contract，不得为了 UI 自造指标。

输出：
docs/basketjev/DEMO_CONTRACT.md
demo/sample_payload.json
demo/storyboard.md
```

## 验收标准

观众能回答：

- 他看到了谁？
- 他有哪些选择？
- 模型认为他最可能怎么选？
- 实际怎么选？
- 哪个选择价值更高？
- 这次选择如何改变另外九人的空间与决策？

---

# 19. Main Agent 的阶段 Gate

Main Agent 每一步只允许在 Gate 通过后继续。

| Gate | 必须满足 |
|---|---|
| G0 Contract | WorldState→PlayerObservation 无歧义 |
| G1 Data | 数据来源、license、checksum 完整 |
| G2 Canonical | tracking 可重建、质量检查通过 |
| G3 Causality | future leakage tests 全过 |
| G4 Labels | Gold/Silver/Weak 可审计 |
| G5 Baselines | 至少三类 baseline 有真实结果 |
| G6 Model | 10-player forward 正常 |
| G7 Pretrain | val trajectory 优于 trivial baseline |
| G8 Fine-tune | BasketJEV 优于 Rule/MLP |
| G9 Calibration | Brier/ECE 可接受，或 UI 继续称 score |
| G10 Red-Team | 无 P0 leakage |
| G11 Domain | CV WorldState 可稳定映射 |
| G12 Runtime | latency + provenance 达标 |
| G13 Demo | UI 不展示未经证明的 claim |

---

# 20. Main Agent 每轮必须输出的状态格式

```markdown
# BasketJEV Project State

## Current Gate
Gx

## Git
- branch:
- SHA:

## Dataset
- version:
- hash:
- train games:
- val games:
- test games:
- gold eval:

## Best Model
- run_id:
- checkpoint:
- params:
- config:
- seed:

## Metrics
- Macro-F1:
- Brier:
- ECE:
- Pass Top1:
- ADE:
- FDE:
- p50:
- p99:

## Open Blockers
1.
2.
3.

## Subagent Results
- S1:
- S2:
...

## Next Actions
1.
2.
3.
```

---

# 21. GLM‑5.3 与 GLM‑5.3‑Flash 的使用策略

## GLM‑5.3

用在：

- 架构设计；
- schema；
- 标签逻辑；
- 模型设计；
- 指标解释；
- debug 根因分析；
- leakage audit；
- integration contract；
- 最终裁决。

## GLM‑5.3‑Flash

用在：

- 批量数据盘点；
- manifest；
- 配置文件；
- 日志归档；
- 批量实验启动；
- checkpoint 整理；
- baseline 复现；
- UI payload；
- 重复性 QA。

## 升级规则

Flash Subagent 遇到以下情况必须上报 Main Agent，并转 GLM‑5.3：

```text
1. schema 冲突
2. causality 不确定
3. metric 异常
4. loss 不收敛
5. domain gap 严重
6. 多种修复路径冲突
7. 需要修改 WorldState contract
8. 需要改变 label 定义
```

---

# 22. AutoDL 训练推荐

## Debug

```text
GPU: RTX 4090 24GB
数据：1% → 10%
目标：
- pipeline 跑通
- overfit small batch
- unit tests
- forward
```

## 正式 Base

```text
GPU: 1×A100 80GB
Precision: bf16
Optimizer: AdamW
Model: 50M–100M
输入：10 players × 20 frames
```

## 多实验

```text
2×A100 80GB
DDP
不要做 model parallel
```

## Teacher / 更大实验

```text
200M–500M
1–2×A100 80GB
```

---

# 23. 最终成功定义

这个任务不以“训练跑完”为成功。

只有以下全部成立才算完成：

```text
[ ] WorldState 仍是唯一事实源
[ ] 决策输入严格只使用 T0 以前信息
[ ] 训练、验证、测试按 game 隔离
[ ] Gold Eval 没进训练
[ ] 至少有 Rule/MLP/Temporal/BasketJEV 对照
[ ] BasketJEV 在真实 Gold Eval 上优于简单基线
[ ] 概率经过 calibration，或 UI 明确称 score
[ ] Ablation 能解释 Profile / Graph / Gravity 的真实贡献
[ ] Target-domain CV WorldState 测试完成
[ ] 十球员一次 batch inference
[ ] runtime latency 有真实测量
[ ] 每个结果有 run_id / SHA / dataset / checkpoint provenance
[ ] 演示能展示“看见什么—有哪些选择—实际选择—价值变化”
```

最终项目应该能够准确地被描述为：

> **BasketJEV 是一个基于真实 NBA 多智能体轨迹预训练、以 Canonical WorldState 为输入、在局部可观测条件下对十名球员进行共享策略推理的篮球 System‑1 决策模型。它同时建模行为概率、传球目标、未来轨迹与状态价值，并通过严格的因果隔离、概率校准、消融实验和 target-domain 测试验证其可靠性。**