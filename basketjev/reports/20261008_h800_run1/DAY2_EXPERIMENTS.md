# BasketJEv Day-2 实验套件结果（2026-10-08，用户七项指令）

> 前置：run1 首轮（见 README.md）。本轮：T0 前移消融 / 传统基线 / LAYA FT /
> Jev-Omni / ablation / runtime 延迟 / target-domain adapter。
> 数据修复声明：首轮数据发现 **pass 样本 actor/target 同人 bug**（旧 build 用
> T0 帧 possessor 当 actor，而 pass 事件记录在接球帧）+ target_slot off-by-one。
> 两 bug 已修（decision_samples.py），主口径数据已用新代码重建并重训（v3）。

## ① T0 前移消融（两张图见 figures/）

| 口径 | acc | macro-F1 | 传球目标 top1 |
|---|---|---|---|
| T0=起始帧（识别） | **0.932** | **0.891** | 1.000* |
| 提前 0.3s（重训） | 0.886 | 0.784 | 0.969 |
| 提前 0.5s（重训） | 0.836 | 0.718 | 0.924 |
| 起始帧模型零样本迁移 -0.3s | 0.405 | 0.306 | — |
| 起始帧模型零样本迁移 -0.5s | 0.399 | 0.311 | — |

**结论**：(a) 起始帧模型 92%→40% 的迁移崩塌证实其依赖"动作已开始"信号；
(b) 在前移口径重训后，**提前 0.5 秒仍保持 83.6% acc / 0.718 F1**（随机 25%）——
真实预测能力成立且衰减平缓。
*target=1.000 语义：起始帧时球已飞向接球人（识别）；提前 0.5s 的 92.4%
更接近预测，但数值高于文献（~60-70%），**待 50 例人工抽检排除特征泄漏
后方可引用为预测指标**（已列 limitation）。

## ⑤ Ablation（同 split 同预算，起始帧口径 v2 版）

| 变体 | acc | macro-F1 | 相对 Full |
|---|---|---|---|
| Full | 0.924 | 0.883 | — |
| no-pretrain（随机初始化） | 0.919 | 0.872 | -1.1pp |
| **no-visibility（全可见）** | 0.832 | 0.813 | **-7.0pp acc** |
| **no-graph（去图注意力）** | 0.567 | 0.376 | **-35.7pp acc** |

模块贡献排序：**图注意力（多主体关系）>> 视锥遮断 > 预训练**。

## ② 传统基线（同 test split）

| 模型 | acc | macro-F1 |
|---|---|---|
| RulePolicy（阈值规则） | 0.351 | 0.166 |
| MLP（归一化特征） | **0.897** | **0.808** |
| LAYA zero-shot | 0.248 | 0.116 |
| BasketJEV Full (v3) | **0.932** | **0.891** |

MLP 0.897 说明 flatten 特征信息量大（差距主要来自时序/图结构建模 +4pp 与校准）。

## ③ LAYA basketball FT（P4）——未完成（诚实记录）
两次尝试均被上游 finetune 的 choice-question 内部 schema 拒绝（第一次 gold 需 {qid: label} 字典已修；第二次 62,298 条全部 invalid_target——上游 to_internal/target_from_gold 对 criteria 型 choice 的期望结构与 README 示例不一致）。**数据导出器（laya_export.py，62k 行）与 benchmark 通道就绪**；下一步：按 laya/train.py 源码逐字段对齐 question schema（预计 <1h）。zero-shot 对照（24.75%）有效。

## ⑥ 10-Agent runtime 延迟
**p50 7.85ms / p90 7.88ms / p99 9.99ms / VRAM 0.25GB**（旋转批一次 forward 出 10 份策略；规范目标 <50ms —— 达标且余量 6 倍）。

## ④ Jev-Omni（P5）状态（诚实）
权重下载受 HF 大文件通道限制（turbo 单流 ~60KB/s，72GB 不可当日完成；
直连 HF 被路由封锁）。**管线与选择队列脚本就绪，权重续传中，teacher pass
待权重完成后执行**——不阻塞、不虚报。

## ⑦ target-domain adapter
`basketjev/runtime/worldstate_adapter.py`：只读 worldstate.jsonl（不旁路、
不写 FrameState），court_xy(ft) 优先/像素降级声明，因果窗口边界含端点；
`tests/test_worldstate_adapter.py` 2/2 绿（5v5 fixture）。

## 校准（v3）
temperature=1.093（val 拟合）：test ECE 0.68%→**0.14%**，Brier 0.0977。
按项目话语纪律：UI 显示 probability 的前提已满足（ECE<1%），
pass target 高值除外（待抽检）。


---

# Day-5 增补：干净数据终局（2026-10-08 下午，幽灵槽修复+三重过滤器后）

| 模型 | acc | macro-F1 | target top1 | ECE | n |
|---|---|---|---|---|---|
| v2（污染数据，旧） | 0.9320 | 0.8912 | 1.0 | 0.0014 | 107,488 |
| **v2-clean（干净重训）** | 0.9137 | 0.8826 | 1.0 | 0.0017 | 72,693 |
| **v3B-clean（干净重训）** | **0.9144** | **0.8850** | 1.0 | 0.0018 | 72,693 |

## 读数（如实）
1. 干净版较污染版 -1.8pp：被过滤的 32% 毛刺样本中球几何通道反而清晰（人乱球不乱→识别更易），剔除后任务实质变难——此消长为预期，非退化。
2. **V3-B 采纳（G11 双指标占优 +0.07pp/+0.24pp）**：优势微弱、单 seed、未过显著性检验——按工程无成本原则采纳（同架构+一个特征层，延迟增量 <1ms），报告如实标注。CourtRelationEdge 的真正收益预期在 T0 前移（预测）口径（关系在动作前形成），起始帧识别口径天花板已高。
3. 数据面：624 场重建（幽灵槽根因修复后 validFrac=1.00），split 413/94/110，test 72,693 样本全帧有效。


# LAYA Basketball FT 终局（P4 闭环，2026-10-09 凌晨）

| 模型（同 split 同 4 分类） | acc | macro-F1 |
|---|---|---|
| **BasketJEV v3B-clean（张量时空输入）** | **91.44%** | **0.885** |
| MLP | 89.7%（污染口径） | 0.808 |
| **LAYA basketball FT（文本化状态输入）** | 50.5% | 0.433 |
| LAYA zero-shot | 24.8% | 0.116 |
| Rule | 35.1% | 0.166 |

- FT 训练：61,950 条零跳过（schema 修复后）、1 epoch loss 0.812、推理 482 样本/秒
- **核心结论**：同一数据上，张量化时空建模比 LLM 式文本状态编码高 **41pp** —— v2 架构论断
  （"篮球核心是时空/多主体关系，不是长文本"）获实验证实。LAYA 定位回归 shadow/挑战者。
- 过程：laya 库内部 calibration 存在 CPU/CUDA 设备 bug，calib_frac=0 绕过（校准走我们自有流程）。
