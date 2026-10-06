# conv-20261006-0345-标注线卡1自主循环

> 前窗：conv-20261005-1954-Hermes百炼倒序标注（framefeat 11,038 帧收官）。本窗起按用户自主运行协议执行。

## 宣告（协议第 2 步）

- **我 = DISPATCH 卡1 Owner**（标注 Agent → T1 Episode+Gold，B+C 线；主 Agent 04:2x 已代记认领，来源 690abe09 自运行合同，无漂移）。
- **上游** = T0 Input Manifest（主 Agent 已交付 ✅，run_manifest verify MATCH）+ gate6_preview.jsonl top5 候选（卡1 指定）；**下游** = T2 Sole Builder（卡5，金标作 builder 输入与 V3 验证基准）、审计线卡7（小金标抽验）。
- **第一个断点** = T1 小金标工具包（9 时点 schema + 校验器 + 预标注建议管线，预填必须标 suggestion）+ Top3 目验材料包；episode 冻结本身需 B+C 人工目验，我先把工具与材料备到"人来即标"。

## Round 1-2（03:3x-03:4x）

**Round 1 flagged 复核臂**（验收线预注册：覆盖≥95% flagged + 复核后下降）：
- review_flagged.py 部署 Hermes，链式 sample(311)→12-07(41)，10 workers；03:36 实测 122/193 推进中；完成后自动通知，产物 results_review.jsonl → 重跑验证器回填 GATEREPORT。
- 勘误：DISPATCH 卡3 原记"复核臂待 4090 开机令"是误判（纯 API 任务，帧在 Hermes），已在卡3 状态行纠正防双跑。

**Round 2 T1 金标校验器**（预注册验收：正例 PASS+反例正确 FAIL）：
- `tools/mm/validate_gold.py`（nba.gold_episode.v0：9 时点强制/纯人工 annotator/四态 ball·possession/ground 泄漏红线/jersey 禁猜名/O-D-S-F 词表/make-miss 成对/role 双角色）。
- **验收硬证据**：gold_ep_001.fixture.json → PASS（9 时点/27 球员/45 court 点）exit=0；_bad.fixture.json（7 时点/模型 annotator/6 类违规）→ 正确 FAIL exit=1。词表首跑误杀 left_corner 复合键→修正 COURT_VOCAB 后复跑双绿。
- fixture 孅 `knowledge_base/processed/gold_episodes/`（正例=人类标注时直接复制的模板）。

**Round 3 候选目验材料包**：gate6_preview top5 → candidates.json（t/holder/scv/best_pass/窗口）+ 65 帧本地(21MB 未入 git)+README 目验操作指引；**断点=episode 冻结需 B+C 人工目验**（唤醒条件=目验完成）。

**记录**：GATEREPORT.md 三节（R1 进行中/R2 双绿/R3 材料包）+ DISPATCH 卡1/卡3 状态行回写。

## Round 1 验收回填（03:5x）— PASS
- 复核臂完成: 224/224 唯一 flagged 100% 覆盖（193+31，flagged 条目数 352 含同帧多违规）
- 应用修正 224 帧逐帧 JSON（game/possession/material_type + confidence，`_review` 标记）
- 复跑验证器: **sample 311→83 (0.8%)、12-07 41→5 (2.0%)**——预注册验收线（≥95% 覆盖 + 显著下降）双 PASS

## Round 4（03:5x）Agent 目验臂 — 用户令"执行下一步"

- eyetest_candidates.py: 5 候选×4 帧 VLM 打分。**关键发现：污染=yes 全员一致（台标/比分条=转播固有，不作淘汰项）**。
- 双标准推荐：分数 Top=**cand5**（t=3341.83，clarity9/suit7）；规格契合 Top=**cand4**（t=3301.01，挡拆+轮转=方案§5 WindowRace 原型，identity9 利好 V3）。
- 待用户一词冻结（「4」或「5」）→ 触发小金标量产（prefill 建议→人工确认→V3）。
- 发现并修复：artifacts/gold_prep 被 gitignore，GATEREPORT 等小文件此前未入库——已 -f 强制入库（862f1a4a）。

## Round 5（04:4x 盒内时间 16:40）— v5 训练发车（用户开机令）

- 4090 GPU 在线核验 ✓；盘上五要件：v4_anneal_train(4089)/omni_lora_v4/final/guard/oss_env ✓
- **格式发现与配方修正**：en_para=原始英文 ASR 段非训练对 → 句子级转换+采样 2000 条（中文主导防语言漂移），v5_train=6089 对 seed42
- boot4_chain.sh：组装→v4 热启动×5e-5×cosine×1ep→双评估（锁定场 vs 42.1%/干净域 vs 43.6%）；guard4=4h 超时保险→OSS kb/train_backup/v5/→自动关机
- 16:40 发车，GPU 61%/18.8GB；**ETA：训练 ~30-40min + 评估 ~15min ≈ 17:30 ALL-DONE → ~17:45 关机**
- 探针计划：17:00 中程（loss 定拍）→ 17:25 尾段 → 17:35+ 密探 eval 结果

## Round 6（04:5x）— v5 训练早夭 + 盒自动关机（止损回报）

