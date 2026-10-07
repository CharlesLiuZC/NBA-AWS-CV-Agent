# BasketJEV v1 首轮 H800 训练结果（run 2026-10-08）

> 数据：NBA 2015-16 SportVU（linouk23 镜像 636 场下载，624 场构建成功，game-level split 417/96/111）
> 环境：H800 PCIe 80GB / Python 3.10 / PyTorch 2.5.1+cu121 / BF16；模型 16.3M 参数
> 链路：无人值守 auto_night（Gate→finetune→calibration→eval→auto shutdown）

## 核心指标（全部来自 checkpoint 重算，非训练日志）

| 指标 | 值 | 说明 |
|---|---|---|
| pretrain val trajADE | **2.7014 ft** | vs 恒速基线 3.1276（Gate A PASS，提升 13.6%） |
| finetune val macro-F1 | 0.8833 | 96 场 val，n=92,426（Gate B PASS） |
| **test acc** | **0.9243** | **111 场未见比赛，n=107,454** |
| **test macro-F1** | **0.8831** | 与 val 一致（无过拟合） |
| per-class F1 | shoot .879 / pass .993 / drive .931 / hold .912 | |
| 校准 | T=1.0836；ECE 0.63%→**0.09%**（test），Brier .1075 | temperature scaling on val only |
| pass target | top1 .164 / top2 .281 / MRR .333 | 9 槽（含对手槽）联合排序，偏弱如实记录 |
| LAYA zero-shot（对照） | acc .2475 / macro-F1 .1157 | 随机水平=零样本下限；494 samp/s |

## ⚠️ T0 语义诚实声明（重要）

当前 **T0 = 动作起始帧**（出手/接球/突破启动的当帧）。T0 当帧特征（球速、球离手
起点等）天然携带"动作已开始"的信号，因此上表应表述为**起始帧动作识别准确率**，
而非"提前 X 秒的预测能力"。因果纪律本身没有被破坏（特征切片严格 ≤T0，
future isolation 有单测锁死；game-level split；校准仅用 val），但任务难度语义
必须如实标注。**下一轮（v1.1）T0 前移消融（-0.3s/-0.5s）** 将量化真实提前量下的
指标衰减，那是衡量"预测"而非"识别"的关键实验。

## Provenance

- 训练 run：`basketjev-pretrain-20261008-014200`（20k 步）/ `basketjev-finetune-20261008-023828`（6k 步）
- 每个 run 的 manifest（git_sha/config_hash/seed/GPU/env）在 H800 `/root/autodl-tmp/runs/<run_id>/manifest.json`
- 数据集：`split.json` 417/96/111 train/val/test；11 场被拒 = 4 上游坏 7z + 1 非 7z + 6 因果检查严格拒绝（宁缺毋滥）
- 文件：SUMMARY.json（链汇总）/ gates.json / test_report.json / calibration.json / laya_zero_shot.json
- LAYA 环境独立（conda env `laya`，laya 0.4.0 + transformers 4.57.6，v2 §19 三环境隔离）

## 剩余缺口（下一轮）

1. T0 前移消融（提前预测能力量化）
2. RulePolicy/MLP 传统基线（v2 §62 表未填行）
3. LAYA basketball fine-tune（P4）
4. Jev-Omni selective teacher（P5）
5. Ablation（no-profile/no-graph/no-visibility 等，v2 §66）
6. 10-Agent runtime latency 实测（代码已备：basketjev/runtime/batch_inference.py）
7. target-domain（赛事视频→WorldState）适配
