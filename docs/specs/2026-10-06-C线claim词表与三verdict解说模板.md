# C 线 claim 词表与三 verdict 解说模板 v1（冻结稿）

> 日期：2026-10-06 ｜ Owner：卡2 知识库/RAG Agent ｜ 上游：冠军产品架构令 §5.3/§6/§7/§8/§9
> 消费者：Narrator（解说生成）、Renderer（图层降级）、Director（三轮门）、撤回测试
> 地位：10/6 冻结表"Hero 单洞见、claim 词表、正反例选择准则"中 claim 词表项的落地；文本模板变更须走版本号，禁止临场改词。

---

## 1. 总则（先标类型再说话）

- 每句解说必须可映射到唯一 `claim_type`；没有 claim 支撑的话不说。
- `kind` 四类：**O**=observed（画面/轨迹直接可见）｜**D**=derived（几何/规则计算派生）｜**S**=scenario（假设情景，非因果）｜**F**=official（官方 packet 数据）。
- `relative_score` 不是概率，不得用"有 X% 把握"句式；`calibrated_probability` 恒为 null，解说层永远不出现概率数。
- 每条 claim 的 `status ∈ {active, degraded, withdrawn}`；degraded/withdrawn 时按 §4 降级路径改口或闭嘴，禁止原句照播。

## 2. Claim 词表 v1（冻结）

| # | claim_type | kind | 文本模板（`{}`为槽位） | 必需证据（evidence_refs 最低集） | 主要 forbidden_phrases | 撤回/降级触发 |
|---|---|---|---|---|---|---|
| C01 | player_identity | O | `{cn_name}（#{jersey}，{team}）` | 号码表先验 + 帧内号码/体型双证 | 无证据球员名、谐音猜名 | 身份遮蔽→改"弱侧接应点/白衣球员" |
| C02 | zone_fact | O | `{player} 落位在 {zone}` | WorldState zone 字段 | 具体英尺数（无标定时） | 几何失效→该句 withdrawn |
| C03 | scoreboard | O | `{quarter} {clock}，{team_a} {score_a}:{score_b} {team_b}` | 记分牌 OCR 双源一致 | 单源硬报 | 双源不一致→只报分差方向 |
| C04 | possession | O | `{team} 球权，{player} 持球` | BallState/持球观测 | — | 持球缺失→"进攻方向未定" |
| C05 | corridor_open | D | `{target_zone} 方向存在候选传球走廊` | 几何 H 有效 + 终点占位 | "空了！"（无 margin 时） | H 失效/cut→跨 cut 禁用，withdrawn |
| C06 | window_race | D | **三 verdict 模板（§3）** | WindowRaceEnvelope.verdict | 伪精确概率、时间数（无区间时） | 任一 margin 来源失效→indeterminate/insufficient |
| C07 | interception_threat | D | `沿途截线点先于接球点发生` | defender reachable set + 截线几何 | "防守来不及"（无计算时） | 关键防守人证据移除→indeterminate/withdrawn |
| C08 | budget_state | D | `进攻时间还剩 {shot_clock_remaining}` | 可靠 shot clock 源 | 预算推算值 | 源不可靠→整句关闭（不影响其他 claim） |
| C09 | official_stat | F | `{player} 本场已得 {pts} 分` | official packet join 唯一命中 | 与 packet 冲突的自算数 | join 歧义→官方层关闭、候选入 quarantine |
| C10 | joint_attribution | S | `{role_player} 的{角色动作}让这次机会成立（触发者/连接者/牵制者/完成者/取消者）` | 时点+位置变化+相关 margin | "功劳全在他"、公平信用百分数 | 任一参与者身份失效→该角色句 withdrawn |
| C11 | counterfactual_response | S | `若改成{alternative}，在{response_set}的防守回应下，窗口结论是{verdict}` | ResponseEnvelope.outcome_bounds | "传过去就一定得分"、独立极值拼接 | 配对不全→只报 response_sensitive |
| C12 | actual_result | O | `实际选择是{actual_action}，{result}` | 事后 evaluation refs，仅 end card | 把 actual 反灌进 T0 前排序 | —（只允许出现在 18-22s 槽位） |

**共同硬约束**：所有 D/S 类 claim 文本必须携带"这是当时可行性的解释，结果由比赛完成"的语义边界（对齐 Hero 18-22s 槽位）；S 类一律 `causal_claim: false`。

