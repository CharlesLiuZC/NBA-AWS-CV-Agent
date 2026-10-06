# CHAMPION_ROADMAP — 冠军路线核心地图(GitHub 导航根)

> **地位**:本文件是仓库的最高导航。所有新代码/新会话/新任务先对齐此图。
> **来源**:两份权威输入逐字消化——①《NBA_AWS_CV_Agent_本次对话完整逐字稿》(架构论证:为什么这样做能赢)②《10月5日至10月9日_冠军路线研发作战手册》(执行计划:五日作战+Gate)。
> **裁定**:2026-10-05 用户令——"整体架构真升级,方案达到冠军效果,列为 GitHub 核心地图,基于此推进"。
> **专项导航**:[WorldState 接入缺口与完整 Gate](WORLDSTATE_INTEGRATION_GAPS_AND_GATES.md)——court/ball/possession/PlayerAgent/官方指标及其消费者的必读接口、实施顺序、证据门和 ACK；它补充而不替代本地图与两份权威原文。

---

## 0. 一句话总纲

**从"这个球有多难"升级为:这一刻每个球员看到了什么?有哪些选择?为什么选这个?如果走另一条路会怎样?到底是谁真正创造了这个进球?**

这不是复刻 NBA/AWS Inside the Game,而是加上它没有的一层:**十人局部可观测 + 反事实决策 + 贡献归因**(AWS 官方 Leverage Score 已验证此方向:credit allocation across all ten players)。

---

## 1. 总架构(锁定,不再讨论)

```text
Broadcast Video
  → Perception(court/player/ball/pose/tracking/identity)     [已有:YOLO+FTv3+court_v2+ByteTrack]
  → 2D Digital Court + 2.5D Skeleton                          [2D已有✅ / 2.5D=P2]
  → ★WORLD STATE(统一结构化逐帧状态——全系统唯一事实源)      [GAP→本周期核心]
  → Spatial-Temporal Graph(10+1+2 节点,战术=图拓扑随时变)    [GAP]
  → 10×Player Agent(Observation+Policy+Memory+Counterfactual) [GAP]
  → Counterfactual Engine(A/B/C alternatives+DecisionValue)   [GAP=冠军核心]
  → Tactical Interpreter + Teacher(Qwen3.8-Max/GLM-5.3 API)   [Teacher 已有等价物]
  → Student(Qwen3-VL-8B LoRA=战术解释层 / Omni-v3=语音解说层)  [Omni 已有✅]
  → Renderer(freeze/圆圈/箭头/压力场/attention cone)+ TTS     [overlay.py 已有✅]
```

**大模型不负责看懂所有像素——CV 先压成可信 WorldState,Agent 在状态上决策,Qwen/GLM 只做高级语义解释。**

---

## 2. 资产映射表(手册模块 ↔ 本仓库现状 ↔ Gap ↔ 去向)

