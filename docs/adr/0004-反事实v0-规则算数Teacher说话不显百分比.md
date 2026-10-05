# 反事实 v0：规则算数、Teacher 说话，屏幕不出现百分比

冠军核心 `counterfactual/` 当前零实现，而手册与缺口合同在"能不能上屏显示概率"上直接冲突：手册 §29 第⑨步要求"每条路线出现 action probability"、§12 overlay 示例写 `"label": "51% Pass"`；缺口合同 §8.3 规定"rule 只写 `relative_score`，只有 held-out actual-action gold 报告出 Brier/ECE/reliability 之后才允许 `calibrated_probability`，专家排名仍不是行为概率"。决定采用后者并让画面口径随之降级：A/B/C 候选与相对强弱由规则在**可信坐标**（ADR-0002 的小金标）上计算——距离、角度、传球走廊是否被切、协防是否收缩；Teacher（qwen3.8-max / GLM-5.3）只承担解释层，输出"为什么这么选"和"如果走 A 条路会怎样"的叙述，不产出任何数字。屏幕上是排序 + 强弱条 + 定性标签，不出现百分比。手册 §25 的解说模板本身也只断言"概率最高"，与此口径一致。

**备选方案**：
- 用 JEV-Omni 在 H800 上真跑概率分布——保住 `51%` 的视觉冲击，但该模型并非篮球行为概率模型，输出仍无校准证据，等于把"编数字"换成"未经校准的数字"，且 72GB 权重+推理要占用 10/7 的工时。
- Teacher 直接输出 A/B/C 概率——半天就能出画面，但正面违反纪律#2"不让 LLM 猜 CV 能算的数"，决赛被问"这个 51% 从哪来"无法作答。
- 砍掉反事实、只押 CreationValue 归因——规避概率口径，但丢掉与 Inside the Game 差异的上半段（"他当时有哪些选择"）。

**后果**：① 地图 §5 冠军画面第⑨步从"每条路线 action probability"改为"每条路线相对强弱 + 排序"，这是对手册的**有意偏离**，后续任何人把百分比加回屏幕都算破约；② overlay schema 的 label 字段需允许 `rank|strength|narrative` 三类而非 `"{pct}"`；③ `player_agent.py` 现有的"rule score 冒充概率"输出必须改掉才能上屏；④ 若日后想真上概率，前置条件是 held-out 真值 + Brier/ECE 报告，不是改 UI。
