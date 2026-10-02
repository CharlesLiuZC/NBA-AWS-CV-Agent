# 数据选型与特征工程系统分析 —— 对标 NBA/AWS「深度赛场」

> 生成：2026-10-02 ｜ 作者：Zcode（应"系统分析数据与特征工程，不局限于仓库现状"的要求）
> 定位：本文是**分析文档**（为什么这么选、怎么算、怎么验证），不是操作手册；
> 执行计划见 §6/§9，标注规范沿用 `annotation_spec.md` + `DATA_CONTRACT.md`。
> 对标物：AWS AI "Inside the Game" 指标家族（Gravity / Defensive Pressure Score /
> Shot Difficulty=xFG / Leverage / Dunk Score）与 Hawk-Eye SkeleTRACK 光学追踪。

---

## 0. 结论速览（30 秒版）

1. **官方 Gravity 的本质是残差**：`gravity = 实际防守压力 − 期望防守压力`，逐帧计算，
   标准化 −100~100。期望基线由 ML 模型从「球位 + 场上站位」学习。
   → **我们不拥有馆内 60Hz 阵列也能复刻这个形态**：用自算 DPS（防守者距离/朝向/速度向）
   做实际项，用场景基线（同 zone × 同球态的联盟平均）做期望项，残差即 gravity 近似。
2. **浅灰/深灰圈 = 空间占据**：进攻 5 人 / 防守 5 人的 Voronoi 胞或凸包面积。
   → 输入只需 10 人的 2D court 坐标——这正是 L2 标定层（已打通 L2↔L4）的产出。
3. **"0.5 秒时间差" = 防守重排滞后**：内线吸引 → 球转移 → 防守 closeout 速度跟不上球速，
   接球者出手瞬间的 contest 距离差。→ 纯时序差分特征（F3 层），无需 3D。
4. **29 点不可标也不必标**：单目 1080p 转播下脚趾/手指级点位只有 3-8px，标注与检测都不可靠；
   官方 29 点里对业务指标有贡献的关节（髋/肩/踝/腕），**COCO-17 已全覆盖**，
   朝向、起跳高度、出手角度全部可由 17 点 + 几何推导得到（§5 给出逐点论证）。
5. **最大的免费监督信号是官方 xFG**：api.nba.cn 逐投 `shotQuality` 经序列对齐后，
   是每投一个的**回归标签**——我们的 F1-F3 特征去拟合它，零人工标注成本（§3.4）。
6. **实测负结论**：api.nba.cn 无公开 PBP 端点（2026-10-02 实测 9 个候选路径全 404）；
   官方集锦三种版本是**不同剪辑、非同步机位**，多视角三角测量不成立，
   3D 只能走单目提升（monocular 3D lifting）路线（§2.3）。

---

## 1. 官方体系逆向：他们到底量化了什么

### 1.1 数据基座：Hawk-Eye SkeleTRACK（2023-24 起官方追踪）

| 项 | 值 | 来源 |
|---|---|---|
| 骨骼点 | **29 点/人，3D**（肩/髋/踝/腕等）+ 球 | Sony 官方技术页、SVG、ESPN |
| 帧率 | **60 Hz** | 同上 |
| 机位 | 每馆 **12-14 台** 固定相机 | SVG / MIT 论文 |
| 取代 | Second Spectrum 质心追踪（2023-03 宣布） | Databricks 博客 |
| 用途 | 判罚辅助 / 转播增强 / 球队分析（Gravity、Dunk Score 等新指标的数据源） | NBA.com |

### 1.2 AWS "Inside the Game" 指标家族（官方业务口径）

- **Gravity**（2025 上线）：联盟首个量化球员**有球+无球**吸引防守压力的官方数据。
  - 计算：`Expected Defensive Pressure Score`（给定**球的位置 + 球员站位**，ML 模型给出
    该球员"平均应受到"的防守压力）→ 与**实际防守压力**相减，残差即 gravity；
  - 逐帧计算、标准化 −100~100（0=联盟平均；>80 无球时=接球前防守已紧张；
    >90="bending the floor"级）；
  - 官方未公开 DPS 的具体度量式（推断为距离+朝向+相对球/篮的函数，§4.2 给我们的实现）。