| # | 手册模块 | 本仓库已有 | Gap | 去向/Owner |
|---|---|---|---|---|
| 1 | Court calibration | `_annot/spatial/`+solver+court_v2(重训中,GOLD p50≤30px 线) | v2 训练数据(SportCenter 配额受阻,备选中) | CV 会话/B |
| 2 | Player/Ball detection | FTv3 YOLO11-pose(player 17,782+ref 1,741 二类就绪) | b1 审阅回笼触发 FTv4 | CV 会话/B |
| 3 | Tracking | ByteTrack(742 帧 run 实证) | 3-5s 无 ID 切换验收 | 已近,B |
| 4 | 2D court XY | L2 单应+zone 回填(150s 段实证) | 全场化随 court_v2 | B |
| 5 | **WorldState schema** | ❌(有 events.json/tracks.jsonl/Annotation 总线,无统一 FrameState) | **schema.py+state_builder** | **A(主Agent 今日启动)** |
| 6 | Kinematics(v/a/heading) | 部分(tracks 有速度矢量用于箭头) | 标准化入 WorldState | A |
| 7 | Pressure/Space field | ❌(官方 gravity 数据对标 F0-F4 已调研) | pressure.py/space_control.py(Voronoi 起步) | A |
| 8 | **Attention Cone** | ❌(17 点 pose 可算肩线/髋线/头向) | attention_cone.py(±35/60/90° 三层,不称 eye tracking) | A |
| 9 | Gravity Proxy | ❌(官方定义已核:Actual−Expected) | gravity_proxy.py(勿用 defender distance 冒名) | A |
| 10 | **Spatial Graph** | ❌(TacticExpert/TranSPORTmer 依据已在调研库) | graph_builder.py | A |
| 11 | **Player Agent×10** | ❌ | player_agent.py(局部观测,严禁全局真值喂入) | A |
| 12 | Policy 三层 | ❌ | rules.py 起步→learned→JEV-Omni(H800 可推理,72GB,fallback 常备) | A |
| 13 | **Counterfactual Engine** | ❌ | action_space/candidate/value/contribution | **A,冠军核心** |
| 14 | Event Detector | ✅ 部分(L4 25 事件+event_cand 108 段) | 规则化 screen/pass/drive/shot | A+C |
| 15 | Teacher(严格 JSON 标注) | ✅ 等价物:GLM-5.3(-flash)标注链已实战(391 帧 0 error) | 接 Teacher JSON Schema(手册 §9) | C |
| 16 | Student 战术解释层 | ❌(Qwen3-VL-8B LoRA;H800 任务 1) | 200-500 高质量 event 后开训 | C |
| 17 | Student 语音解说层 | ✅ **Omni-LoRA v3 已验收**(锁定场↓41.2%/干净域↓42.2%,V3 数据 4,658 对就绪) | 保持,并行不悖 | 训练会话 |
| 18 | RAG 球员知识 | ✅ 36 源 4,741 万字+AWS KB 1.5 万块 | 按队过滤(跨对手混入已发现) | C |
| 19 | Renderer | ✅ overlay.py v0.3(九层/定格/焦点模式/弹道扇形) | attention_cone/选项ABC/压力场渲染 | B+C |
| 20 | TTS/语音 | ✅ Omni 全双工桥+SAPI 兜底(MVP 已出片) | CosyVoice 对齐 | C |
| 21 | 2.5D+Blender POV | ❌ | P2,能做 5 秒惊艳不追 48 秒 | B |
| 22 | AWS 交付 | ⚠️ aws/ 三栈 synth 全绿,待账号部署 | 账号到手即上 | A |
| 23 | 解说叙事模板 | ✅ SOUL/四风格/数字守门/eval 9.5 | 升级含反事实叙事(手册 §25 模板) | C |
| 24 | 数据飞轮 | ✅ 黄金链路 harvest→retrain→queue + Teacher 标注链 | 统一入 Teacher→人审→Student 范式 | 全员 |

**结论:P0 完成度约 65%(先发优势),P1 是本周期主战场(0→1 四件套),P2 限量做。**

---

## 3. 关键技术决策(锁死,勿再议)

1. **不做 Qwen3.8-Max 训练**(2.4T MoE 官方标注不可调优;4-bit 权重 1.2TB>8×H800)——它/GLM-5.3 只当 Teacher/Critic(API)
2. **不做 10 个 LLM Agent**——一个共享 WorldState+10 个轻量局部观测 Agent+中央解释器
3. **Attention Cone 不称 eye tracking**——"Probabilistic Attention Cone"(肩/髋/头向+速度+遮挡)
4. **Gravity≠defender distance**——Proxy=Actual−Expected 范式
5. **3D 只做 2.5D 近似**(Reconstructed Tactical View),2D 必须真
6. **任何高级模型必有 Rule fallback**;比赛日四模式降级(A 全模型/B 2D+规则/C 2D+Teacher/D 官方数据+渲染)
7. **训练单位=Event 不=Frame**(时间轴标注谁创造空间/谁吸防守/最佳 alternative)
8. **Reasoning≠Rendering**——Agent 输出 overlay JSON,渲染器执行
9. 仓库结构落地本仓库(手册的 NBA-AWS-CV-Agent 新仓方案映射为现有仓的 `world_model/` 顶层包+现有 cv/agent/render 分工),不推倒重来
10. 10/9 冻结日铁律:只修 P0 bug,不重构不换模型不加功能

---

## 4. 五日作战表(手册 §16-20 浓缩,已按我方先发优势调整)

