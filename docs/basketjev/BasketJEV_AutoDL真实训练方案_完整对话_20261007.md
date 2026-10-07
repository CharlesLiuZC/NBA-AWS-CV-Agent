# BasketJEV / CourtJEV：AutoDL 真训练方案完整对话

> 日期：2026-10-07  
> 项目：NBA&AWS CV Agent  
> 主题：从 SportVU / WorldState 训练真正的篮球多智能体决策模型

---

## User

如果我们现在还有一些时间，而且我们可以去 AutoDL 上面租大代的显卡，然后我们想要真正地能够训练出这样的一个模型出来，请问具体的落实方式应该是怎样子的，数据集从哪里选，然后怎么去做测试验证，怎么评估，然后以及模型的训练，用怎样的显卡，然后再跑通我们这样的一个链路，以及最后一个整体的一个呈现的效果怎么样。

---

## Assistant

可以，而且如果你们现在确实愿意在 AutoDL 上租 A100 / A40 / 4090，**我建议把目标从“接一个 LAYA”升级成：真正训练出你们自己的 BasketJEV v1。**

这时候我反而不会把主要算力花在微调一个 1B 级语言模型上。你们手里最有价值的是 **NBA 十人时空轨迹 + WorldState + 球员身份 + 比赛上下文**，最应该训练的是一个原生的篮球时空决策模型。

我建议整个实验做成：

> **SportVU 自监督预训练 → 篮球动作监督学习 → Player Profile 条件化 → 概率校准 → 你们自己的 CV WorldState 域适配 → 在线 10-Agent batch inference → 决策/反事实/可视化。**

如果跑通，它会比“用了一个开源 JEV”强一个层级，因为你们可以真正告诉评委：

> **这个模型是我们在 NBA 多智能体轨迹数据上训练出来的，它学习的不是语言，而是篮球运动员在真实比赛空间里的行为分布。**

---

# 一、先定最终训练目标：BasketJEV v1 到底学什么

第一版不要企图让模型学会篮球的一切。

先解决一个非常明确的问题：

给定球员 \(i\) 在时刻 \(t\) 之前的局部信息：

\[
O_i^{t-L:t}
\]

以及球员长期属性：

\[
P_i
\]

比赛上下文：

\[
C_t
\]

预测这个球员下一阶段动作：

\[
p(a_i^{t+\Delta} \mid O_i^{t-L:t}, P_i, C_t)
\]

即：

\[
\pi_\theta(a_i|o_i,p_i,c_t)
\]

第一阶段动作空间只做：

\[
A=
\{
Shoot,\ Pass,\ Drive,\ Hold/Reset
\}
\]

然后把 Pass 再拆一层：

\[
P(j|a_i=Pass)
\]

即：

> 他是否传球？

以及：

> 如果传，他最可能传给谁？

所以 BasketJEV v1 实际有两个 head：

```text
Action Head
├── Shoot
├── Pass
├── Drive
└── Hold

Target Head
├── teammate 1
├── teammate 2
├── teammate 3
└── teammate 4
```

我强烈建议**不要第一版就加 screen / roll / switch / help / cut / relocate 十几个标签**。

那些可以变成 BasketJEV v2。

---

# 二、数据集到底从哪里来

我建议分成三级。

## Level A：主训练集

直接用：

### 2015–16 NBA SportVU

这是你们现在最重要的数据资产。

公开镜像的数据包含：

- 10 名球员
- 篮球
- 球员 ID
- \(x,y\)
- 球的 \(x,y,z\)
- 比分
- 比赛时间
- shot clock
- play-by-play
- 约 25Hz tracking

现有公开整理版本明确包含整个 2015–16 赛季的原始 SportVU 数据，并且可以和 play-by-play 合并。

baller2vec 已经直接基于这套数据建立训练管道，其代码读取十个球员、篮球、身份、比赛状态，并按 25Hz 处理。

而 HoopTransformer 的研究使用了：

> **632 场 NBA 比赛，90,524 个 possession**

并证明了用：

- motion prediction
- motion reconstruction
- joint masking

做自监督预训练之后，可以学出非常强的篮球空间表示。

这套数据就是 BasketJEV 的主体。

---

# 三、第二套数据：不要忽略 MART

我建议你们同时下载：