- **Shot Difficulty / xFG%**：逐投预期命中率——api.nba.cn `shot/shotQuality` 即其本地化。
- **Defensive Pressure Score / Leverage / Dunk Score**：同族衍生。
- 用户案例（伊尼斯/托尼斯式策动）解构：**内线吸引 3 人 → 快速转移球 ×2 → 0.5s 时间差 → 三分命中**
  ——这是"引力创造的空间优势经球转移兑现为出手质量"的完整因果链，
  对应本文 F3 层的 **swing 链 + closeout 滞后**特征（§4.4）。

### 1.3 学术谱系（公式可直接借的先行工作）

| 工作 | 贡献 | 与我们的关系 |
|---|---|---|
| Cervone/Bornn/Goldsberry/D'Amour, **EPV**（SSAC 2014; JASA 2016） | 回合期望得分的实时估计框架（SportVU 数据） | F4 层 EPS-approx 的理论形态 |
| Franks/Miller/Bornn/Goldsberry, **空间防守结构**（AOAS） | 防守者位置/对应人 gravity 的空间建模 | DPS 实现的方法参照 |
| STATS/SportVU **gravity 原型**（ESPN 2015） | 无球防守注意力的最早量化 | gravity 残差化的直系来源 |
| Miller & Bornn (2017) shot trajectories | 用出手轨迹反推防守影响 | contest→xFG 修正的参照 |
| SoccerNet **GSR**（本地附件 CVPR.pdf，冠军方案） | 单目转播 → 球场平面坐标恢复 + 战术板 | L2 标定与投影的方法基线（已在用） |

**要点**：官方指标的"黑盒"只在期望模型的训练数据量；**指标形态本身是公开且可复刻的**。

---

## 2. 我们的约束与差距（诚实评估）

### 2.1 单目转播 vs 馆内光学阵列

| 维度 | 官方 SkeleTRACK | 我们（转播源） | 后果与对策 |
|---|---|---|---|
| 机位 | 12-14 固定同步 | 1（导播切镜轮换） | 无真 3D；用**单目 3D 提升**近似（§5.3） |
| 帧率 | 60Hz | 25fps（腾讯源）/ 分析网格 8-10Hz | 时间差特征分辨率 100-120ms 足够（0.5s≈4-5 格） |
| 遮挡 | 多机位互补 | 单机位遮挡即丢 | 时序 carry + 多帧中值；关键帧人工校验 |
| 覆盖 | 全场全部回合 | 导播只给有球侧/集锦剪辑 | **无球侧 gravity 是重灾区**——见 §4.2 退化模式 |

### 2.2 已证实的域事实（本仓库实测，直接沿用）

- 480p 腾讯域 players/frame≈0.1 vs 1080P CCTV 域 2.9 → **一切标注/训练以 1080P 目标域为主**；
- 微调权重（Box mAP50 0.847 / Pose 0.837）在目标域可用；
- court 48 点模型目标域部分可用（coverage 0.86-0.99/段），关键点检测率是 D3 卡 0.87 的根因；
- 消失线附近单应外推爆炸（快攻底线区域）——L4 已实现三带防护，特征层沿用同一守卫。

### 2.3 两个必须写死的负结论

1. **官方集锦 ≠ 多机位素材**：8 场 × 3 版本（全场集锦/精华纯享/球员集锦）是**不同剪辑**，
   无同步时间轴 → 三角测量/多视角 3D 重建**不可行**。
2. **api.nba.cn 无公开 PBP**：9 个候选端点实测 404 → 事件时间轴只能自建
   （比分牌 band-diff + ASR + 集锦元信息，§3.4）。

---

## 3. 数据选型论证（为什么是这些数据）

### 3.1 四类数据源与各自角色

| 源 | 规模 | 角色（监督什么） | 为什么选它 |
|---|---|---|---|
| **目标域全场回放**（独行侠vs火箭 1080P，11750s） | 2.36GB | 域适配主训练源；场景连续性好（完整回合上下文） | 唯一 1080P CCTV 域长视频；时间线已全扫；TRAIN/HOLDOUT 已划 |
| **官方集锦**（official_nba_cn，8 场×3 版） | 3.1GB/38 文件 | 场景多样性（每场浓缩全部高光=难例富集）；**gameId 挂接官方指标** | 官方授权合规；抢断/盖帽/快攻等高价值场景密度最高 |
| **_corpus 抽帧池**（10,818 帧 + 5 音轨） | ~1.3GB | 检测预标注候选池；跨域压力测试 | 已去重抽帧，随机补标成本低 |
| **api.nba.cn 指标**（shot/leader/config） | 逐投级 | **回归标签源**（xFG）+ 业务校准 | 免签、稳定、与集锦 gameId 直连 |

