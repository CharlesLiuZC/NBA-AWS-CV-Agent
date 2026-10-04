# NBA&AWS CV Agent 本次对话完整逐字稿

> 说明：以下“对话正文”按截至用户提出“将这个对话输出为 .md”这一请求之前的**可见对话内容**逐字保留，不对原文进行改写、删减或纠错。为满足“有引用的地方要标注引用来源”，文末另附“引用来源索引”；该索引不改动正文。

---

## 用户

视频会议1和视频会议2是我们刚刚开会时提供的一个思路，推特上的两个视频是别人做的类似的一个东西。然后附件中还有官方视频培训会时的逐字稿，以及刚刚开会的时的一个主持稿。然后还有一个是关于H800训练前问模型的个可行性分析，目前是这样子，我们有去视觉理解成，用YOLO进行训练，同时还有语义理解成，通过海量的多模态数据，例如文本向量库、知识库，文字、图片、音频等，让千问3.8 max进行一个自主的学习，像一个解说一样，尝试将自行理解每位球员、球队之间的战术风格特点，去学习NBA的战术技巧，然后基于以及爬取的一些训练进行一个通用的学习，去学习NBA的战术的理解，同时还要对每个球员进行分析，对画面进行分析，尝试把每一个球员就场上的10个篮球运动员开发成一个Agent，然后这个Agent它其实是具有感知能力的感知环境，它基于当下这个画面的球场，它能够实时地去感知周边发生的一切。他的眼睛只能看到一部分的内容，他在感受空间，感受模型，感受队友的思路，队友的移动和进攻，去看对方的髋部的运动，脚各方面等，那这个思路是否可行呢？
H800是否可以支撑Qwen3.8Max系列的模型进行训练？我要参加NBA a的broadcast call一个比赛，就是让AI基于画面进行一个类似于球员的解说的一个解读，可以去绘制箭头，绘制圆圈符号，然后使用官方的运行命中率等来进行一个可视化的呈现。我们的进度是已经在使用O，mini全双工模型进行语音的合成，然后还在YOLO进行训练，对球场的边界进行识别，对球员的骨骼进行还原。其实是尝试逆向出NBA. AWS官方inside the game的技术实现方案。但是呢，我们其实还考虑一个新的路径，就是用海量的多模态数据让AI大模型自己去识别。那如果想要基于前后3.8 max去进行这样的训练是否可以呢？让大模型自动去识别每个球员之间的特征、情况、环境，然后让它类似于一个解说，去分析球场上的空间，每位球员的视线、视点等。把每一个球员训练成一个Agent，基于他们的视线范围内所能够看到的空间信息进行一个自主的决策，决策模型上可以考虑用GEV模型，这样式的方案是否可行呢

---

## 助手

我会把这件事拆成两层来判断：第一层是“这个思路在研究上是否成立”，第二层是“以你们 10 月 10 日比赛的时间和硬件，哪些能真正做成冠军级演示”。我会重点核实 **Qwen3.8/Max 的训练边界、H800 能做什么、10 个球员 Agent 应该怎样建模，以及你们现在的 YOLO→2D/3D→解说链路与大模型自学习链路该怎么融合**。

---

## 助手

我已经看出一个很关键的区别：你们现在讨论的并不是“再做一个视频解说大模型”，而是在尝试做一个 **可观测篮球世界模型**——CV 负责把直播画面压成结构化球场状态，大模型负责理解“为什么”，球员 Agent 负责做局部视野下的反事实决策。这个方向是成立的，但要避免把“10 个 Agent”误做成“10 个大模型聊天机器人”，否则算力、延迟和稳定性都会迅速失控。

---

## 助手

结论先放在最前面：**你的核心设想是可行的，而且方向比“单纯让多模态大模型看视频然后生成解说”更有竞争力；但技术实现上必须从“10 个大模型 Agent”改成“一个共享世界模型 + 10 个局部可观测 Player Agent + 一个中央战术解释器”。**

