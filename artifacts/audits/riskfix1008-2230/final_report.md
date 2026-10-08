# 比赛级训练风险整改执行回报

> run_id: riskfix1008-2230 | 2026-10-08T15:49:41Z | Lead=ZCode主Agent(GLM53-Lead) | 合同=GPT6Astra执行合同v1.0

## 已完成
- T0 基线+证据盘点：baseline.json；evidence_inventory(52事实/20风险/5矛盾) — 证据在 artifacts/quality/riskfix1008-2230/
- T1 RunManifest v1：tools/riskfix/run_manifest.py（稳定哈希/dataset_version/split_guard/防篡改check）
- T2 批量任务层：basketjev/train/batch_runner.py（原子state/断点三重匹配/needs_review/中文路径）
- T3 v032身份门禁适配：tools/riskfix/identity_v032_adapter.py（七状态/spot_check铁律/过期撤销/review_queue三件一致）
- T4 场景合同：tools/riskfix/scene_contract.py（组隔离防泄漏/pseudo禁入test/INSUFFICIENT_EVIDENCE/门控+unknown降级/主动学习队列）
- T5 训练资源适配：tools/riskfix/train_resource_adapter.py（显存探测/OOM回退/梯度累积/checkpoint resume/wall-time安全停/mock全链）
- T6 离线质检：tools/riskfix/quality_report.py（六检查/七指标NOT_RUN语义/阈值provisional/报警带SHA追溯）

## 验证
- 命令：python -m pytest tests/test_riskfix_run_manifest.py tests/test_batch_runner.py tests/test_identity_v032_adapter.py tests/test_scene_contract.py tests/test_train_resource_adapter.py tests/test_quality_report.py -q
- 结果：**125 passed**（10+11+35+20+27+22）；py_compile 6模块 OK；git diff --check OK
- 运行 Git SHA：517ac510a5c5f9f2df979f410033bcf2d8fd8120（含本地merge 2d001fc75；未推送）
- dataset_version / config_sha256：N/A（本轮交付工程能力，未跑真实训练）

## 未完成与原因
- NOT_RUN：AWS全链（合同禁止）；真实GPU训练接入；CLIP场景训练；延迟实测；requirements锁；MOTA/IDF1/OKS（无GT）
- BLOCKED：场景transition(2/30)/replay(13/50)补标=外部数据依赖（INSUFFICIENT_EVIDENCE按设计）
- UNVERIFIED：身份准确率（无独立GT）；质量阈值校准（provisional）；并发>1（实现未测）

## 风险回归
- 仍可能翻车：适配器未接线（golden_retrain/rfpk/basketjev仍写死参数）→10-10现场限时训练仍依赖人工降档；场景稀有类不足→门控对replay粒度保守
- 触发条件和降级行为：OOM→声明式回退已测但未在真卡验证；manifest跨机器check依赖同路径（绝对路径入manifest）

## 副作用检查
- 是否上传、部署、推送或删除：**均无**（仅本地 merge origin/main 同步，未推送）
- 是否发现其他 Agent 未提交改动：是（Handoff/MAST/REPORT_BOARD/conversations/golden_overlay artifacts），已保护未触碰

## 下一步建议
- 用户裁定 commit 方式（tools/ + tests/ + basketjev/ 域按冻结规则允许；建议 commit+push 补冻结完整性）
- batch_runner 接一次真实训练 argv 试跑；场景补标 transition≥30/replay≥50 后重跑 scene build
- golden_retrain/rfpk 换接 train_resource_adapter（另派工单）；requirements 锁+seed 固定收尾

## 20项风险终态速览
- #1批量任务层: PARTIAL|batch_runner.v1建成(11测试):manifest/原子state/断点SKIPPED_CACHED三重匹配/退避/needs_review/中文路径;未接真实训练任务
- #2 S3云路径: NOT_RUN|合同禁AWS;主仓既有submit_train_pk(94作业实战)在案待接
- #3 GPU自适应与截断: PARTIAL|train_resource_adapter建成(27测试):probe/plan_batch OOM回退8→4→2/grad_accum/CheckpointTracker原子resume/WallTimeGuard=TIME_BUDGET_EXHAUSTED/mock端到端;侦察确认4真实入口均写死batch/imgsz/device且无max_runtime;未接线
- #4数据版本化: PARTIAL|run_manifest.v1建成(10测试):稳定哈希(POSIX排序/8MB分块/中文同内容同哈希)/dataset_version变更敏感/UNVERIFIED阻断/split_guard/CLI build+check防篡改;未在真实训练run使用
- #5身份真人瓶颈: PARTIAL|v032合同适配层建成(35测试):七状态机/spot_check铁律/300s过期reconfirm/撤销重放无效/nba.review.v1三件一致/覆盖拒绝;真实抽检记录未落盘(human_pending)
- #6颜色OCR脆弱: NOT_RUN|范围外;方案v1 P1=视觉LLM读号
- #7场景分类器: PARTIAL|scene_contract建成(20测试):六类+unknown单列/组隔离切分零泄漏/pseudo禁入test/INSUFFICIENT_EVIDENCE/门控六映射+unknown降级/主动学习去重队列;真实CLIP训练未跑,transition=2/replay=13必然BLOCKED(设计使然)
- #8 track跨镜头: PARTIAL|shot_group/scope语义基础设施就位(scene+identity);聚合统计工具未做,重ID决赛
- #9质量抽检协议: PASS(离线)|quality_report建成(22测试):六检查+七指标NOT_RUN语义+报警带run_id/dataset_version/SHA+阈值provisional;真实run校准UNVERIFIED
- #10 ffmpeg单点: PARTIAL|非零退出检测入quality_report;重试与色彩空间校验未做
- #11指标单一: PARTIAL|指标框架+mAP/MOTA/IDF1/OKS/混淆/延迟p50p95p99槽位;真实测量NOT_RUN(无GT)
- #12可复现性: PARTIAL|manifest提供config/code/dataset_version/seed字段;requirements锁未做
- #13延迟数字: NOT_RUN|分位数计算器建成,无实测
- #14中文耦合: NOT_RUN|范围外,答辩口径准备
- #15参数拍脑袋: PARTIAL|阈值全部provisional+可追溯;敏感性扫描未做
- #16版本不一致: PARTIAL|新模块全带schema_version/__version__;队友仓pyproject 0.2.0未改(范围外)
- #17 CLI错误处理: PASS|新模块统一快速失败+退出码约定(0/1/2/3)+输出防覆盖
- #18路径防护: PARTIAL|新模块全resolve+中文/空格路径测试过;工具库本体未改
- #19日志框架: PARTIAL|quality_report消费结构化JSONL;训练侧print→logging未做
- #20报告字段错位: PARTIAL|适配层rows/report/queue三一致(35测试);v032本体identity_status=None尾巴在队友仓