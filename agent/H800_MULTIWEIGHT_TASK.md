# H800 多权重特征训练任务书（BasketJEV 特征通道增强 · 决赛版）

> 发单：主Agent 2026-10-10 16:4x · 执行：BasketJEV/H800 训练线
> 数据已推送：`/root/autodl-tmp/official_digest/`（官方 digest 37 件+ESPN 10-09 单场+roster 映射）
> 窗口：今晚发车 → 10-11 决赛前出结果。**底线纪律：锁定评测集 v3B acc 91.4% 不退化，退化即弃。**

## 一、目标

给 BasketJEV(v3B) 增加 4 维先验特征通道，微调出 `v3B-official`：

| 特征 | 来源 | 覆盖 | 缺省策略 |
|---|---|---|---|
| `xfg_prior` | official_xfg.AVGSHOTQUALITY | 两队 8 人 | 缺=0.5 + mask 位 |
| `gravity_prior` | official_gravity.OVERALL_GRAV（归一） | 两队 18 人 | 缺=0.5 + mask |
| `profile_prior` | players_base.FG_PCT | 两队 35 人 | 缺=0.45 + mask |
| `pose_conf` | 逐帧 pose17 均置信（已有通道可直接复用） | 全量 | 已有 |

## 二、对齐方式

1. roster_20261009.json（英→中）× knowledge_base/kg/player_aliases.csv × SportVU 球员 ID 表——**先跑覆盖率统计**：636 场训练集中这 27 人出现占比多少（<5% 则该特征只有 mask 价值，如实报告并降级为"附加实验"）；
2. 覆盖可行（>15% 样本可标注）：按 actor_id 拼接 4 维特征+mask 位，v3B 热启动微调 5-10ep（lr 与 v3B 终值一致，勿 auto）；
3. 锁定评测集对比：acc/macroF1/ECE 三指标 vs v3B 基线——**任何退化即放弃**（决赛用 v3B）。

## 三、产物

- `best.pt` + `train_report.json`（含覆盖率统计/特征重要性若可/ECE）
- 结论三选一：`SIGNIFICANT`(采纳进决赛) / `NEUTRAL`(不用) / `REGRESSED`(弃)
- 训练终态自动推送（train_report.json → Hermes 微信通道，既有纪律）

## 四、GPU 与编排

- ⚠️ **发车实例=H800-westb-35048（有卡 80G）**——42877 无卡模式 CUDA 不可用(nvidia-smi 损坏,asset_index 10-10 实测);数据在 42877 的 /root/autodl-tmp/official_digest/,35048 先 scp 拉取或走队桶 awsbatch/ 镜像;
- screen 链式,防断连;
- 参考 basketjev_repo 现有 finetune 入口，特征拼接处加在 actor 特征向量后（勿动 label 头）。

## 五、红线

- 不改锁定评测集；不用 10-09 单场数据训练（它是评测素材不是训练素材）；
- 失败也推 FailureReason（全员训练成果推送纪律）。
