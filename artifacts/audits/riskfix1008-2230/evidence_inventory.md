# 比赛级训练 20 项风险 · 证据盘点（evidence inventory）

> run_id: `riskfix1008-2230` ｜ 生成: 2026-10-08 22:38 (UTC+8) ｜ Agent: Flash-Evidence（只读）
> 机器可读版: 同目录 `evidence_inventory.json`（已通过 json.load 验证）
> 路径均相对 `D:\Desktop\NBA AWS`。三类分级: **fact**=本仓机器产物(json/源码/git/zip/命令输出)直接验证或多处独立一致；**reported**=单一人类文档自述其亲历实验(原产物在 E 盘/S3 不在本仓)；**inferred**=子代理推断。

## 一、总览

| 维度 | 数 |
|---|---|
| facts 条目 | 52（fact 23 / reported 28 / inferred 1） |
| 风险覆盖 | 20/20（SUPPORTED 14 / PARTIAL 6 / 无 CONTRADICTED / 无 INSUFFICIENT_EVIDENCE） |
| 跨文档矛盾 | 5 组（C1-C5） |
| NOT_FOUND | 6 项 |
| 待人工 | 7 项 |

## 二、20 项风险 → 证据映射

| # | 风险摘要 | 判定 | 关键证据（fact 编号 → 出处） |
|---|---|---|---|
| 1 | 无批量/多视频任务层 | SUPPORTED | F041 README:96"无持久化队列/GPU 调度/训练集版本锁定"；旧版 `video_identity_pipeline.py` 单视频参数；五版 zip 无 manifest 模块 |
| 2 | S3/云路径非一等公民，靠手写 sm_job.py | SUPPORTED | F030 交接手册:49 `python _work/sm_job.py`；README:97"AWS 长期训练不属于默认流程" |
| 3 | batch/imgsz 写死 + 4h 截断 | SUPPORTED | F002/F003 训练报告:5,34,57,76-78（T4 4h 已实际触发，60 轮只跑 45-55） |
| 4 | 数据版本化缺失 | SUPPORTED | F041 + F009（summary_court_v8s_seg.json 无标注快照哈希字段） |
| 5 | 身份真人瓶颈（v031 全 unknown） | SUPPORTED | F013/F014/F017 交接手册:31,59；源码实证 v031 拒收 AI 自证；**v032 已落地 ai_assisted 通道但抽检记录仍是假设样例**（F018-F020）；矛盾见 C1 |
| 6 | 颜色映射/OCR 脆弱（43 检 0 中） | SUPPORTED | F026 **smoke-ocr 机器产物直接实证**：detections=43, ocr_candidates 全空, jersey_number=null；F024/F025 球衣混淆双源 |
| 7 | 场景分类器未建，transition=2/replay=13 不足 | SUPPORTED | F021 521 帧六类分布三处一致(378/92/19/17/13/2)；F022 SCENE_GATE_CONTRACT:12"two transition samples cannot support a reliable test score"；F023 转场 2 帧全落 test |
| 8 | track 跨镜头断裂无合并 | PARTIAL | 跨镜头重识别确无；但 shot_id 已入 v032 合同(F051)、外观 gallery 仅 14 行雏形(F048) |
| 9 | 无标注质量抽检协议 | PARTIAL | 600 张 human_pending 复核队列+F035 按视频分组要求+v032 review_queue 已有骨架(F020)；自动报警三件套无 |
| 10 | ffmpeg/解码单点 | SUPPORTED | F027 旧版硬编码 `E:/ffmpeg/bin/ffmpeg.exe`（源码实证）；v032 已修 PATH 探测(F028)；紫帧单源无旁证（C4） |
| 11 | 指标单一 | SUPPORTED | F039 阿门 mAP 暂缺(results.csv 未打包)；F038"诊断 mAP 不是正式评测"；唯一带数指标=杜兰特 mAP50 0.72(F036，auto_v3 部分 1244 帧未复核) |
| 12 | 可复现性弱 | PARTIAL | court 线已记 seed=0(F009)——"种子没固定"对 court 不准确；pyproject dependencies=[] 无锁(F032)；数据版本缺见 #4 |
| 13 | 延迟无数字 | SUPPORTED | F049 仅 smoke 局部 6 帧 2.56s(ENGINEERING_ONLY)；无端到端 benchmark 表 |
| 14 | 中文生态耦合未量化 | PARTIAL | 简报包问题 5 自认台标干扰，全仓无量化产物、无 ESPN 实验——诚实自认的未验证项 |
| 15 | 门禁参数拍脑袋 | SUPPORTED | F031 min_repeats=3/max_human_duration=300 为代码默认值(v030 甚至无后者)；F045 50px→300px 经验校准；--suggest-speed 自标"未校准" |
| 16 | 版本/缓存/文档不一致 | SUPPORTED | F032 pyproject v020/v030=0.2.0 vs README 标题 v0.3（实证）；F033 git 两提交(9989066,cd935fa)曾含 __pycache__；v032 已修大半(动态版本唯一源='0.3.2') |
| 17 | CLI 错误处理两层皮 | PARTIAL | F034 utf8-sig 无效编码名 bug 实证；v032 已加前置校验 raise(run_cv_tools.py:88)；系统性风格盘点无 |
| 18 | Windows/中文路径 imread 无防护 | PARTIAL | F047 v032 四模块 imread/imwrite=0、video 管线走 imencode/imdecode buffer IO——对当前工具线指控已不适用；审计工具已实现中文路径检查 |
| 19 | 无日志框架 | SUPPORTED | F046 源码级实证：四主模块 logging=0，print 合计 5 处 |
| 20 | 报告字段错位（顶层 rows identity_status） | SUPPORTED | F040 v032 rows=dict(candidate,input,resolution) 顶层确无 identity_status（嵌套于 resolution），残留属实，小时级可修 |

