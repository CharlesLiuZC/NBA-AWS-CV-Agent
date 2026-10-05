# conv-20261006-0329 court-v2-h800（DISPATCH 卡4）

## 宣告（三行）
1. 我 = **卡4 Owner**（H800 训练 → BallState 阶段2 + court_v2，B 线支撑）；本会话前身已交付 court_v2.pt（GOLD-200 p50=54.2/p90=124.9）+ task10 换代 + COURT_LOOP_PROMPT.md。
2. 上游 = 卡1 标注线（T1 小金标 + V2 几何 held-out 金标，进行中）、T0 manifest（主Agent 已交付）；下游 = 卡5 T2 Sole Builder（court H observation 消费者）、T3 WindowRace（米制脚点基座）、卡7 审计线（V2 见证）。
3. 第一个断点 = **BP-1：`tools/court_v2/court_h_eval.py`（V2 三指标分报评估器，纯 CPU，GPU 保持关机态）**。

> 循环协议：六步（领断点→写验收线→最小执行→真跑拿证据→回写三处→全绿推进）；连败3换策略；外部资源挂起写明唤醒条件；50%上下文先落盘再 compact。

## 轮1 · BP-1 court_h_eval.py（全绿 ✅）

- 验收线（预写）：三指标分报+分母+SHA／①真实数字与07口径分离／②待预注册／③N/A等卡1
- 执行：`tools/court_v2/court_h_eval.py`（corner=离线解 vs GOLD-200 8置换对齐；line_dist=B0 人工线点经模型 H 反投世界到边线垂直距离）
- 真跑证据：①corner **p50=57.6/p90=171.2px**（分母190/200，gold sha b0a63fa6/quads sha 06a7872c；07 推理口径 54.2/124.9 并列不互换）②line_dist **p50=0.7ft/p90=2.7ft**（15簇×8点，model sha 680f85f1，待预注册）③foot_err_m N/A（等卡1 V2 held-out 金标）
- 排障2红：gold 键前缀不匹配(0/200→190/200)；浮点往返误差平凡指标删除
- 回写：GATEREPORT_court.md BP-1 节 / DISPATCH 卡4 / 本日志；commit 见 git log
- 下一断点：BP-2 solver emit_observation（court_h_observation.json）