### 3.2 选型三原则

1. **监督信号密度优先于原始体量**：3.1GB 集锦的"每分钟可标注事件数"是全场回放的 5-10 倍
   （集锦=导播已替我们做了高价值段粗筛）；
2. **域一致优先于多样性**（训练阶段）：域偏移已实证 29 倍——480p 素材只进压力测试不进训练；
3. **合规链清晰**：比赛交付物引用官方源（official_nba_cn + api.nba.cn），转播源只做内部研发。

### 3.3 监督信号矩阵（每源贡献什么）

| 特征/标签 | 全场回放 | 官方集锦 | corpus | 官方 API |
|---|---|---|---|---|
| 球员检测/姿态（F0） | ✅ 主力 | ✅ 补充 | ✅ | — |
| court 关键点（F0） | ✅ 主力 | ✅ 跨馆泛化 | ◐ | — |
| 场景时序标签（抢断/快攻/挡拆/盖帽…） | ◐ 回合完整 | ✅ 密度最高 | ✗ | ◐（间接） |
| 事件结果（make/miss + 分值） | ✅ 比分牌 | ✅ 比分牌+标题 | — | ✅ xFG 序列 |
| 身份（号码→球员） | ✅ HITL 种子 6 人 | ✅ 球员集锦=单人富集 | ✗ | ✅ 榜单名单先验 |
| DPS/gravity（F2） | ✅ 自算 | ✅ 自算 | — | ◐ 官方 gravity 榜（离线校准锚点） |

### 3.4 自动标签（零人工成本的监督）

1. **xFG 回归标签**：`align_shots`（已实现）把 CV 检出投篮序列与官方逐投 `shotQuality`
   对齐 → 每投得到 `(F1 出手几何, F2 contest, F3 时序) → 官方 xFG` 的监督对。
   **这是把特征工程"锚到业务"的最短路径**：特征好坏 = 拟合官方 xFG 的相关性。
2. **比分牌 band-diff**：make/miss + 时点（已实现，含翻牌动画状态机）。
3. **ASR 解说词**（faster-whisper 已跑通）：抢断/盖帽/快攻/挡拆的**场景词触发器**
   ——中文解说词表直接服务场景分类的自动粗标（"抢断！""盖掉了！""挡拆配合""快攻"）。
4. **集锦元信息**：文件名含最终比分与焦点球员 → 结果标签 + 身份先验。

### 3.5 采样策略（标注帧/段怎么挑）

- **场景分层配额**（而非随机）：每场景类先抽满下限（§6.3 表），
  难例（遮挡/快攻底线/切镜边界）加权 2×；
- **帧采样密度按任务**：court 关键点 1fps 足够（相机准静态）；姿态/事件 8-10Hz（分析网格原生）；
  场景边界精标只在起止 ±1s 内逐帧；
- **去重**：相邻帧 + HSV 直方图 + 已有 track 哈希三重去重（corpus 已实践）。

---

## 4. 特征体系设计（F0→F4 金字塔：把时空差翻译成指标）

> 设计原则：每个特征必须回答四问——**输入是什么、怎么算、为什么在单目下可靠、
> 怎么验证**。不可靠即按 DATA_CONTRACT I-2 置空，不猜。

### 4.1 F0 几何基元层（已大体就绪）

| 特征 | 来源 | 状态 |
|---|---|---|
| 10 人 court 坐标 (x,y)ft | L2 单应投影（踝点优先脚位） | ✅ 今日 L2↔L4 已打通 |
| 17 点骨骼/帧 | L1 pose + ByteTrack | ✅ |
| 切镜段命名空间 + carry | L1 segments + L2 reset | ✅ |
| 球位置 | ❌ 球检测 mAP≈0.18（已论证不值得训练） | 置空；球态由持球人近似（§4.4 持球人推断） |
| 篮筐像素锚 | 已有 (633,333)@1920 | ✅ |

### 4.2 F1 个体运动学（17 点几何推导，全部可自动计算）

