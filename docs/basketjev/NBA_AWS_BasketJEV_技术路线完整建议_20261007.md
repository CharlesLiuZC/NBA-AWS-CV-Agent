我已经把你们仓库 `main` 的最新推送、现在的 WorldState / PlayerAgent / AWS 架构，以及你给的 **LAYA** 和 **JevOmni** 两条路线重新对齐了一遍。结论比较明确：

> **如果现在必须选一个开源项目，最快把“10 个 NBA 球员 = 10 个快速决策 Agent”做成可运行工程，我选 LAYA。**
>
> 但最终不应该是“10 个 LAYA”，而应该做成一个我们自己的 **BasketJEV / CourtJEV：共享权重的 10-Agent 篮球 System‑1 Policy Model**。
>
> **LAYA 负责当前 P0/P1 的快速决策基线；JevOmni 不进入逐帧主链，而作为离线多模态 Teacher / Judge；中长期真正的核心模型是 `Temporal Encoder + Graph/Attention + Player Profile + Hierarchical Action Head`，训练上采用 imitation learning → CTDE / offline MARL。**

这条路线实际上和你们刚刚升级完的仓库架构非常吻合。

---

# 一、我刚读取到的仓库最新状态

当前 GitHub `main` 的 HEAD 是：

`c8a8a3b53fa831b1d2f83a616bc1e2c3728e06c4`

提交时间换算到北京时间是 **2026 年 10 月 7 日 18:15 左右**，commit：

`fix(agent): restore offline commentator contract`

它前面的关键提交是：

| Commit | 变化 |
|---|---|
| `c8a8a3b5` | 恢复 offline commentator contract |
| `9348f011` | **AWS migration architecture 升级成 Golden Contract** |
| `94517eb3` | Round27：AWS adapter / provenance 合并，基线 113 tests |
| `d6fcbd8b` | 合并 on-demand adapter + run provenance |
| `f8165d5e` | 新增 AWS on-demand service adapters |
| `7cbb3cf4` | run provenance / service migration boundary |
| `ed2caed8` | AWS 全链迁移评估，约 18→28 类 AWS 服务 |
| `f0e2ae90` | AWS GPU 训练仪表盘 |

当前连接到 GitHub 后，`main` 没返回 combined status checks；这不代表 CI 失败，只表示当前 HEAD 没有 connector 可见的 combined statuses。

而最重要的变化不是某个模型，是你们现在已经确立了三个 AWS Golden 文件：

`docs/AWS_FULL_MIGRATION_PLAN.md`

`docs/AWS_SERVICE_PROOF.md`

`aws/optional_services/service_adapter.py`

并且架构已经明确要求：

```text
RunManifest
   ↓
staging
   ↓
WorldState / derived state
   ↓
ClaimGate
   ↓
immutable RunBundle
   ↓
S3 current pointer
```

所以现在做 BasketJEV，**绝对不要再建立第二套事实系统**。

它应该成为：

```text
WorldState
      ↓
PlayerObservation
      ↓
BasketJEV
      ↓
PolicyResult
      ↓
Counterfactual / WindowRace / DecisionValue
      ↓
ClaimGate
      ↓
Renderer + Narrator
```

的一环。

还有一个很小但建议马上修掉的 provenance 问题：`9348f011` 中 Golden 文档写的是“2026-10-08 用户裁定”，但这个 commit 实际是在 **2026-10-07** 推送的，而当前本地时间也仍是 10 月 7 日。比赛工程里既然你们现在很强调 `run_id / SHA / provenance`，这个未来日期最好改正。

---

# 二、更关键的是：你们其实已经写了 BasketJEV 的 30% 地基

我重点读了：

`world_model/schema.py`

`world_model/state_builder.py`

`world_model/pipeline_entry.py`

`world_model/player_agent.py`

`world_model/attention_cone.py`

`world_model/graph_builder.py`

`world_model/value.py`

以及：

`docs/WORLDSTATE_INTEGRATION_GAPS_AND_GATES.md`

你们并不是从零开始做“10 个球员 Agent”。

现在的 `player_agent.py` 已经在做：

```text
FrameState
   ↓
针对 player_i 裁剪局部世界
   ↓
Attention Cone
   ↓
Visible Teammates
Visible Opponents
Nearest Defender
Local Pressure
Game State
   ↓
rule_policy
   ↓
shoot / drive / pass / reset
```