### MART NBA Dataset

MART 的官方 ECCV 2024 repo **直接把预处理好的 NBA trajectory dataset 放在仓库里了**。

而且：

```bash
python main_nba.py \
  --config ./configs/mart_nba.yaml \
  --gpu 0
```

可以直接训练。

作者给出的 NBA benchmark：

\[
minADE = 0.728
\]

\[
minFDE = 0.902
\]

并且 checkpoint 都已经提供。

为什么我建议一定先跑它？

因为它是一个非常好的：

> **你们自己的时空模型 sanity check。**

也就是说：

如果我们 BasketJEV 的 Temporal Graph Encoder 连 MART 的 trajectory representation 都学不好，就不要急着做 decision。

---

# 四、第三个参考数据：Basketball-U / Sports-Traj

还有一套很适合研究：

### Basketball-U

Sports-Traj / UniTraj 项目直接提供 basketball 数据、预处理代码、checkpoint 和 train/evaluate pipeline。

模型是：

```text
Spatial Masking
+
Transformer
+
Bidirectional Temporal Mamba
```

这和我们想做的 BasketJEV 非常接近。

它尤其适合参考：

> 怎么处理缺失球员、轨迹 mask、未来轨迹、多 agent 时空编码。

官方 repo 直接提供：

```bash
python clean_dataset.py
```

以及：

```bash
python main.py \
    --learn_prior \
    --dataset_name basketball
```

的完整训练方案。

---

# 五、因此数据使用顺序应该是

不是三个数据集一股脑拼起来。

而是：

```text
SportVU 2015–16
       │
       ├── 主训练数据
       │
       ▼
Self-supervised Pretraining
       │
       ▼
Decision Dataset


MART NBA
       │
       └── trajectory benchmark


Basketball-U
       │
       └── architecture / mask / trajectory benchmark


你们自己的比赛视频
       │
       ▼
CV
       │
       ▼
WorldState
       │
       ▼
Domain Adaptation / Final Test
```

---

# 六、原始 SportVU 不可以直接拿来分类

这是整个项目最重要的一步。

必须先把：

```text
25Hz tracking
```

转成：

```text
Decision Window
```

我建议窗口：

\[
T_0-2s \rightarrow T_0
\]

预测：

\[
T_0 \rightarrow T_0+1.0s
\]

也就是：

```text
过去 2 秒
      ↓
预测未来 1 秒动作
```

比如：

```text
T0 - 2.0s
...
T0 - 1.0s
...
T0
──────────────
禁止模型读取
──────────────
T0 + 0.2
T0 + 0.5
T0 + 1.0
```

训练标签可以来自 \(T_0\) 后。

但是输入：

> 永远不能出现 T0 后的信息。

这就是你们之前 Gate 里面写的 causal integrity。

---

# 七、每条训练样本长什么样

我建议直接建立：

```python
DecisionSample
```

大致形式：

```yaml
sample_id:

actor:
  player_id:
  team_id:

history:
  length: 2.0s
  hz: 10

self:
  x:
  y:
  vx:
  vy:
  ax:
  ay:
  speed:
  heading:

ball:
  x:
  y:
  z:
  vx:
  vy:
  possession:

visible_teammates:
  ...

visible_opponents:
  ...

spatial:
  nearest_defender:
  defender_distance:
  closing_speed:
  rim_distance:
  open_space:
  passing_lane:
  gravity:
  pressure:

profile:
  height:
  weight:
  wingspan:
  position:
  dominant_hand:
  player_embedding:

game:
  quarter:
  game_clock:
  shot_clock:
  score_diff:

label:
  action:
  target_player:
```

注意：

### 世界坐标统一

始终把进攻篮筐映射到同一个方向。

比如：

\[
x_{attack}\rightarrow 94ft
\]

否则模型还要浪费容量学习：

> 第一节往左攻、第三节往右攻。

---

# 八、最难的是：动作标签怎么做

### Shoot

最好做。

PBP + ball trajectory 可以高度准确识别：

```text
shot attempt
```

因此：

\[
y=Shoot
\]

---

## Pass

也可以自动构造。

你们有 ball xyz。

可以检测：

```text
Player A controls ball

      ↓

ball leaves A

      ↓

ball travels

      ↓

Player B controls ball
```