## 三、跨文档矛盾（5 组）

**C1 · 3768 帧身份门禁口径（最重要）**
- 侧 A：`骨骼标注报告.md:20-25`（10-08 17:00，未标版本）→ resolved_observations=3768, identity_unknown_rate=0.0（独占 1 号+HOU 强证据）
- 侧 B：`交接手册_数据指南.md:31,59`（v031 口径）→ identity unknown_rate 1.0，3768 帧全 unknown 为设计使然
- 裁定：非数据矛盾，是 **v030→v031 工具行为差异**，源码实证——v030 `identity_evidence.py:101-105` 不验证 reviewer_kind 即判 human_confirmed；v031 `:106-108` 对 zcode_visual_review/vision_model/ai_review 签名追加 `model_review_requires_human` → unknown。用户合同点名的 `骨骼标注报告_v030.md/_v031.md` 本体 NOT_FOUND，现靠"17:00 无版本报告 + 交接手册转述 + 源码行为"三边印证。**引用 3768 身份数字必须注明工具版本。**

**C2 · 时序 REVIEW 数 318 vs 44**：`骨骼标注报告.md:29-37`（300px 位移校准，REVIEW 318/3768=8.4%）vs `README:88`+`交接手册:31`（v031 速度口径，REVIEW 44/3768=1.2%）。两套口径/版本不同，并排引用会误导。

**C3 · 清单 #5"必须二选一" vs v032 已实现 ai_assisted**：清单基于 v031 写作；v032 `AI_SPOT_CHECK.md` 已落地 ai_confirmed_spot_checked+spot_check+reconfirm_needed+review_queue。基线过时而非事实错误；但样例仍是"假设样例"、工具只验证字段完整性不核实签字——**通道存在 ≠ 3768 帧已完成签收**。

**C4 · 紫色场地抽帧单源**：仅 `清单:19` 自述，全仓 grep"紫"仅此一处，无样本/截图/日志旁证。