更关键的是，我查了 NBA/AWS 现在真正的 Inside the Game 技术资料后发现：你们现在提出的“反事实决策 + 十人贡献归因”并不是偏离官方路线，反而已经非常接近 NBA/AWS 最新的 **Leverage Score** 思路。AWS 官方披露，Leverage 会对一个回合同时运行多个反事实场景，并把贡献分配给场上 **全部 10 名球员**；其核心不是一个超大 LLM，而是“tracking state → 特征工程 → 多场景并行推理 → credit attribution”。([aws.amazon.com](https://aws.amazon.com/blogs/media/how-the-nba-and-aws-built-an-ai-system-to-measure-what-actually-wins-basketball-games/))

这意味着你们真正应该做的，不是复刻 Inside the Game，而是在它上面再向前推进一步：

> **从“这个球有多难”升级到“这一刻，每个球员看到了什么、有哪些选择、为什么做这个选择、如果选择另外一条路径会怎样，以及到底是谁真正创造了这个进球”。**

这会是你们最有机会冲冠军的技术叙事。

---

## 一、你现在的“10 个球员 = 10 个 Agent”思路是成立的，但不能按 LLM Agent 的常规方式实现

你们会议里已经把这个想法表达得非常清楚：球员 Agent 基于骨骼、身体朝向、空间、队友与对手运动，获得自己的局部观察，再形成决策；防守者注意力、头部方向以及“看不到背后的区域”也进入状态。fileciteturn0file3L127-L149

从理论上，这其实就是一个非常标准的：

**Dec-POMDP / Multi-Agent Partially Observable World Model**

而不是普通的 ReAct Agent。

对于第 \(i\) 个球员，可以抽象成：

\[
o_i(t)=
[
Self_i,
Ball,
VisibleTeammates_i,
VisibleOpponents_i,
SpaceField_i,
PressureField_i,
GameContext,
PlayerPrior
]
\]

其中真正重要的不是“让大模型自己看画面猜”，而是先把视觉压缩成一套**结构化篮球状态**。

例如 Steph Curry 的 Agent 在某一时刻拿到的不是一张 1920×1080 图片，而应该是类似这样的状态：

```text id="k4ub9f"
自身:
(x=18.4,y=6.2)
velocity=4.1m/s
body_heading=27°
head_heading≈18°
has_ball=true

最近防守者:
distance=0.83m
closing_speed=2.7m/s
body_heading=-35°
hand_up=true

右底角队友:
distance=8.3m
defender_distance=3.1m
visibility=0.91

左侧:
space_control=-0.74
passing_lane_risk=0.66

比赛:
Q4
03:18
score_diff=-2
shot_clock=7.4
```

然后 Agent 才判断：

`shoot / drive_left / drive_right / pass_corner / pass_wing / reset`

所以我强烈建议你们不要：

**PlayerAgent = Qwen3.8-Max × 10**

而应该：

**PlayerAgent = Observation + Policy + Memory + Counterfactual Evaluator**

Qwen 只负责高级语义解释。

---

# 二、其实 NBA/AWS 官方最新架构已经验证了你最重要的想法

这次我觉得最重要的发现，是 AWS 2026 年 1 月公开的 Leverage Score 架构。

他们明确写到，系统会针对一次 possession 同时运行 **3–5 个反事实场景**：

实际：投中了。

反事实 A：没投中。

反事实 B：没有发生这个传球。

反事实 C：没有抢到这个前场篮板。

然后比较不同结果对 Win Probability 的影响。([aws.amazon.com](https://aws.amazon.com/blogs/media/how-the-nba-and-aws-built-an-ai-system-to-measure-what-actually-wins-basketball-games/))

而且最关键的一句话是：

**credit allocation across all ten players。**

也就是你会上一直讲的那个例子：

> 最后进球的是 11 号，但真正让这个球成立的，也许是高个球员先挡住两个人、再让出中路、吸引协防，从而为持球人制造了时间差。

官方现在恰恰也在解决这个问题。

AWS 披露，Leverage 的贡献归因会考虑：

Creation leverage  
On-ball defense leverage  
Rebounding leverage  
Turnover leverage

尤其是 Creation Leverage，明确包括：

**passing、screening、drawing defensive attention。**

([aws.amazon.com](https://aws.amazon.com/blogs/media/how-the-nba-and-aws-built-an-ai-system-to-measure-what-actually-wins-basketball-games/))

也就是说：

### 你们应该把“每个球员 Agent”最终变成“十人反事实贡献模型”。

这比“预测下一步球员要做什么”更有价值。

---

# 三、你们真正可以创造一个自己的指标：Decision Value / Creation Value

比如定格在一个挡拆发生后的关键帧：

持球人有四个候选动作：

| 选择 | 预测 xFG / EPV | 失误风险 | 空间变化 | 结果 |
|---|---:|---:|---:|---|
| A 投篮 | 31% | 低 | 0 | — |
| B 顺下传球 | 68% | 13% | +3.7m² | 最优 |
| C 底角 | 44% | 8% | +1.3m² | — |
| D 突破 | 52% | 19% | +2.1m² | 实际 |

然后：

\[
DecisionValue =
V(a_{actual})-\mathbb{E}[V(a)]
\]

如果实际选择不是数学意义上的第一选择，但最后依然成功：

这就是一个很漂亮的解说点：

> “模型给顺下传球 68% 的成功预期，但他选择了只有 52% 的突破路线——而正是这个非常规决定迫使三名防守者同时收缩。”

这就不再是：

**AI 识别篮球。**

而是：

**AI 在解释篮球决策。**

---

# 四、JEV 可以用，但我不会把它当核心模型

你口中的 GEV，如果指的是会上讨论的 **JEV**，我核查了它。

Jev 是 TypeSafe AI 在 2026 年 9 月刚刚推出的 System One Model，定位确实不是聊天，而是快速的结构化决策：给 state，返回预定义答案空间里的判断和概率。([typesafe.ai](https://typesafe.ai/blog/introducing-system-one-models-and-jev?utm_source=chatgpt.com))

所以它非常适合：

```text id="dw1r7q"
state → next_action probability
```

例如：

```text id="503m9y"
shoot          0.17
drive_left     0.11
drive_right    0.09
pass_corner    0.51
pass_roll_man  0.12
```

但不适合：

```text id="19pm12"
视频 → 理解整个挡拆 → 自动发现战术 → 解释为什么
```

因此最合理的定位是：

### JEV = Player Policy Scorer

而不是 World Model。

甚至比赛版我建议同时保留：

```text id="esrfe3"
DecisionEngine
├── Rule / LightGBM
├── JEV
└── Learned Policy Model
```

最后用验证集决定谁效果好。

因为你们时间只剩几天，**绝对不能让整套系统依赖一个刚发布不到一个月的新模型。**

---

# 五、关于 Qwen3.8-Max：你现在这份 H800 报告的大方向是对的

你上传的方案里已经得出了“Qwen3.8-Max 不适合在 H800 上直接训练”的结论。fileciteturn0file0L123-L152

我重新核查了阿里云最新官方文档。

目前 `qwen3.8-max` 确实是 **2.4 万亿参数 MoE**，原生支持 Text / Image / Video，1M context，而且可以直接理解长视频。更重要的是，官方明确标注：

**模型调优：不支持。**

([help.aliyun.com](https://help.aliyun.com/zh/model-studio/qwen3-8-max))

所以这里不是“单卡 H800 有点困难”。

而是：

## Qwen3.8-Max 根本不应该进入你们的本地训练计划。

即使假设权重开放，仅做最简单的容量估算：

FP16/BF16：

\[
2.4T \times 2 bytes \approx 4.8TB
\]

FP8：

\[
2.4T \times 1 byte \approx 2.4TB
\]

4-bit：

\[
2.4T \times 0.5 byte \approx 1.2TB
\]

而一张 H800 是 80GB 显存；NVIDIA 的官方资料也确认 H800 PCIe / SXM 版本存在 80GB 配置。([docs.nvidia.com](https://docs.nvidia.com/ai-enterprise/4.0/pdf/nvidia-ai-enterprise-user-guide.pdf?utm_source=chatgpt.com))

因此：

**1×H800：不可能。**

**8×H800 = 640GB：连 4-bit 权重本身都放不下。**

而训练还要加 optimizer state、gradient、activation、KV 等。

所以这件事情可以直接结束争论：

> **不要训练 Qwen3.8-Max。**

---

# 六、但 Qwen3.8-Max 对你们仍然非常重要——把它当 Teacher，而不是 Student

这是我对你们当前路线最大的修改。

你们应该变成：

```text id="roet0b"
                 Qwen3.8-Max
                 Teacher / Critic
                       │
        ┌──────────────┼──────────────┐
        ↓              ↓              ↓
视频战术标注      解说数据生成      错误检查
        │              │              │
        └──────────────┬──────────────┘
                       ↓
              高质量 Basketball Dataset
                       ↓
                 Qwen3-VL-8B
                  LoRA Student
```

因为官方 Qwen3-VL-8B 本身就支持：

Text + Image + Video

空间理解

视频理解

结构化输出

而且支持模型调优。([help.aliyun.com](https://help.aliyun.com/zh/model-studio/qwen3-vl-8b-instruct))

你们上传的评估方案推荐 Qwen3-VL-8B LoRA，这个判断我认同。fileciteturn0file0L140-L152

### 一张 H800 80GB 跑 8B LoRA 完全不是问题。

甚至如果 8B 能力确实不足，再测试 Qwen3-VL-30B-A3B 或更大的学生模型；但比赛第一版绝对应该先把 8B 打通。

---

# 七、“让 Qwen3.8-Max 用海量数据自主学习篮球”这个表达，需要修正

这是非常重要的一点。

你把：

视频  
图片  
解说  
文章  
战术  
球员资料  
评论  
音频

全部传给 Qwen3.8-Max，

**它并不会因此永久学会。**

API inference ≠ training。

你们实际上需要四个机制：

| 能力 | 实现 |
|---|---|
| NBA 常识/球员信息 | RAG |
| 当前比赛上下文 | Context / Memory |
| 篮球分析范式 | SFT / LoRA |
| 高级老师标注 | Qwen3.8-Max Teacher |

所以真正的“自主学习”应该是：

### Teacher–Student 数据飞轮。

原始 Houston / Dallas 视频进入系统。

Qwen3.8-Max + CV state 自动生成初始战术分析。

懂篮球的人纠正。

纠正后的样本进入 dataset。

Qwen3-VL-8B LoRA。

再跑新的片段。

错误样本重新回流。

这才是真的“越来越懂篮球”。

---

# 八、而且你的训练单位不应该是“单帧”，应该是“事件片段”

这是你们接下来标注时必须改变的地方。

CV 层当然可以标几千、几万帧。

但 Semantic 层千万别弄成：

```text id="zhicon"
image → 这是挡拆
```

应该是：

```text id="uhp0m9"
t=-2.0s
防守站位

t=-1.2s
screen begins

t=-0.6s
defender trapped

t=0
ballhandler turns corner

t=+0.8s
weak-side rotation

t=+1.3s
corner becomes open

t=+2.1s
pass

t=+3.0s
shot
```

然后告诉模型：

**谁创造了空间。**

**谁吸引了 Gravity。**

**谁做了错误选择。**

**最佳 alternative 是什么。**

**最终结果为什么发生。**

你们现在会议里已经开始向这个方向走了——挡拆、交叉换位、强弱侧、空间创造、视觉注意等都被列入多模态知识库。fileciteturn0file3L157-L199

这是对的。

---

# 九、你提出的“球员视线”非常有潜力，但千万不要说成真正的 eye tracking

这是这套方案里我认为最容易被技术评委质疑的地方。

NBA 官方的条件是什么？

**29 个身体关键点 × 60Hz × 多相机 optical tracking + 3D Pose。**

([nba.com](https://www.nba.com/news/intro-to-gravity-stat-nba-2025))

你们只有普通直播单机位，而赛方培训也明确说考试输入是普通直播画面；赛题要求是在这些视频上做视频理解、数据可视化和战术解释。fileciteturn0file1L19-L37

所以不能声称：

> “我们知道 Doncic 正在看哪个球员。”

但可以声称：

> “我们计算了他的 probable attention cone。”

建议用：

肩线方向  
髋部方向  
鼻尖/头部方向  
移动方向  
球的位置  
对位球员位置  
遮挡关系

估计：

\[
P(Player_j \in Attention_i)
\]

最后得到一个扇形：

```text id="2dqr8o"
high confidence
±35°

medium confidence
±60°

peripheral
±90°
```

这会比简单画两条“视线”专业非常多。

---

# 十、你们的 2D → 3D 路线也可行，但要把目标改成“2.5D analytical reconstruction”

你们会议里的路线是：

YOLO → 脚踝 → 球场 XY → 2D → 3D Skeleton → Blender → 新视角。fileciteturn0file3L263-L291

方向没有问题。

但一个广播机位存在天然的 monocular depth ambiguity。

所以我建议：

### 2D 必须真。

### 3D 可以近似。

首先用场地线做 camera calibration：

```text id="ld3vjz"
Court keypoints
↓
Homography
↓
feet / ankle point
↓
court XY
```

这是最可靠的。

然后：

```text id="gs67wk"
2D Pose
+
player known height
+
court anchor
+
camera intrinsics approximation
+
temporal smoothing
↓
pseudo-3D skeleton
```

再把这个 skeleton 丢进 Blender。

这样就能完成你会议里提出的非常震撼的效果：

**导播机位 Freeze。**

球场数字化。

镜头旋转。

进入持球人的 over-the-shoulder view。

出现他的视野锥。

三条可选路线浮现。

防守压力场出现。

最后现实比赛恢复。

这个视觉效果绝对值得做。

但不要声称：

**“精确重建真实 3D。”**

而应该叫：

### Reconstructed Tactical View / Analytical POV

这样技术上反而更严谨。

---

# 十一、你们现在的 CV 路线还有一个需要立刻修正的地方：不要把所有东西都交给 YOLO

YOLO 应该负责：

Player detection  
Pose detection  
Ball detection

但：

Court projection ≠ YOLO。

3D reconstruction ≠ YOLO。

Gravity ≠ YOLO。

xFG ≠ YOLO。

这些应该分层。

最终我建议你们的系统结构变成：

```text id="4zqcmz"
Broadcast Video
        ↓
Scene / Camera Cut Detection
        ↓
Court Calibration
        ↓
Player + Ball Detection
        ↓
Tracking / Identity
        ↓
Pose
        ↓
──────────────────────────
       WORLD STATE
──────────────────────────
10 player XY
velocity
acceleration
body orientation
head orientation
ball state
possession
defender distance
space control
passing lanes
attention probability
        ↓
Spatial Graph
        ↓
Player Agents
        ↓
Counterfactual Engine
        ↓
Tactical Interpreter
        ↓
Qwen Commentary
        ↓
Renderer
        ↓
Omini Voice
```

注意这里：

### Qwen 不再承担“看懂所有像素”。

Qwen 看的是：

**视频 + CV 提取的数据 + NBA 官方数据。**

这会比单纯视频 VLM 稳定很多。

---

# 十二、Twitter 两个视频也进一步证明了这一点

我抽帧看了你上传的两个 Twitter 参考视频。

它们很典型地在做：

**Player identification**

**Screen Coverage：DROP / DEEP DROP**

**Screen Contact Duration**

**xFG**

**球员脚下定位环**

也就是说它们并不是让一个生成式模型随意在画面上“发挥”。

而是：

```text id="zucr1x"
event detection
↓
structured analytics
↓
visual renderer
```

所以你们的 Agent 输出也一定要先结构化：

```json id="xw5dnc"
{
  "event": "pick_and_roll",
  "coverage": "deep_drop",
  "ball_handler": "...",
  "screener": "...",
  "screen_contact": 1.6,
  "best_option": "...",
  "xfg": 0.426
}
```

Renderer 再决定：

画谁的圆。

画哪条箭头。

显示哪个数据。

什么时候 Freeze。

这比“让模型直接决定怎么画”稳定十倍。

---

# 十三、而且你们现在甚至可以把官方 Gravity 的逻辑近似出来

NBA 最新官方定义非常值得注意。

Gravity 并不简单是：

“距离防守人越近，引力越高。”

官方计算的是：

\[
Gravity =
ActualDefensivePressure
-
ExpectedDefensivePressure
\]

也就是说：

在这个空间位置、球的位置和比赛状态下，

**正常情况下一个球员应该受到多少防守关注？**

与：

**实际他吸引到了多少？**

二者的差值才是 Gravity。([nba.com](https://www.nba.com/news/intro-to-gravity-stat-nba-2025))

这对你们非常重要。

你们不要把：

```text id="45ivoo"
defender distance
```

直接叫 Gravity。

你们可以做一个：

### Gravity Proxy

例如：

\[
G_i(t)=
DPS_i(t)-EDPS(x_i,y_i,ball,t)
\]

其中 DPS 由：

距离  
closing speed  
defender orientation  
数量  
协防方向  
ball distance

组成。

这样就已经非常像官方范式。

---

# 十四、而你真正想做的 Player Agent，最适合采用“图”，不是 10 个孤立 Agent

这一点有相当强的研究支持。

TacticExpert 本身就是把篮球战术建模为**时空图**，把球员作为节点，把空间关系作为边，再和 LLM 对齐。([arxiv.org](https://arxiv.org/abs/2503.10722?utm_source=chatgpt.com))

TranSPORTmer 也证明多 Agent 体育场景非常适合使用 set/attention 来建模球员间交互。([arxiv.org](https://arxiv.org/abs/2410.17785?utm_source=chatgpt.com))

所以：

```text id="nwoeue"
P1 ───── P2
│ \      │
│  Ball  │
│ /      │
P3 ───── P4 ─ P5
```

每条 edge 都可以有：

```text id="vbq938"
distance
relative_velocity
visibility
defensive_relation
screen_relation
passing_lane
pressure
```

然后每个 Player Agent 从 Graph 中只读取自己可感知的邻域。

这才是真正严谨的：

### Multi-Agent Basketball World Model。

---

# 十五、比赛版我建议把目标分成三个等级

| 层级 | 做什么 | 10 月 10 日前可行性 | 比赛价值 |
|---|---|---:|---:|
| **P0 必须完成** | YOLO/Tracking → 2D 球场 → Space/Pressure → 官方 xFG/Gravity 数据 → 自动箭头/圆圈 → Qwen 解说 | **90%** | ★★★★★ |
| **P1 冠军核心** | Player Agents + attention cone + A/B/C alternatives + counterfactual Decision Value | **70%** | ★★★★★ |
| **P2 视觉核弹** | 2.5D Skeleton → Blender → 球员 POV / 自由机位 freeze replay | **40–50%** | ★★★★★+ |

其中：

**P0 决定你能不能拿分。**

**P1 决定你们是不是和其他队不一样。**

**P2 决定决赛现场的人会不会记住你。**

而赛方本身就明确说，重点不是简单堆数据，而是“为什么传、为什么投、为什么这是关键选择”，同时人工分高达 55 分，看准确度和观感。fileciteturn0file1L89-L94

所以千万别为了 Blender 把 P0/P1 搞崩。

---

# 十六、如果现在是 10 月 5 日，我会这样调整你们接下来几天的研发重点

不是继续“疯狂扩大模型”。

而是把系统尽快闭环：

**今天首先把 Court → Player → Track → XY 跑稳定。**

接下来马上让每一帧产生统一 `WorldState JSON`。

然后实现 Space Control / Pressure / Passing Lane / Defender Assignment。

再做关键帧检测。

然后做 A/B/C action generator。

再接 JEV / LightGBM / rule policy。

最后才让 Qwen3.8-Max 读取：

```text id="w3jw8h"
原始视频片段
+
WorldState
+
官方 xFG / Gravity / Leverage
+
Player profile
+
RAG
+
Counterfactual alternatives
```

产生解说。

这样到 Qwen 的时候，它面对的就不再是一段“它可能看不懂谁是谁”的篮球视频。

而是一套：

### 已经被数字化的篮球世界。

---

# 十七、对你现在方案的最终判断

| 问题 | 我的判断 |
|---|---|
| YOLO + 球场映射 | **必须做** |
| 2D 数字球场 | **必须做，是整个系统地基** |
| 骨骼识别 | **值得做** |
| 单机位精确 3D | **不现实** |
| 2.5D Skeleton + Blender | **可行，非常有展示价值** |
| 每个球员一个 Agent | **思路非常好** |
| 每个球员一个大 LLM | **不要做** |
| 局部可观测 Player Agent | **强烈建议** |
| 精确眼球视线 | **不要承诺** |
| Attention Cone | **可行** |
| JEV 做动作概率 | **可试** |
| JEV 做整个战术理解 | **不建议** |
| Qwen3.8-Max + H800 微调 | **不可行** |
| Qwen3.8-Max API | **非常适合 Teacher / Tactical Reasoner** |
| Qwen3-VL-8B + H800 LoRA | **非常合适** |
| 海量 RAG = 模型学会篮球 | **不成立** |
| Teacher→人工纠正→Student 微调 | **正确路线** |
| Counterfactual 决策 | **最值得做的冠军功能之一** |

所以我现在对你这条路线的定义已经不是：

> **“逆向 NBA Inside the Game。”**

而应该正式升级成：

# **NBA Tactical World Model**
### Perception → Spatial Understanding → Player Intent → Counterfactual Decision → Explanation

因为官方 Inside the Game 已经完成了：

**What happened + How difficult + Who created value。**

而你们最有机会增加的一层，是：

> **What did the player see?  
> What could he have done?  
> Why did he choose this?  
> What would have happened otherwise?**

如果这四件事在一个 10–20 秒的关键回合里真正跑通，再配上你说的数字球场 Freeze、压力场、A/B/C 路径和最终选择，我认为这比单纯提高 YOLO 精度或者再微调一个“大篮球解说模型”，更接近这个赛题真正的冠军解。([aws.amazon.com](https://aws.amazon.com/blogs/media/how-the-nba-and-aws-built-an-ai-system-to-measure-what-actually-wins-basketball-games/))

---

# 引用来源索引

> 以下索引用于说明“对话正文”中已经出现的引用对应什么来源；不替换、不改写正文。

## A. 用户上传文件引用

1. `fileciteturn0file3L127-L149`  
   来源：`会议记录-2.md`  
   对应内容：每位球员作为 Agent；基于骨骼、双眼/头部朝向、空间、队友与防守球员位置进行环境感知、决策，以及 JEV 作为决策模型的设想。

2. `fileciteturn0file0L123-L152`  
   来源：`H800训练Qwen方案评估.md`  
   对应内容：Qwen3.8-Max 本地训练/微调可行性判断，以及 Qwen3-VL-8B / 4B LoRA 替代路线。

3. `fileciteturn0file0L140-L152`  
   来源：`H800训练Qwen方案评估.md`  
   对应内容：推荐 Qwen3-VL-8B-Instruct（或 4B）及其显存/LoRA 训练配置。

4. `fileciteturn0file3L157-L199`  
   来源：`会议记录-2.md`  
   对应内容：挡拆、交叉跑位、空间、视线扫描、战术情境划分，以及图片/文字/音频多模态标注知识库。

5. `fileciteturn0file1L19-L37`  
   来源：`BroadcastCode「深度赛场」赛事 · 赛前培训直播 会议纪要(3).md`  
   对应内容：赛题要求——视频理解、数据可视化、现场解读、战术意图、行为动因、投篮难度和解说。

6. `fileciteturn0file3L263-L291`  
   来源：`会议记录-2.md`  
   对应内容：YOLO → 2D 球场坐标 → 3D 骨骼 → Blender / 新视角重建的讨论。

7. `fileciteturn0file1L89-L94`  
   来源：`BroadcastCode「深度赛场」赛事 · 赛前培训直播 会议纪要(3).md`  
   对应内容：赛事评分构成，机器评分 35、人工评分 55、趣味问答 4、24 秒投篮挑战 6。

## B. 外部公开来源

1. AWS for M&E Blog — *How the NBA and AWS built an AI system to measure what actually wins basketball games*  
   https://aws.amazon.com/blogs/media/how-the-nba-and-aws-built-an-ai-system-to-measure-what-actually-wins-basketball-games/

2. TypeSafe AI — *Introducing System One Models and JEV*  
   https://typesafe.ai/blog/introducing-system-one-models-and-jev

3. Alibaba Cloud Model Studio — Qwen3.8-Max  
   https://help.aliyun.com/zh/model-studio/qwen3-8-max

4. NVIDIA AI Enterprise User Guide（H800 80GB 相关硬件资料）  
   https://docs.nvidia.com/ai-enterprise/4.0/pdf/nvidia-ai-enterprise-user-guide.pdf

5. Alibaba Cloud Model Studio — Qwen3-VL-8B-Instruct  
   https://help.aliyun.com/zh/model-studio/qwen3-vl-8b-instruct

6. NBA.com — *Intro to Gravity: New NBA stat powered by AWS*  
   https://www.nba.com/news/intro-to-gravity-stat-nba-2025

7. arXiv — TacticExpert  
   https://arxiv.org/abs/2503.10722

8. arXiv — TranSPORTmer  
   https://arxiv.org/abs/2410.17785