如果：

\[
team(A)=team(B)
\]

则：

\[
Action=Pass
\]

并：

\[
Target=B
\]

甚至可以得到：

\[
PassDistance
\]

\[
PassAngle
\]

\[
BallFlightTime
\]

---

# 九、Drive 怎么打标签

Drive 不是 PBP 的标准标签，所以需要 weak supervision。

例如定义：

球员持球：

\[
Possession_i=1
\]

并且未来 \(0.5\sim1.5s\) 内：

\[
\Delta d_{rim}<-d_{threshold}
\]

同时：

\[
speed > v_{threshold}
\]

而且没有发生：

```text
pass
shot
```

则：

\[
Drive=1
\]

进一步可以分：

```text
drive_left
drive_right
drive_middle
```

但是第一版只叫：

```text
Drive
```

---

# 十、Hold / Reset

剩下不是：

```text
shoot
pass
drive
```

且仍持球：

就标：

```text
Hold / Reset
```

这样四分类才完整。

---

# 十一、但是 Weak Label 不能直接当真值

一定建立三层标签体系：

```text
Gold
Silver
Weak
```

### Gold

人工标。

建议：

> 2,000–5,000 个 decision windows。

专门留给：

```text
evaluation
```

绝对不训练。

---

### Silver

多个算法一致：

```text
PBP
+
ball possession
+
trajectory
+
event detector
```

一致时就是 Silver。

---

### Weak

只有 heuristic 推出来的：

```text
drive
hold
```

这种。

训练 loss 给不同权重：

\[
L =
w_gL_{gold}
+w_sL_{silver}
+w_wL_{weak}
\]

例如：

\[
w_g=1
\]

\[
w_s=0.7
\]

\[
w_w=0.3
\]

---

# 十二、千万不要随机按 frame 划 train/test

这是一个非常容易犯的大错误。

如果你随机：

```text
80% frames train
20% frames test
```

结果会虚高得离谱。

因为同一个 possession：

```text
frame 101 train
frame 102 test
```

模型其实已经见过了。

所以必须按：

## Game split

例如：

```text
70% games train
15% games val
15% games test
```

整个 game 只能在一个 split。

---

# 十三、我甚至建议做四套测试集

这会让你们最后的汇报非常漂亮。

### Test A：Random Games

普通测试。

回答：

> 模型能不能预测未见过的比赛？

---

### Test B：Temporal Holdout

比如：

```text
season early → train
season late → test
```

回答：

> 时间变化后还稳不稳？

---

### Test C：Player Holdout

挑一些球员：

```text
Player X
```

完全不进训练。

测试：

> 新球员能不能仅凭 position / physical profile 工作？

---

### Test D：Your Video Domain

也就是：

> 你们赛事提供的视频 → CV → WorldState。

这是最重要的最终测试。

---

# 十四、真正的 BasketJEV 模型我建议这样设计

不用 7B。

也不用 12B。

大约：

> **50M–200M parameters 就够。**

架构：

```text
Player History
      ↓
Temporal Encoder
      ↓
      ┐
Other Players → Graph/Set Encoder ─┐
                                   │
Player Profile → Embedding ────────┤
                                   │
Spatial Features ──────────────────┤
                                   │
Game Context ──────────────────────┘
                                   ↓
                              Fusion
                                   ↓
                           BasketJEV Latent
                                   │
            ┌──────────────────────┼────────────────────┐
            ↓                      ↓                    ↓
       Action Head            Target Head        Trajectory Head
```

---
# 十五、具体 Encoder 怎么做

## Temporal Encoder

输入：

\[
X_i \in R^{T\times F}
\]

例如：

```text
T = 20
```

因为：

```text
2 秒 × 10 Hz
```

每帧：

```text
x y
vx vy
ax ay
speed
heading
ball_relative_x/y
...
```

使用：

```text
4–6 layer Transformer
```

hidden：

```text
256 / 384
```

就足够。

---

# 十六、Spatial / Social Encoder

这是整个模型最关键的部分。

每一时刻建立 graph：

```text
               defender
                  ↑
                  │
teammate ← actor ─┼── teammate
                  │
                  ↓
               defender
```

每一个 node：

\[
h_j
\]

每条 edge：