**C5 · court_v8s_seg 高分 vs data_quality=FAIL 并列**：mAP50=0.9449（summary json）建立在 court-v4 同场随机划分上且无 test split（`test_error: dataset has no test split`）。**对外引用该 mAP 必须携带泄漏注记**，否则误导评委。

## 四、相邻帧泄漏证据链（合同点名项）

| 数据集 | 划分方式 | 证据 | 泄漏判定 |
|---|---|---|---|
| court-v3 | 14 比赛组 train/valid 重叠 + 15 组 dev/test 重叠 + 612 张来源未确认 | handoff_manual.md:36 | 实锤（文档级；split_audit.json 原件在 E 盘 NOT_FOUND） |
| court-v4 | 同场帧随机划分 | handoff_manual.md:37 + summary json `data=court_v4.yaml` | 实锤，0.945 mAP 不证明泛化 |
| 阿门 | train 9378/val 1042，**每 10 帧抽 1 入 val（帧级）** | 训练报告.md:18 | 帧级划分，相邻帧泄漏嫌疑（同 court-v4 模式） |
| 贾巴里（对照） | **train/val 按镜头块划分，防相邻帧泄漏** | HANDOFF.md:36 | 正确做法的仓内先例 |
| 杜兰特 | train/val/test=5150/362/326，划分方式文档未说明 | 杜兰特标注报告:26 | 未披露 → 待查 |

## 五、NOT_FOUND 清单

1. `骨骼标注报告_v030.md` / `骨骼标注报告_v031.md` —— 全仓 find 仅命中无版本号 `骨骼标注报告.md`
2. `会议纪要-1.md` / `会议记录-2.md` —— 全仓零命中
3. `split_audit.json` 等审计 run 原始产物 —— 在 `E:\NBA-Audit-Toolkit\runs\20261008-103426`（E 盘，本仓不可达）
4. E 盘数据原文件（amen_tracks.jsonl / identity_resolution.json / scene_labels.jsonl / yolo_dataset 等）—— 3768/10420/4435/521 等数字只能按 reported 级采信
5. `basketjev/train/batch_runner.py` —— baseline.json 已记录（T2 将新建，非本盘点 scope）

## 六、待人工（human_pending）

1. 3768 帧 identity 真人签字或 v032 ai_assisted **真实**抽检记录落盘（交接手册:68）
2. 贾巴里 3,508 帧人工补标（HANDOFF:19）
3. 600 张审计复核候选填镜头类别/复核人/来源（handoff_manual）
4. 杜兰特 auto_v3 模型补标 1,244 帧按镜头抽查（杜兰特报告:46-47）
5. 场景补标 transition≥30 / replay≥50（交接手册:67）
6. court-v3 612 张来源未确认图归属裁决（handoff_manual:36）
7. AWS 权限恢复后下载 best.pt/model.tar.gz、冒烟、补全指标（训练报告:81-89）

## 七、主Agent 既有分析独立核验结论

对 `docs/specs/2026-10-08-队友CV线扫描与比赛训练不足分析及调整方案v1.md` 抽验 5 项关键结论（court-v3 14 组重叠、court-v4 同场随机、阿门每 10 帧、v032 ai_assisted 通道、court seed=0）**全部与本地证据一致**。唯一分级差异：主Agent §3 将 #18 标"✅P1"，本盘点降为 PARTIAL（v032 已无 imread/imwrite 调用，指控对当前代码不适用）。主Agent"#5 已被 v032 解决"的表述宜精确为"**解法通道已落地、签收动作未完成**"（AI_SPOT_CHECK 样例仍是假设样例）。

## 八、方法与边界

- 读取方式：Read 直读 md/json；zip 经 python zipfile 只读列目录+read 指定文件（未解压落盘）；git 只读 log；无网络命令；未触碰任何密钥文件。
- 主仓冻结纪律：本轮零写入（除本盘点两个产物文件）。