| 特征 | 计算 | 单目可靠性 |
|---|---|---|
| **髋部朝向** heading | 双髋连线向量 + 双肩连线加权 → 朝向角 | 高（髋肩 4 点在 17 点内，1080p 下 10-30px 间距） |
| **速度/加速度** | court 坐标差分（carry 帧除外） | 高（10Hz 下 0.1s 差分，误差被平滑） |
| **起跳离地高度** jump_h | 踝点 y 像素最低点 − 站立基线，经 H 的 y 方向尺度换算 ft | 中（需站立基线自适应；切镜重置；只在起跳事件窗内输出） |
| **出手几何** release | 肩-肘-腕角度 + 腕速度峰值时刻 | 中高（腕肘点 conf>0.3 时） |
| **出手角度** release_angle | 出手瞬间腕-肘连线与水平线夹角（像素域） | 中（真实 3D 角度需 3D 提升，先给 2D 投影角并标注口径） |

### 4.3 F2 相对几何与压力（"浅灰/深灰圈"的数学形态）

| 特征 | 定义 | 对应官方概念 |
|---|---|---|
| **DPS 近似** | 对防守者 d：`1 − dist(d,opp)/norm` × 朝向因子（d 的 heading 与 (opp−d) 向量夹角）× 速度向因子（d 正在靠近 opp 加权） | Defensive Pressure Score |
| **进攻/防守占据面积** | 各 5 人凸包面积 + Voronoi 胞面积（court 域内裁剪） | 浅灰/深灰圈 |
| **局部密度** | 以球（持球人）为心 6ft 圆内人数 | 引力的最简形态 |
| **contest 覆盖** | 出手者→篮筐连线与最近防守者的最小垂距 + 该防守者手部（腕点）高度换算的**拦截楔形** | Shot Difficulty 的防守项 |
| **gravity 残差** | `DPS_actual − DPS_expected`，期望项 = 同 zone × 同球态桶的样本均值（后升级为小型回归器） | **Gravity** |

**退化模式与守卫**（写死在特征器里）：无球侧球员被导播切出画面 → 该队员特征置空
（`*_src=""`），DPS 只在有检出的防守者上平均并降 conf；投影落在爆炸带（>60ft）→ 整帧空间
特征置空（沿用 L4 三带守卫）。

### 4.4 F3 时序差分（"0.5 秒时间差"的量化形态）

| 特征 | 定义 | 业务含义 |
|---|---|---|
| **持球人推断** | 球置空时的代理：腕部簇心（多腕点聚集者）+ 前后帧连续性投票 | 球转移链的节点 |
| **球转移链 swing chain** | 持球人变更序列（t, from, to, 转移时长） | 用户案例的"内线→射手→中锋→射手"链条 |
| **closeout 滞后 Δt** | 球离手 t0 → 接球者出手 t1，最近防守者距离从 d0→d1 的**压缩速率** vs 球飞行时间 | **时间差本体**：球速 > 防守重排速度 = 优势窗口 |
| **优势窗口 advantage** | 接球后 xFG_est(t) 曲线的峰值衰减时长（近似 0.5s 案例） | 出手选择质量 |
| **防守重排滞后** | 球转移后全队 DPS 重心达到新稳态的弛豫时间 | 防守纪律性 |

### 4.5 F4 业务指标层（对外可讲）

- **gravity_score**（F2 残差，z-score 标准化）；
- **xFG_self**（F1+F2 → 回归器，**以官方 shotQuality 为标签训练**，§3.4）；
- **shot_delta** = 实际命中 − 官方 xFG（"顶着难度打进"叙事）；
- **sw ‧ play_quality** = swing 链深度 × 终结 xFG（"0.5s 三病例"自动检索键）。
- 全部走 DATA_CONTRACT metrics 段（`official`/`self` 来源标注 + 置空规则）。

---

## 5. 骨骼点数决策：为什么 17 点 + 几何推导，而不是标注 29 点

### 5.1 逐关节论证（Hawk-Eye 29 点 vs COCO-17 覆盖）

业务指标需要的关节：**髋（朝向）、肩（朝向/出手）、肘腕（出手几何/拦截）、踝（起跳/脚位）**
——全部在 COCO-17 内。29 点相对 17 点的增量主要是**手指/脚趾/头颈细分**：

| 增量点 | 1080p 广角下尺寸 | 对 §4 特征的增益 |
|---|---|---|
| 手指细分 | 2-5px | 出手角度增益可忽略（腕点已定臂轴） |
| 脚趾细分 | 2-4px | 起跳高度增益 <5%（踝点已定） |
| 头顶/颈 | 5-10px | 无业务指标消费 |