\[
e_{ij}
\]

包含：

```text
relative x
relative y
distance
relative velocity
team
visible
closing speed
passing lane
```

然后：

\[
\alpha_{ij}
=
softmax
(
Q_iK_j^T/\sqrt d
+
\phi(e_{ij})
)
\]

这就是：

> Basketball Graph Attention。

---

# 十七、Player Profile 不要直接 one-hot Curry

做 embedding。

例如：

\[
E_{player}
\]

同时输入：

```text
height
weight
wingspan
position
usage
shot profile
drive profile
pass profile
```

最终：

\[
z_i =
z_{motion}
+
z_{social}
+
z_{profile}
+
z_{context}
\]

然后：

\[
p(a_i)
=
softmax(W_a z_i)
\]

---

# 十八、训练不要一上来做动作分类

我强烈建议：

## Phase 1：Self-Supervised Pretraining

先让 BasketJEV 学会：

> “篮球世界怎么运动。”

用 SportVU 海量无标签数据。

做：

### Masked Motion Reconstruction

随机遮：

```text
player x/y
velocity
ball
某个球员
某段时间
```

模型恢复。

Loss：

\[
L_{mask}
=
\frac1N\sum_i ||\hat X_i-X_i||_1
\]

---

# 十九、再加 Future Prediction

输入：

\[
t-2s:t
\]

预测：

\[
t:t+1s
\]

loss：

\[
L_{traj}
=
\sum_i
||\hat p_i^{t+\Delta}-p_i^{t+\Delta}||_2
\]

如果做多模态未来：

\[
P(Y|X)
=
\sum_{k=1}^{K}
\pi_k
\mathcal N
(
Y;
\mu_k,\Sigma_k
)
\]

用：

\[
L_{NLL}
=
-\log P(Y|X)
\]

这会让模型自然理解：

> 下一秒不是只有一种可能。

这其实正是未来做 counterfactual 的基础。

---

# 二十、这一步已有很强研究依据

HoopTransformer 已经证明：

> motion prediction + motion reconstruction 联合预训练优于单任务，并能显著提升篮球 play recognition。

他们在 90,524 个 NBA possession 上做到 play classification：

\[
Top1=81.5\%
\]

\[
Top3=97.5\%
\]

所以我们不是凭空想这个架构。

而 baller2vec 也表明，光通过预测多球员和篮球轨迹，Transformer 就能学到球员的个体特征以及传球相关 attention pattern。

---

# 二十一、Phase 2 才开始 Action Learning

然后训练：

\[
L_{action}
=
-\sum_a y_a\log p_a
\]

Pass target：

\[
L_{target}
=
-\sum_j y_j\log p_j
\]

最终：

\[
L =
\lambda_1L_{mask}
+
\lambda_2L_{traj}
+
\lambda_3L_{action}
+
\lambda_4L_{target}
\]

例如：

```text
mask       0.2
trajectory 0.3
action     1.0
target     0.5
```

---

# 二十二、再增加一个很重要的 Value Head

我建议 BasketJEV 不是只预测动作。

还预测：

\[
V(s_t)
\]

即：

> 当前进攻状态价值。

例如未来 possession 得分：

\[
EPV(s_t)
=
E[
points|s_t
]
\]

则：

\[
L_V
=
(\hat V(s_t)-V_t)^2
\]

这样以后：

```text
Pass
Drive
Shoot
```

不只是：

> 哪个更可能？

还能变成：

> 哪个可能带来更高价值？

这是你们后面 DecisionValue 的核心。

---

# 二十三、这样你们最终可以同时得到两个概念

### Behavior Probability

\[
P(a|s)
\]

表示：

> NBA 球员在这种状态下通常怎么选。

---

### Action Value

\[
Q(s,a)
\]

表示：

> 这个选择可能带来多大价值。

这是两个完全不同的问题。

比如：

```text
Shoot
P = 0.62
Q = 0.84

Pass
P = 0.27
Q = 1.08
```

意思是：

> 他最可能投。

但：

> 传球可能是价值更高的选择。

这就是你们产品里特别有意思的：

> **actual decision vs better alternative**

---

# 二十四、但是现在先不要做真正 RL

即便你们有 A100，我依然不建议现在直接 MAPPO。