而且非常重要的一点是，你们之前架构中最难得的设计其实已经写对了：

> **每个球员只能看到自己真正能够观察到的信息。**

现在 `WORLDSTATE_INTEGRATION_GAPS_AND_GATES.md` 已经明确规定：

```text
T0 决策时刻

只能读：
[T0 - 2s, T0]

禁止：
T0 + ε
未来动作
未来得分
最终比赛结果
global hidden graph
不可见球员
```

并要求：

```text
mask raw observation
    ↓
past memory
    ↓
recompute local features
```

也就是说：

**你们其实已经非常接近一个真正的 Decentralized Player Agent。**

这比“直接把全场坐标扔给一个大模型然后让它选 A/B/C/D”高级很多。

---

# 三、现在为什么应该选 LAYA，而不是 JevOmni

TypeSafe 官方对 Jev 的定义，本质上就是一种面向自动化的 **System One Model**：不需要逐 token 生成长文本，而是快速产生结构化决策；官方还特别强调 parallel sampler 和 RLCD。

这和你现在要做的事情几乎一模一样：

```text
当前篮球状态 S_t
      ↓
动作集合 A
      ↓
P(action | observation)
```

但 Jev 权重不开源，所以我们需要替代实现。

### 两个候选实际差异非常大

| | LAYA | JevOmni |
|---|---|---|
| 定位 | System‑1 typed decision | Multimodal typed decision |
| 主体 | ~1.1B encoder + decision head | Gemma 4 12B |
| 推理方式 | non-autoregressive | multimodal large backbone |
| 文本短输入实测 p50 | **约 8–16 ms** | **约 141 ms** |
| 图像 | × | ~244 ms |
| 视频 16 frames | × | **~4.22 秒** |
| 常驻显存实测 | ~6 GB | ~27 GB |
| 权重加载 | ~20s 单 checkpoint | ~7–8 分钟 |
| 多问题 batch | 非常强 | 重 |
| fine-tune | 完整支持 | 难度高得多 |
| 10 Player 并发 | **适合** | **不适合** |
| 做 runtime policy | ★★★★★ | ★★ |
| 做 multimodal teacher | ★★ | ★★★★★ |

JevOmni 的实测记录：

```text
JevOmni
text short p50      140.98 ms
image p50           244.09 ms
audio p50           280.92 ms
video 16 frames     4218.8 ms
模型加载            431.5 s
```

而 LAYA 干净复跑：

```text
English choice
p50 16.41 ms
p90 16.55 ms
p99 17.72 ms

multilingual
p50 8.31 ms
```

更关键的是 LAYA 的一个特性：

```text
1 个问题    16.47 ms
2 个问题    18.09 ms
4 个问题    22.22 ms
8 个问题    28.86 ms
16 个问题   44.34 ms
```

也就是说它非常适合：

> **一次 forward，把一名球员多个决策问题一起算掉。**

甚至进一步可以做 **10 名球员 batch inference**。

所以我不会让：

```text
Player 1 → JevOmni
Player 2 → JevOmni
...
Player 10 → JevOmni
```

这在工程上完全没有必要。

---

# 四、但我也不建议“直接把 LAYA 当篮球大脑”

这是整个方案最关键的地方。

LAYA 的强项是：

```text
state
+
typed question
+
choices
→ probability
```

但篮球不是纯文本分类问题。

例如：

```text
Curry:
position = (8.4, 4.1)
velocity = (3.7, -0.8)
body_heading = 24°
nearest_defender = 2.8 ft
defender_closing_speed = 5.2 ft/s
teammate A relative = ...
teammate B relative = ...
weak_side_space = ...
shot_clock = 7.2
```

这些数据的核心其实是：

> **空间关系 + 时间关系 + 多主体交互。**

所以真正最优的 BasketJEV 应该是：

```text
                 ┌─ Player Profile Encoder
                 │
                 ├─ Self Temporal Encoder
                 │
PlayerObservation├─ Pose / Biomechanics Encoder
                 │
                 ├─ Visible Players Graph Encoder
                 │
                 ├─ Space / Gravity Encoder
                 │
                 └─ Game Context Encoder
                          ↓
                    Fusion State
                          ↓
                 Hierarchical Policy Head
                          ↓
               Action Distribution
```