**结论：29 点的标注成本 ×3，单目下精度增益趋零。标 17 点，业务指标用几何推导升维。**

### 5.2 与既有资产的兼容

rtchain/tracker（yolo11n-pose + ByteTrack）、1550 张已标 17kpt 数据集、L4 姿态源
（kpts17 几何）——全部以 17 点为契约。换 schema = 推倒重来，零增量。

### 5.3 需要"3D"时的路径（P2，不阻塞主线）

- 单目 3D 提升：MotionBERT/WHAM 类 lifter（输入 17 点 2D 序列 → 3D 姿态）
  在体育域需微调，AutoDL 上可做；起跳高度/出手真角升级为 3D 口径；
- **court 平面坐标（2D 俯视）才是 gravity/占据类指标的主战场**——L2 已解决，
  不依赖 3D。3D 是锦上添花，不是前置。

---

## 6. 标注策略（服务特征体系的最小人工集）

### 6.1 原则：人工只标"模型给不了/给不对的"

| 任务 | 方式 | 工具 | 量（首批） |
|---|---|---|---|
| **court 关键点精标** | 人工在预标注上校正（court_kpt 模型预打 + 人修） | CVAT（Docker 已装）/ HITL 点选 | TRAIN-B 100 帧 + 官方集锦每场 10 帧 |
| **场景时序边界** | 规则引擎+ASR 粗标 → 人修起止帧 | 自建轻量校对器（切片循环播放） | 每场景类 ≥40 段（§6.3） |
| **身份号码** | 球员集锦单人富集 + 胸部裁剪拼图人工识读（已验证流程） | 拼图工具（已有） | 每队先验名单 ×2 队 |
| 球员检测/姿态 | **纯自动**（微调权重预标注 + 抽样目检 5%） | — | 0 人工 |

### 6.2 半自动流水线（复用四层管线做预标注器）

```
视频 → [L1 tracker] bbox+17kpts → [L2 标定] court 坐标 → [F1/F2 特征器] 自动特征
     → [ASR+band-diff+规则] 场景粗标/事件时点
     → CVAT/自建校对器：人工只修 {court 点, 场景边界, 号码}
     → 几何 QC（重投影/骨架合法性/轨迹连续性自动门）
     → YOLO/COCO 导出（AutoDL 训练就绪）+ Annotation JSON（总线契约）
```

### 6.3 场景分类学（v0.1，受限词表，与 DATA_CONTRACT 事件字典对齐）

| 场景 | 严格定义（起/止） | 自动粗标触发器 |
|---|---|---|
| steal 抢断 | 起=防守者获得控球（球权翻转）／止=下一控球停顿或 3s | ASR"抢断"+轨迹突变（防守方突然加速向本方） |
| block 盖帽 | 起=出手后球被触／止=球落地或下一控球 | ASR"盖掉/封盖"+出手事件后腕点接近球路 |
| fastbreak 快攻 | 起=抢断/篮板后 2s 内本方过半场／止=出手或 8s | 轨迹速度 + 攻防转换检测 |
| transition 攻防转换 | possession 翻转 → 落位完成 | 球权投票器（已有融合器扩展） |
| screen 挡拆 | 起=掩护者静止定位于持球人防守者路径／止=持球人绕过 | 双人静止+角度约束（规则可标 70%） |
| layup 上篮 | 出手事件 + zone=paint + 移动方向向筐 | L4 事件 + F0 zone |
| highlight offense | swing 链 ≥2 跳 + 终结 xFG≥均值+σ | F3 链检测 |
| defense 防守回合 | 对方 possession 全程 | 球权投票器 |

**首标注量估算**：8 场集锦 ≈ 8×12min；按场景密度估 抢断/盖帽各 ~60 段、快攻 ~80 段、
挡拆 ~100 段、上篮 ~150 段 → 粗标自动覆盖率 ~70%，人工只修边界 ≈ 每段 20-40s →
**总人工 ≈ 6-9 人时**（单人 1-1.5 天）。

### 6.4 QC 门（自动化）