因为：

> GPU 不是瓶颈。

环境才是。

没有可靠 simulator：

\[
s_t,a_t
\rightarrow
s_{t+1}
\]

MAPPO 学出来的东西没有可信含义。

所以现在应该做：

```text
Self-Supervised
      ↓
Behavior Cloning
      ↓
Value Learning
      ↓
Offline Policy Improvement
```

如果还有时间，可以试：

```text
Advantage Weighted Regression
```

根据：

\[
A(s,a)
=
Q(s,a)-V(s)
\]

重新加权 imitation：

\[
w(s,a)
=
\exp(A(s,a)/\beta)
\]

但这是 Bonus。

不是 P0。

---

# 二十五、AutoDL 应该租什么显卡

AutoDL 当前文档显示：

- RTX 4090：24GB
- A40：48GB
- A100：40/80GB

官方也明确说明 A100 的大显存和 NVLink 更适合半精度以及多卡训练；4090 的算力性价比很高，但 24GB 显存和多卡互联是主要限制。

我的建议非常具体。

## 开发阶段

### 1 × RTX 4090 24GB

用于：

```text
dataset pipeline
unit test
MART reproduction
small BasketJEV
debug
inference
```

足够。

---

# 二十六、正式 BasketJEV v1 训练

我的第一选择：

## 1 × A100 80GB

不是因为一定需要 80GB。

而是：

> 最省心。

可以把：

```text
batch
trajectory
10 agents
masking
mixed precision
```

一次放进去。

推荐：

```text
bf16
AdamW
gradient checkpointing 可选
```

---

# 二十七、如果预算允许

### 2 × A100 80GB

用：

```text
DDP
```

而不是 model parallel。

因为你们这个模型没大到需要拆模型。

直接：

```text
GPU0 batch A
GPU1 batch B
```

最快。

---

# 二十八、不要租 H100 做第一轮

H100 当然更快。

但对于：

```text
50M–200M
```

的 BasketJEV：

> 性价比不一定合理。

除非你要：

```text
大量超参搜索
+
多个模型并行实验
+
JevOmni Teacher
```

否则：

> A100 80GB 足够。

---

# 二十九、如果训练 100M 模型，大概训练规模

假设：

```text
90k possessions
```

每个 possession 抽：

```text
5–20 decision windows
```

大约：

\[
450k-1.8M
\]

训练样本。

但不要每 40ms 都产生一个样本。

否则：

```text
hold
hold
hold
hold
hold
```

会淹没 action。

应该：

> **event-centered sampling。**

例如：

```text
Shoot : 1
Pass  : 1
Drive : 1
Hold  : 1
```

保持大致可学习的比例。

---

# 三十、我建议第一版训练集规模

先做：

> **200k–500k 高质量 decision windows**

比：

> 5M 噪声数据

更好。

然后：

```text
Gold Eval
2k–5k
```

---

# 三十一、评估绝对不能只看 Accuracy

至少做：

### Action Classification

\[
Top1
\]

\[
Top2
\]

\[
Macro-F1
\]

因为类别不平衡。

---

# 三十二、Pass Target

用：

\[
Top1 Accuracy
\]

\[
Top2 Accuracy
\]

以及：

\[
MRR
\]

因为有时候：

> 第二选择也很重要。

---

# 三十三、Trajectory

必须加入：

\[
ADE
=
\frac1T
\sum_t
||\hat x_t-x_t||
\]

以及：

\[
FDE
=
||\hat x_T-x_T||
\]

如果是多未来：

\[
minADE_K
\]

\[
minFDE_K
\]

这样可以直接和 MART 等工作 benchmark。

---

# 三十四、最重要的还有概率校准

如果模型说：

```text
Pass = 80%
```

那么长期来看：

> 100 个 80% 的事件，应该约有 80 个真的 Pass。

因此一定计算：

## Brier Score

\[
BS
=
\frac1N
\sum_i
\sum_k
(p_{ik}-y_{ik})^2
\]

---

## ECE

Expected Calibration Error：

\[
ECE
=
\sum_m
\frac{|B_m|}{N}
|
acc(B_m)-conf(B_m)
|
\]

---

# 三十五、并画 Reliability Diagram

最终报告中应该有：