LAYA 更适合当这个系统的：

> **第一代 Policy Head / benchmark / fallback challenger。**

---

# 五、我建议真正定义一个属于你们自己的「BasketJEV」

它不需要是大模型。

## BasketJEV
**Basketball Joint Event & Value Decision Model**

或者：

## CourtJEV
**Court Joint Embedded Value Model**

核心输入不是视频，而是你们已经得到的 **Canonical WorldState**。

对于第 `i` 个球员：

\[
\pi_\theta(a_i | o_i, p_i, r_i)
\]

其中：

`o_i` = 当前局部观测；

`p_i` = 球员长期 profile；

`r_i` = 当前球场 role。

它不是十套模型。

而是：

> **1 个共享模型，10 个逻辑 Agent。**

即：

```text
             Shared BasketJEV
              θ θ θ θ θ
             / / /|\ \ \
            / / / | \ \ \
          P1 P2 P3...   P10
```

每个人有不同的：

```text
Observation
Player Embedding
Role Embedding
Physical Profile
Historical Prior
```

所以同一个模型自然可以学到：

```text
Curry 同样的空间更倾向 shoot
Jokic 同样的协防结构更倾向 pass
Giannis 同样的位置更倾向 drive
Gobert 在相似位置更倾向 screen / roll
```

但仍使用同一套权重。

这比训练 10 个模型好得多。

---

# 六、球员 Agent 到底应该看到什么？

这个地方我建议你们把现在 `PlayerObservation` 正式升级。

例如：

```text
PlayerObservation_i(t)
```

应该由六部分组成。

### Self State

不仅是当前的：

```text
x, y
vx, vy
speed
body_heading
head_heading
possession
```

继续加入过去两秒：

```text
acceleration
change_of_direction
hip orientation
shoulder orientation
stride proxy
body lean
stance width
jump / crouch state
```

这就是你说的“运动力学、身体力学”。

### Player Profile

从球员数据库读取：

```text
height
weight
wingspan
position
dominant hand
career / recent shot tendency
rim frequency
midrange tendency
3PT tendency
drive tendency
pass tendency
turnover tendency
```

这些是 **prior**，只是条件变量。

### Visual / Attention State

继续使用：

```text
attention_cone:
±35°
±60°
±90°
```

不要叫 Eye Tracking，叫：

> **Probabilistic Attention Field**

然后：

```text
Visible teammates
Visible opponents
Visible ball
Visible open space
Visible passing lane
```

才可以进入 Player Agent。

### Social Graph

每一位可见球员形成 node：

```text
Player i
   ↓
relative x/y
relative vx/vy
distance
team relation
closing speed
orientation relation
pressure
passing lane
```

形成：

```text
           teammate
              ↑
              |
 defender ← Player_i → teammate
              |
              ↓
           defender
```

这部分以后直接用 **Graph Attention Network / Set Transformer**。

### Spatial State

接你们现在已有的：

```text
Pressure
Gravity Proxy
Voronoi
Space Control
WindowRace
```

候选 `pass → weak side` 可以知道：

```text
passing lane openness
receiver advantage
defender time-to-intercept
receiver time-to-receive
WindowRace margin
```

### Game Context

最后才是：

```text
score
quarter
game_clock
shot_clock
leverage
possession phase
```

---

# 七、动作空间不要做成一个简单的 4 分类

如果只是：

```text
shoot
drive
pass
hold
```

演示可以，但是不够“冠军级”。

我建议最终用 **Hierarchical Action Head**：

```text
                     Action Type
                         │
          ┌──────────────┼──────────────┐
          ↓              ↓              ↓
        SHOOT          DRIVE           PASS
                                       │
                              ┌────────┼────────┐
                              ↓        ↓        ↓
                            mate1    mate2    mate3
```

进攻持球：

```text
shoot
drive_left
drive_right
drive_middle
pass
handoff
reset
hold
```

无球进攻：

```text
cut
relocate
screen
roll
pop
spot_up
handoff_receive
```

防守：

```text
contest
help
rotate
switch
recover
deny
drop
```

这样才是真正的：

> **10 个 Agent 同时在做决策。**

---

# 八、最值得做的是 CTDE