- 16:41 探针 GPU 61%/18.8GB 正常 → ~16:50 起 SSH banner 立失（Hermes 对照正常）= **盒已下电**
- **最可能链路**：v5_train 早夭（原因待取证）→ 链无条件走完 → ALL-DONE → guard4 备份空目录 → sleep30 → shutdown（~16:47）
- **待取证**：重启后 `tail /root/autodl-tmp/logs/v5_train.log`（崩溃堆栈）+ boot4.log + autoshutdown4.log 时间戳
- 疑点清单：VRAM OOM（18.8/24GB 边缘）/ en 对长度触发截断异常 / data 校验拒收合成对
- **止损**：连败 1 次；唤醒条件=用户控制台确认状态并开机 → 我立即取日志定位 → 修复 → 重发车
- 成本损失：~¥0.5 GPU；guard4 的 OSS 备份为空目录（无产物损失）

## Round 7（05:1x）— v5 训练成功收官（更正 R6 误判）

- **更正**：R6"早夭"判断错误——真相是 16:40-16:55 全链**成功**（15 分钟），16:56 关机=guard 见 ALL-DONE 的设计行为（我 16:50 后探针撞上关机窗口才误判）
- 硬证据：v5_train.log `TRAIN DONE`（3045 步，loss 1.7-3.5，mem 17.2GB 稳）；适配器 3 文件 16:56 备份 OSS kb/train_backup/v5/；eval_v5.py ADP 实指 v5/final（track 标签 sed 未中=纯装饰）
- **v5 战报**：锁定场 **↓44.1% 新王**（v4=42.1%，+2.0pp）；干净域 ↓40.1%（v4=43.6%，-3.5pp=英文混合预期代价）；val n=40 小样本注记
- 配方沉淀：boot4_chain.sh（zh4089 主导+en 采样 2000 句子级转换 seed42）+ guard4
- 4090 现状态：用户已开机、空闲无排队任务；适配器双备份（盘+OSS）——建议关机待令

## Round 8（05:2x）— cand4 工作冻结 + T1 标注器交付（用户令"推进下一步"）

- **cand4 工作冻结**（agent 冻结+用户可否决）：episode 3292-3310s，9 时点 [3293..3309 步长2]，帧已就位；user_veto 字段写明可一句话改选 cand5（管线仅改配置）。
- **T1 标注器交付**：`artifacts/gold_prep/episode_cand4/annotator.html`（单文件离线页：球场语义点/球员脚点+号码队属/球四态/持球/导出 gold JSON 直配 validate_gold.py；annotator 强制真人；纪律内嵌）。
- 依据：用户连续三次"推进"=操作裁决下放；架构红线不动——金标**确认权仍在人**（annotator=真人 + validate_gold 强校验）。

## Round 9（05:4x）— boot5 球检测发车受挫（RF key 吊销）+ HTML collect bug 修复

- 用户令发车球检测 → 部署 boot5_chain.sh+guard5.sh+RF key(stdin, 34B) → **SDK 401 "key revoked"**（cloud_env.local 的 ROBOFLOW_KEY 已失效）
- guard5 按失败分支走：无产物跳过备份 → 盒自动关机止损（零损失）；链与脚本已备好，新 key 一到即重发
- 球数据二选一待用户：①提供有效 Roboflow API key（roboflow.com→Account→Keys）②开 H800 从其数据盘 /root/autodl-tmp/ball/(662MB) 拷出；OSS 无备份（已查证）
- **HTML 修第二处 bug**：collect() 原会用当前面板值覆盖全部 9 帧的 possession → 改为 change 事件逐帧写回（刷新后生效）

## Round 10（06:3x）— 球检测改道 OSS 取数版（用户令：4090 从 Roboflow 爬数据+训练）

- RF key 已吊销（401）→ 发现**更优解**：训练线 Agent 已备 `boot6_ball.sh`+`ball_fetch_roboflow.py`（BALL_STATE_PLAN 方案 B）——**本地 HF 镜像包** `_pack/ball_det/ball_yolo.zip`（164MB，NBA 广播帧域、ball 单类 1945 框、CC BY 4.0），完全不需要 RF key
- 已推 OSS `train_data/ball_yolo.zip`（164MB ✓ 验证）；boot5_chain.sh 重写 **v2=OSS 取数版**（拉包→解包→服务器端 data.yaml 单类→yolo11n@960 60ep cos_lr patience20→val→产物存在才 ALL-DONE）；guard5 路径更新（ball_det_v1，有产物才备份+关机）
- **盒又自动关机**（boot5 失败分支）→ 开机探针已挂（5min 轮询，6h 窗口），用户开机即自动接管：部署→发车→探针照旧
- 待用户：**再开一次 4090**（其余全自动）

## Round 11（06:4x）— 球检测训练成功收官 ✅

- boot5 v2 全链 11 分钟完赛（18:34-18:45）：nano 模型@960 + 单类简单数据 + patience 早停 → **合法快速**
- **验收：ball Box mAP50 = 0.865 / mAP50-95 = 0.537（166 val 实例）**，起步线 0.5 大幅破线 PASS
- best.pt + val 日志 → OSS `kb/train_backup/ball_det_v1/` ✓；18:46 设计性关机零空转
- 守卫日志双段对账：17:43 段=首败关机（RF key 吊销）/ 18:46 段=成功关机，无异常
- P0 价值落地：ball 检测可用 → possessor 置信 → T3 WindowRace 持球前提解锁（卡4① 达成，执行器=4090）
- 下一步：best.pt 接入 state_builder/possession 链（B 线）