```text
Predicted  Actual
0.1        0.12
0.2        0.19
0.3        0.31
...
0.8        0.78
0.9        0.89
```

只有做到这个程度，我们才可以把：

```text
relative_score
```

升级成：

> **概率。**

---

# 三十六、还要做非常关键的 Ablation Study

否则你不能证明：

> Player Profile

> Gravity

> Attention Cone

这些模块真的有用。

完整模型：

```text
Temporal
+ Graph
+ Profile
+ Attention
+ Spatial
```

然后分别去掉：

### No Profile

\[
\Delta F1_{profile}
\]

回答：

> 球员身份有没有用？

---

### No Graph

回答：

> 队友对手关系有没有用？

---

### No Visibility Mask

回答：

> 偷看整个场会怎样？

---

### No Gravity

回答：

> Gravity 是否提高预测？

---

### No Biomechanics

回答：

> 身体姿态是否真的有增益？

这个表最后非常有说服力：

| Model | F1 | Brier | Pass Acc |
|---|---:|---:|---:|
| Rule | .41 | — | .35 |
| LAYA | .53 | .27 | .48 |
| Temporal | .61 | .22 | .56 |
| + Graph | .68 | .19 | .64 |
| + Profile | .71 | .17 | .67 |
| + Spatial | .74 | .15 | .70 |

数字当然等真实实验出来再填。

---

# 三十七、最重要的一组 benchmark

最后一定要比较：

```text
RulePolicy
vs
MLP
vs
LAYA
vs
BasketJEV
```

否则别人会问：

> 为什么需要你这个模型？

---

# 三十八、部署的时候不要 10 次 forward

这一点非常关键。

不是：

```python
for player in players:
    model(player)
```

而是：

```python
obs.shape =
[B, 10, T, F]
```

一次：

\[
BasketJEV
(
O_1,\dots,O_{10}
)
\]

输出：

\[
10\times |A|
\]

也就是说：

> 十个逻辑 Agent，实际上一次 GPU forward。

这会非常快。

---

# 三十九、最终 runtime 我建议目标

不含 CV：

```text
WorldState build     < 10ms
Observation compile  < 10ms
BasketJEV            < 20ms
Decision heads       < 5ms
```

做到：

\[
<50ms
\]

非常现实。

即：

> 20Hz decision refresh。

这已经足够展示“实时十 Agent”。

---

# 四十、然后再接你们现有链路

最后完整的数据流应该变成：

```text
Broadcast Video
       ↓
RF-DETR / Tracking
       ↓
Pose / Ball
       ↓
Court Homography
       ↓
Canonical WorldState
       ↓
Physics Features
       │
       ├── velocity
       ├── acceleration
       ├── orientation
       ├── pressure
       ├── gravity
       ├── Voronoi
       └── passing lane
       ↓
PlayerObservation × 10
       ↓
┌─────────────────────────┐
│       BasketJEV         │
│ Shared System-1 Brain   │
└─────────────────────────┘
       ↓
10 Player Policies
       ↓
┌────────────┬─────────────┐
↓            ↓             ↓
Action       Target        Value
↓            ↓             ↓
Shoot       P2             +0.31
Pass        P4             +0.58
Drive       -              +0.47
       ↓
Counterfactual Engine
       ↓
WindowRace / ResponseEnvelope
       ↓
ClaimGate
       ↓
Renderer
       ↓
Bedrock Commentary
```

---

# 四十一、最后展示效果应该彻底改变

比如比赛播放。

突然：

# FREEZE

整个球场颜色降下来。

只留下：

```text
Player 30
```

视锥亮起。

他真正看得到的人亮。

其他人变暗。

然后：

```text
SHOOT      31%
DRIVE      22%
PASS → #11 41%
RESET       6%
```

注意前期如果还没做好 calibration：

写：

```text
Decision Score
```

不要写 `% probability`。

---

# 四十二、随后把空间世界展开

球场显示：

```text
Pressure Field
Gravity Field
Passing Lane
WindowRace
```

例如：

```text
PASS → #11

receiver advantage: +0.42 s

defensive closeout:
0.73 s

passing lane:
OPEN
```

---

# 四十三、然后显示实际动作

比如：

```text
ACTUAL:

PASS → #11
```

模型预测：

```text
Rank #1
```