这恰好可以解决核心矛盾：

训练时我们知道全场发生了什么，但比赛中的球员本人并不知道全场所有信息。

这就是：

> **Centralized Training, Decentralized Execution**

训练时 critic 可以使用全局信息，运行时 actor 只使用自己的局部 observation。

```text
TRAINING

              Full WorldState
                    ↓
            Centralized Critic
                    ↓
       ┌────────────┼────────────┐
       ↓            ↓            ↓
 PlayerActor1  PlayerActor2 ... PlayerActor10
       ↑            ↑            ↑
 local obs      local obs      local obs
```

真正演示时：

```text
Player_i
   ↓
only local visible observation
   ↓
BasketJEV Actor
   ↓
action
```

---

# 九、但是现在不要立刻用 MAPPO 训练

你们目前没有一个足够可靠的篮球交互 simulator，也没有大量：

```text
state
action
next state
reward
```

完整轨迹。

所以短期正确顺序是：

**Behavior Cloning / Imitation Learning → calibrated System‑1 → offline MARL。**

---

# 十、所以 LAYA 在这里应该怎么接？

不要让它直接看原视频，也不要让它直接看 raw JSON。

中间建立：

```text
BasketballDecisionState
```

例如：

```text
actor:
  role: ball_handler
  archetype: scoring_guard
  speed_state: accelerating
  body_orientation: rim_facing

pressure:
  nearest_defender: close
  closing: fast

space:
  rim_lane: contested
  weak_side: open
  corner_receiver: visible

time:
  shot_clock: low

candidate:
  shoot
  drive
  pass_corner
  reset
```

然后一次 LAYA decision：

```text
state = BasketballDecisionState

question:
  "Which action best matches this player's observed basketball state?"

choices:
  shoot
  drive
  pass_corner
  reset
```

返回：

```json
{
  "shoot": 0.18,
  "drive": 0.21,
  "pass_corner": 0.54,
  "reset": 0.07
}
```

但在系统里先叫：

```text
relative_score
```

只有在独立 held-out 数据上做过：

```text
Brier Score
ECE
Reliability Diagram
```

以后才能升级成：

```text
calibrated_probability
```

---

# 十一、JevOmni 应该放在哪里？

正确结构是：

```text
                  RAW VIDEO
                     ↓
        ┌────────────┴────────────┐
        ↓                         ↓
CV → WorldState                JevOmni
        ↓                         ↓
 BasketJEV                  Multimodal Teacher
        ↓                         ↓
PolicyResult ←──── disagreement ──┘
```

它可以做：

```text
pose ambiguity review
ball state review
action-label review
key-frame tactical classification
```

然后：

```text
CV prediction
BasketJEV prediction
JevOmni teacher
RulePolicy
```

如果四者一致：

```text
high confidence pseudo-label
```
如果不一致：

```text
human review
```

所以 JevOmni 非常适合 **生产训练数据**，不适合给十个人每一帧做实时推理。

---

# 十二、最终我建议的冠军级架构

```text
                         VIDEO
                           │
                           ▼
                RF-DETR / Pose / Ball
                           │
                    Observation
                           │
                           ▼
                Canonical WorldState
                 唯一事实源 / T0
                           │
        ┌──────────────────┴───────────────────┐
        │                                      │
        ▼                                      ▼
 Spatial World Model                   Player Profiles
 Gravity / Pressure                    Height
 Voronoi / WindowRace                  Weight
 Passing Lane                          Wingspan
 Biomechanics                          Role / Tendency
        │                                      │
        └──────────────────┬───────────────────┘
                           ▼
                Observation Compiler
                    T0-2s → T0
                           │
                    Visibility Mask
                           │
                  ┌────────┴────────┐
                  ▼                 ▼
             Agent P1 ...        Agent P10
                  \                 /
                   \               /
                    ▼             ▼
                   Shared BasketJEV
                           │
                ┌──────────┼──────────┐
                ▼          ▼          ▼
             Action      Target      Value
             Policy      Policy      Head
                │
         ┌──────┴─────────┐
         ▼                ▼
    Rule fallback    DecisionValue
                           │
                     Counterfactual
                           │
                 ResponseEnvelope /
                    WindowRace
                           │
                       ClaimGate
                           │
            ┌──────────────┴─────────────┐
            ▼                            ▼
        VisualSpec                  Commentary
                                         │
                                      Sonnet
                                         │
                                       Polly
```