## 3. 三 verdict 解说模板（对齐 23s Hero 5-10s 槽位）

判定规则（已在架构令 §5.2 冻结，此处只做播报映射）：

### 3.1 `robust_open`
- 模板：`即使把{assumption简述}在这组范围内扰动，球仍然先到——{target}这条路是稳的。`
- 画面：候选走廊 + 进攻/防守区间带，区间带不相交。
- 禁止：报秒数伪精确值；说"必进球"（窗口开≠得分）。

### 3.2 `robust_closed`
- 模板：`看起来空，但{关键证据，如"沿途截线先发生"}——这条路线怎么扰动都送不到。`
- 画面：中段截线点或终点封堵点高亮。
- 禁止：无截线证据时说"防守来不及"。

### 3.3 `indeterminate`
- 模板：`这条路目前无法可靠判断——区间有重叠，我们不猜。`
- 画面：两条区间带重叠区显示为中性色；不显示"最佳路线"标签。
- 禁止：勉强选边；用"应该没问题"替代。

### 3.4 其余两值（不进 Hero 主句，进入证据抽屉）
- `insufficient`：`缺少{missing_reasons 首项}，这一层我们不算。`（图层整体降级）
- `unsupported_action`：`这类动作（drive/handoff/shoot）本版还不支持时间比较。`（只出现在 60-90s 展开版）

## 4. claim 级图层降级路径（Renderer 联动）

| 失效项 | 关闭的 claim | 保留的 claim | 画面处理 |
|---|---|---|---|
| 球员身份 | C01、C10 点名部分 | C02（zone）、C05 | 点名→"弱侧接应点"；角色点保留 |
| 几何 H | C05、C06、C07、C11 | C01-C04、C09 | 走廊图层关；记分牌照播 |
| 速度/反应来源 | C06 时间比较 | C05 定性走廊 | 退回"走廊是否被占用"定性对照，不硬算秒数 |
| shot clock | 仅 C08 | 其余全部 | 预算条消失，无全局降级 |
| official join 歧义 | C09 | 其余全部 | 官方徽标灰显 |
| T0 后结果变化 | 仅 C12 措辞 | T0 前全部 claim 等价 | 情景半透明→事实实色切换 |

禁止用一个全局 confidence 阈值把所有图层一起关掉。

## 5. 撤回测试 × claim 对照（六类 metamorphic）

| metamorphic 测试 | 词表动作 |
|---|---|
| Future isolation | C12 换措辞；C05/C06/C11 排序与文本不变 |
| Corridor evidence removal | C07 → indeterminate 模板或 withdrawn；C06 降级按 §4 |
| Geometry invalidation | C05/C06/C07/C11 全部 withdrawn，跨 cut 禁用旧坐标 |
| Identity masking | C01 改角色话术；C10 该角色句 withdrawn |
| Assumption perturbation | robust_open → indeterminate 模板（§3.3），删"稳"字 |
| Official join ambiguity | C09 关闭，候选入 quarantine，不任选第一条 |

**验收口径**：六类测试各存一条前后对照记录（claim JSON diff + 解说文本 diff），全部通过=撤回能力 Gate 过。

## 6. kb.pro.v1 桥接（标注 → 词表）

pro_annotate 六 job 产物只有经本表映射后才能进入解说：

| pro 槽位 | 映射 claim_type | 限制 |
|---|---|---|
| identify.players | C01（confidence≥0.8 才点名） | unknown_players 永不点名 |
| identify.scoreboard | C03 | 与帧内 OCR 双源对齐 |
| space_gravity.space_field | C05 的定性佐证 | 不得单独升级为 window_race |
| gaze_biomech | （词表外，仅 evidence_refs） | 不直接播报 |
| win_impact.win_context | C08 + leverage 修饰词 | relative_score 不播 |
| counterfactual_pro | C10/C11（causal_claim: false） | alternatives 概率不播数值 |
| commentary_pro | 叙事语料参考 | 必须拆解回 claim 后重组，禁止整段直出 |

## 7. 本 v1 冻结范围与遗留

- 冻结：12 个 claim_type、三 verdict 播报模板、降级路径、撤回对照。
- 遗留（不阻塞）：英文版模板（决赛若需双语）；`stable_under` 徽标的中文话术；TTS 时长实测后的字数裁剪（按架构令 §7 末段，实测裁剪不臆测）。