### 10/5(今)地基日:WorldState 是唯一胜负手
- [x] 2D court(已有) [x] tracking(已有) [x] renderer 基础(已有) [x] 解说层(Omni v3 已验收)
- [ ] **`world_model/schema.py`(FrameState/PlayerState,pydantic)——主 Agent 今日交付**
- [ ] `state_builder.py`:现有 run(tracks 742 帧+events 25)→ 第一份 WorldState JSON
- [ ] pressure/space v0(Voronoi+距离场) [ ] EVENT_TAXONOMY 对齐(现有 26 tag→手册 17+类)
- **Gate1(今日):一段真实比赛帧 → 统一 WorldState JSON(我方预计当晚达成)**

### 10/6 世界模型日:Graph+Cone+GravityProxy+EventDetector
- graph_builder/attention_cone(三层锥+遮挡)/gravity_proxy(官方范式)/事件规则检测
- **Gate4:一个挡拆回合完整输出 WorldState timeline+Graph+Cone+Gravity+Space**

### 10/7 Agent+反事实日:冠军功能成型
- PlayerObservation(严格裁剪可见性)/Rule Policy v0/DecisionValue+CreationValue v0
- (可选)JEV-Omni H800 推理验证(72GB 权重先下载,接口=predict(observation, action_space))
- **Gate6:Freeze→A/B/C 选项+概率+xFG→恢复——"球员选择"首次出现**

### 10/8 Teacher-Student+解释+2.5D 日
- Teacher dataset 200 高质量 event(人工纠关键 8 字段)/Qwen3-VL-8B LoRA smoke/Blender 1 关键帧静态/完整故事 Demo v1(20s)
- **Gate8:比赛→freeze→options→attention→counterfactual→contribution→result→解说 全链**

### 10/9 冻结日
- release/competition-rc1/随机新片段端到端/AWS 部署检查/runbook(比赛日分钟级)/四模式降级/golden demo 录制

### 比赛日两小时窗口(10/10)
18:00 得视频→18:10 CV→18:40 WorldState→19:15 选 1-3 最强时刻→19:30 policy+反事实→19:40 解说→19:50 渲染**必交版**→20:00 只换更好版本

---

## 5. 冠军验收画面(10/9 前必须有一个 15-25s 片段达成)

20 步:正常直播→Freeze→人物点亮→真实场淡出→2D 数字球场→压力场→持球人 Attention Cone→A/B/C 路线+概率→Player POV→"右侧底角刚刚开放"→时间倒回 1.5s→高亮无球掩护者→防守 Attention/Gravity 被拉走→"真正创造空间的是他"→回选项→Actual 高亮→恢复比赛→进球发生→定格显示 Official xFG/Gravity/DecisionValue/CreationValue

---

## 6. 十条纪律(手册 §28,违者回 P0)

1. WorldState 是唯一事实源 2. 不让 LLM 猜 CV 能算的数 3. 不让 JEV 生成解释 4. Blender 不承担计算 5. Defender Distance≠Gravity 6. Cone 不称 Eye Tracking 7. 不为 3D 牺牲 2D 8. 高级模型必有 Rule fallback 9. 数据按 Event 组织 10. 10/9 后不换架构

---

## 7. 分工映射(手册三人 ↔ 本项目)

- **A 系统架构/WorldModel/集成** = Charles + 主 Agent 会话(world_model/ 四件套)
- **B CV/2D/2.5D/数据自动化** = CV 会话+标注体系(court_v2/FTv4/tracking)
- **C 篮球语义/Teacher/解说/渲染** = 训练会话+KB 会话(Omni/RAG/renderer 打磨)

接口唯一:**WorldState JSON**。每日 12:00/22:00 集成检查(多会话以 Handoff+MAST-log 同步)。

## 8. 仓库落地结构(增量,不推倒)

```text
world_model/          ← 新(A 线):schema/state_builder/kinematics/space_control/
                        pressure/gravity_proxy/attention_cone/graph_builder
agents/player/        ← 新(A 线):player_agent/observation/memory/policy(rules→learned→jev)
counterfactual/       ← 新(A 线):action_space/candidates/value/contribution
cv/  agent/  knowledge_base/  skills/  tools/  ← 现有保持
docs/WORLD_STATE_SCHEMA.md  docs/EVENT_TAXONOMY.md  docs/COMPETITION_RUNBOOK.md ← 新文档
```