1. 几何：重投影 p95≤15px、骨架树合法（肢体长度时序一致性）、轨迹速度上限 30mph；
2. 标注一致性：双人抽检 10% 交叉，IoU/边界差 ≥0.8 才入库；
3. 业务锚：xfg_self vs 官方 shotQuality 相关性 r≥0.5（首批门槛）随训练迭代上调。

---

## 7. 与 DATA_CONTRACT 的映射（不破坏 I-1~I-5）

- F0-F3 全部走 `tracks[].k[]`/`features` 扩展位；`*_src` 标 `self`；
- F4 走 `metrics`（`official` 优先、`self` 兜底、置空规则总表生效）；
- 球位置恒 `z_state=unknown`（I-1 不破）；持球人代理显式标 `inferred=handler_proxy`；
- 3D 量（jump_h/release_angle 2D 投影）字段名带口径后缀，升 3D 时换字段不改语义。

## 8. 验证方案（每个特征怎么证明可靠）

| 层 | 验证 |
|---|---|
| F0 | 重投影分布 + HOLDOUT 首跑（10/8 演练 3）对照 |
| F1 | 起跳高度 vs 肉眼抽检 20 例；朝向 vs 球员移动方向相关性（应 >0.6） |
| F2 | 自算 DPS 与官方 Gravity 榜（leader 接口若含）秩相关；占据面积时序合理性目检 |
| F3 | 人工标 20 条 swing 链召回对照；0.5s 案例回放复现 |
| F4 | xfg_self vs 官方 shotQuality：Pearson r + 分桶校准曲线 |
| 整体 | 消融：去 F2/F3 各训一版 xfg_self，验证特征必要性 |

## 9. 执行排序（下一步）

1. **P0 特征器落地**：F1 朝向/速度 + F2 DPS/占据（纯代码，输入已在产，~1 天）；
2. **P0 xFG 对齐标签**：8 场集锦 gameId → `align_shots` 对齐（半天）；
3. **P1 场景粗标引擎**：ASR 词表扩展 + 规则触发器 → CVAT 预标注导入（1 天）；
4. **P1 court 精标**：TRAIN-B 100 帧 + 集锦 80 帧（人工 3-4h）；
5. **P2 AutoDL**：xfg_self 回归器 + court 模型目标域微调（数据齐后）。

## 10. 参考来源

- [NBA.com — Intro to Gravity（官方口径）](https://www.nba.com/news/intro-to-gravity-stat-nba-2025)
- [Sony — Hawk-Eye SkeleTRACK 技术页](https://www.sony.com/en/SonyInfo/technology/stories/entries/20240411/hawkeye)
- [SVG — NBA 采用 Sony Hawk-Eye（2023）](https://www.sportsvideo.org/2023/03/09/nba-taps-sonys-hawk-eye-for-data-tracking-beginning-with-2023-24-season)
- [ESPN — NBA Hawk-Eye 追踪系统](https://www.espn.com/nba/story/_/id/35818363/nba-use-hawk-eye-tracking-system-follow-players-ball)
- [The Guardian — NBA Hawk-Eye 分析价值](https://www.theguardian.com/sport/2023/oct/20/nba-hawkeye-data-analytics-insights)
- [Cervone/Bornn/Goldsberry/D'Amour — EPV (SSAC 2014)](https://www.lukebornn.com/papers/cervone_ssac_2014.pdf)
- [EPV JASA 2016 / arXiv:1408.0777](https://arxiv.org/abs/1408.0777) ｜ [EPVDemo 代码](https://github.com/dcervone/EPVDemo)
- [Franks/Miller/Bornn/Goldsberry — 空间防守结构 (AOAS)](https://www.researchgate.net/publication/262030129_Characterizing_the_Spatial_Structure_of_Defensive_Skill_in_Professional_Basketball)
- [ESPN — STATS/SportVU gravity 原型 (2015)](https://www.espn.com/nba/story/_/id/11744634/explaining-gravity-basketball)
- [Miller & Bornn — 出手轨迹与防守影响 (2017)](https://www.researchgate.net/publication/347082237_Using_in-game_Shot_trajectories_to_better_understand_defensive_impact_in_the_NBA)
- [Databricks — Lakehouse 与追踪数据](https://www.databricks.com/blog/rise-sports-intelligence-how-lakehouse-turns-tracking-data-competitive-advantage)
- 本地：SoccerNet GSR 冠军论文（CVPR.pdf 附件）、`annotation_spec.md`、`DATA_CONTRACT.md`