然后播放。

---

# 四十四、更强的一步是显示模型认为的最佳选择

例如：

```text
BEHAVIOR MODEL

Pass   42
Drive  34
Shoot  24
```

但是：

```text
VALUE MODEL

Drive   +0.84
Pass    +0.71
Shoot   +0.35
```

这时解说：

> “模型认为他最可能传球，但空间价值模型认为突破能够进一步压缩弱侧防守。”

这就已经不是：

> AI 给篮球视频打标签。

而是：

# AI 在还原球员的决策空间。

---

# 四十五、甚至可以切换到其他球员 Agent

比如点 Defender 5：

```text
DEFENDER AGENT

Observed:
ballhandler
roller
corner shooter

Decision:
help     47
stay     38
switch   15
```

然后：

> 当持球人突破之后，防守人的决策分布也改变。

于是十 Agent 就真正“活”起来了。

---

# 四十六、如果由我现在给你们排真正的研发优先级

我会这样排：

1. **马上下载并清洗 SportVU**，统一成你们自己的 `CanonicalTrackingDataset`。

2. 先复现 **MART 或 baller2vec**，确保 AutoDL、dataset、trajectory pipeline 全部跑通。

3. 从 SportVU 构造 `DecisionSampleV1`。

4. 写 `weak_labeler.py`，先自动产生 Shoot / Pass / Drive / Hold。

5. 人工标 2k–5k Gold windows，**这一批永远不进入训练**。

6. 训练 `BasketJEV-Base`：Temporal Transformer + Graph Attention + Profile embedding，大约 50–100M。

7. 做自监督 trajectory pretraining。

8. 做 action + target + value 多任务 fine-tune。

9. 做 temperature scaling / probability calibration。

10. 把 checkpoint 接到你们现在的 `PlayerAgent` 后面，让十名球员一次 batch inference。

11. 用你们自己的赛事视频做最终 `target-domain test`。

12. 最后才做 UI 的 A/B/C 决策空间、actual choice 和 counterfactual。

---

## 如果时间和预算都允许，我会进一步把模型拆成两个版本

### BasketJEV-Base

```text
~50–100M
A100 / 4090
实时 runtime
```

负责：

> 十球员在线决策。

### BasketJEV-Teacher

```text
300M–1B
A100 80GB
更深 temporal / graph transformer
```

负责：

> 离线训练、pseudo-label、distillation。

然后：

\[
Teacher
\rightarrow
Student
\]

最终部署 Base。

这会比直接拿一个 1B LAYA 更“属于你们”。

---

## 我现在最推荐的显卡组合

如果你们真要立刻动手：

| 阶段 | GPU |
|---|---|
| 数据清洗 | CPU / 4090 |
| MART/baller2vec baseline | 1×4090 |
| BasketJEV 50–100M | **1×A100 80G** |
| 超参实验 | 2×4090 或 2×A100 |
| 200–500M Teacher | **1–2×A100 80G** |
| JevOmni Teacher | A100 80G |
| 最终 inference | 4090 / AWS GPU |

AutoDL 当前列出的 4090 为 24GB、A40 为 48GB、A100 为 40/80GB；如果只是 BasketJEV，我优先把预算给 **A100 80GB 的单卡训练稳定性和更大 batch**，而不是追求 H100。

---

## 最后我认为真正值得追求的实验结果，不是“Accuracy 90%”

而是证明四件事情：

> **第一，模型确实学会了多人篮球空间，而不是记比分和球员名字。**

> **第二，加入 Player Profile 后，它确实学会 Curry 和 Gobert 在相同空间下会做出不同选择。**

> **第三，只给局部视野时，它依然能够做合理预测，而不是依靠作弊式全局信息。**

> **第四，模型输出的分数经过校准之后具有统计意义，并且能从真实 SportVU 泛化到你们 CV 重建的 WorldState。**

如果这四件事成立，你们做出来的就不只是一个赛事 Demo，而是一个已经有研究原型意味的：

# **BasketJEV：篮球多智能体决策基础模型**

而且我现在会把 **“先复现 MART / baller2vec → 构造 DecisionSample → 训练 BasketJEV-Base”** 定成你们下一阶段真正的主线，而不是继续往现有系统里塞更多 heuristic。