BasketJEV 不应该直接依赖 RF-DETR output，它只依赖：

```text
WorldState Contract
```

---

# 十三、LAYA、JevOmni、MAPPO，最后怎么分工

| 模块 | 选择 |
|---|---|
| P0 快速 System‑1 baseline | **LAYA** |
| 十球员 runtime | **共享 BasketJEV Actor** |
| 当前 fallback | 现有 `RulePolicy` |
| 多模态 teacher | **JevOmni** |
| 空间交互编码 | GAT / Set Transformer |
| 2 秒运动历史 | Temporal Transformer / TCN |
| 初始训练 | Behavior Cloning |
| 后续联合优化 | CTDE / MAPPO |
| 反事实 | WindowRace + ResponseEnvelope |
| 语言解释 | Bedrock Sonnet |
| 云上推理 | SageMaker Endpoint |
| AgentCore | 查询/解释，不承担 10×逐帧 policy |
| 真值 | **WorldState only** |

---

# 十四、10 月 10 日以前，我建议按这个顺序真正落地

1. **把现在 `world_model/player_agent.py` 拆掉单体结构**，迁到 `agents/player/observation.py`、`agents/player/schema.py`、`agents/player/policy_rule.py`、`agents/player/policy_laya.py`、`agents/player/batch_inference.py`；但 `WorldState` writer 一律不动。

2. 定义 `PlayerObservationV1`，正式加入 `profile`、`role`、`biomechanics`、`visible_entities`、`spatial_context` 和 `candidate_actions`，严格执行当前 G4 的 `T0-2s → T0` 和 visibility mask。

3. 先接 LAYA，做 **10 个 PlayerObservation 一次 batch inference**。这一步先验证架构，不要求马上证明篮球预测准确。

4. 从真实视频中自动生成训练样本：用 `T0` 前状态作为 X，用 `T0` 后实际发生的第一个动作作为 label Y。注意 **Y 永远只进入 Teacher/Eval，绝对不能回流 T0 输入**。

5. 用现有 EventDetector、RulePolicy、WindowRace 生成 weak labels，再用 JevOmni 对模糊片段二次判断；三者冲突进入人工小金标。

6. 先构建几百个高质量 decision windows，然后 fine-tune LAYA。与此同时做 `Top-1 / Top-3 / macro-F1 / Brier / ECE / abstention coverage / p50/p99`，而不是只报 Accuracy。

7. 决赛版本让 UI 在关键时刻暂停：围绕持球者显示 A/B/C 三个动作；显示 BasketJEV `relative_score`；选择真实动作后播放结果；再通过 ResponseEnvelope 告诉观众“如果选 B，在合理防守回应范围内会发生什么”。

8. 决赛之后再把 LAYA 换成真正的 `Temporal + Graph BasketJEV`，然后进入 CTDE/MAPPO。这时候才是完整的“十个 NBA 球员 Agent”。

---

## 最重要的产品变化

以前你们是在回答：

> **“这一球为什么发生？”**

做完这套以后，你们会变成：

> **“在这一瞬间，每个人看到了什么？”**  
> **“他有哪些选择？”**  
> **“他最可能做什么？”**  
> **“他实际选择了什么？”**  
> **“这个选择怎样改变了另外九个人的决策空间？”**

这其实正好把你之前想要的“画面瞬间冻结 → 数字世界展开 → A/B/C/D 决策 → 实际选择 → 对比赛局势的影响”从一个视觉概念，变成了**真正有模型支撑的系统架构**。

而且我认为这比“复刻 NBA Gravity”更有夺冠差异化：**Gravity 是一个指标；BasketJEV 是一套比赛认知模型。**

所以，如果现在让我签字定技术路线，我会定：

> **WorldState = 世界。  
> BasketJEV = 球员的 System‑1 大脑。  
> 10 Player Agents = 共享一套大脑、拥有不同身体和认知视野的十个 Actor。  
> LAYA = 第一代运行内核。  
> JevOmni = 多模态 Teacher。  
> Sonnet = 解说员，而不是运动员。**

这就是我认为目前最适合你们仓库、也最有机会在 10 月 10 日形成完整演示的方案。