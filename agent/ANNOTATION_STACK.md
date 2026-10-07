# ANNOTATION_STACK — 标注线任务栈（活账本）

> 由循环 Agent 每轮读写；规则与验收细则见 `docs/specs/2026-10-06-标注线锚定冠军架构与自主循环.md`。
> automation id: automation-98be3f38-70fa-4c45-8850-cdb122412413（*/30 * * * *）｜创建: 2026-10-06 conv-20261005-0040
> 状态机: todo → claimed(轮次/时间) → done(证据路径) | blocked(原因; blocked×2 上浮 Handoff 跳过)

## FINAL_ACCEPTANCE（全绿=循环可停，见 spec §3.4）

| # | 卡 | 判定 | 时间 | 备注 |
|---|---|---|---|---|
| 1 | A-1 黄金回合一集三卡 | **done** | 10-06 03:5x | verify_episode_manifest.py PASS 10/10; 备选位 NOT_RUN 诚实降级 |
| 2 | A-2 9时点小金标包 | **done** | 10-06 04:1x | validate_gold.py blank PASS 70 checks EXIT=0; 人工回填后跑 --filled |
| 3 | A-3 V2 held-out 点集包 | **done** | 10-06 04:2x | validate_heldout.py blank PASS 22 checks EXIT=0; GOLD-200 排除声明+8px/0.60m 预注册门在案 |
| 4 | A-4 六类撤回构造表 | **done** | 10-06 04:5x | run_all --list 6/6 NOT_RUN 显式 + pytest 2 passed/1 skipped(诚实skip, 无假绿); 被引用待 T4/T9 Owner 认领 |
| 5 | A-5 陌生片×2 manifest | **done** | 10-06 05:2x | validate_unseen.py PASS 20 checks EXIT=0; UNSEEN_A=eligible/UNSEEN_B=degraded(V5 双路径覆盖); abstain 片未备不阻塞 |
| 6 | A-6 V7 数字守门集 | **done** | 10-06 05:5x | validate_num_cases.py PASS(24 cases=正8+负16, 三类各≥5, 全带 source_t+grounding); 数字真值全部回源帧级验证记录 |
| 7 | A-7 seed 扩量 | **deferred** | 10-06 06:2x | 理由+重启条件入卡(spec §4 允许); 42 帧已支撑词表, 产能让位人工三包 |

## 任务栈（按优先级执行）

### A-1 黄金回合一集三卡 —— status: done（2026-10-06 03:5x conv-20261006-0328）
- 产出: `artifacts/gold/episode_houdal_0201/`（manifest.json + 3 证据卡）; 候选目验 `artifacts/gold/episode_candidates/`（5 候选 65 帧 + R1×5 + R2 盲验×2）。
- 主候选: [3294.5,3317.0] 22.5s DAL 阵地攻被断→HOU 快攻 make（比分 13→15+9-0 RUN 双证, T0≈3304.5±1）; 反例=DAL 失败进攻子窗 [3294.5,3305.5]; 备选=NOT_RUN（top5 其余全 blocked: cand1/cand5 死球回放包、cand4 重复）→ 诚实降级 PASS_DEGRADED_BACKUP, 升级条件见卡3。
- 验收: `D:/anaconda3/python.exe tools/gold/verify_episode_manifest.py` → **PASS items=10/10, EXIT=0**（2026-10-06 03:5x 实跑, 含 video SHA 与 T0 一致/双轮盲验一致/无回放帧证据）。
- 目标: 从 `videos/NBA常规赛_独行侠vs火箭中文解说全场回放_1080P.mp4`(11750s) 选 1 个 ~20s 同 seg PnR 回合(make 或 miss 均可) + 1 个投失/防守成功反例候选 + 1 个备选; Top3 证据卡。
- 验收: `artifacts/gold/episode_<id>/manifest.json`（video SHA/t_start/t0/t_end/seg_id/证据卡路径）；两份独立 Subagent 目验一致；禁 replay 段。
- 产出目录: `artifacts/gold/episode_<id>/`

### A-2 9时点纯人工小金标包 —— status: done（2026-10-06 04:1x automation-98be3f38 第2轮; 人工回填通道就绪待段老师/用户）
- 目标: 基于 A-1 冻结回合产 9 关键时点截帧包 + `gold_template.json`（identity 可空/possession 四态/anchor_points）+ `validate_gold.py` + 一页标注指引；**禁模型预填**，人工回填列留空。
- 验收: spec §4 A-2；模板过空表校验；指引含"人工逐字段确认"红线。

### A-3 V2 几何 held-out 点集包 —— status: done（2026-10-06 04:2x automation-98be3f38 第3轮; 人工标注通道就绪）
- 目标: held-out 球场语义点/脚点模板+抽点脚本+角色分离声明（GOLD-200 属 producer 训练/验收资产，不可复用为本回合金标）。
- 验收: spec §4 A-3。

### A-4 六类撤回测试构造表 —— status: done（2026-10-06 04:5x automation-98be3f38 第4轮; 待 T3/T4/T7 Owner 启用真实断言）
- 目标: §8 六类 metamorphic（future isolation/corridor removal/geometry invalidation/identity masking/assumption perturbation/official ambiguity）各一行构造点+期望+不应+1 个负例脚本草案（future isolation 优先）。
- 验收: spec §4 A-4；落 `artifacts/gold/withdrawal_cases.md` + `tests/metamorphic/` 草案。

### A-5 陌生片×2 manifest —— status: done（2026-10-06 05:2x automation-98be3f38 第5轮; 人工确认列留白）
- 目标: 一攻一守（或 HOU/DAL 各一）两段冻结短片，SHA/时长/cut 表/eligibility 初判；人工确认列留白。
- 验收: spec §4 A-5；落 `artifacts/gold/unseen/`。

### A-6 V7 数字守门集 —— status: done（2026-10-06 05:5x automation-98be3f38 第6轮; 供 T6 Owner 接守门器）
- 目标: ≥20 条含数字字幕正负例 JSONL（错数字/无源数字/时序违规各 ≥5；正例带 claim refs 示例）。
- 验收: spec §4 A-6；落 `artifacts/gold/narration_guard/num_cases.jsonl`。

### A-7 战术 seed 扩量（可 deferred） —— status: deferred（2026-10-06 06:2x automation-98be3f38 第7轮）
- **defer 理由**: ①已有 42 帧 seed 覆盖全部 11 个关键窗口的代表性状态(ANALYSIS_② 配方逐窗落地), T4 词表/T6 模板需求已被支撑; ②架构令"与 P0 无关的横向扩张暂停"——T1 剩余阻塞=人工三包回填, 非 seed 数量; ③定向扩量优于盲扩: 等下游点名再补, 避免跑量惯性回归(SelfPrompt 使命转向初衷)。
- **重启条件**: ①T4/T6 Owner 点名词表缺口或窗口; ②用户要求; ③Hero 脚本评审发现覆盖不足。届时按原配方(≤3 Subagent/波)补 ≥60 帧并入 all_annotations.jsonl。
- 目标: 42 帧→≥60 帧新增（按 `ANALYSIS_②` §5 配方，Subagent ≤3/波），全部并入 `all_annotations.jsonl`。
- 验收: spec §4 A-7。

## 轮次日志（循环 Agent 每轮追加一行）

| 轮 | 时间 | 动作 | 结果 |
|---|---|---|---|
| 0 | 2026-10-06 03:4x | 栈创建 | A-1..A-7 todo |
| 1 | 2026-10-06 03:28-03:5x | A-1 领卡→65帧抽取→R1 目验×5(3+2波)→R2 盲验×2→3 证据卡+manifest→验收器 | **PASS 10/10, EXIT=0**; 关键发现: gate6 top5 中 cand1/cand5 为死球回放包(时钟冻结+管线球权判反), 唯一可用直播段=DAL被断→HOU快攻make |
| 2 | 2026-10-06 04:10-04:1x | A-2 领卡→9时点全分辨率帧→gold_template.json(全null+禁预填声明)→validate_gold.py(blank/filled双模式)→GOLD_GUIDE.md 一页指引 | **blank PASS 70 checks EXIT=0**, blank SHA=f8f3c23c…30664; 下一断点=A-3 |
| 3 | 2026-10-06 04:22-04:2x | A-3 领卡→extract_heldout_points.py 生成模板(5帧×10语义点槽+脚点槽, 全null)→validate_heldout.py | **blank PASS 22 checks EXIT=0**; 角色分离=benchmark 侧, GOLD-200(producer)显式排除; blank SHA=6e040238…; 下一断点=A-4 |
| 4 | 2026-10-06 04:52-04:5x | A-4 领卡→withdrawal_cases.md(六案四要素, 锚定冻结episode)→tests/metamorphic/{cases.py,test_metamorphic_draft.py,run_all.py} | run_all --list EXIT=0(6/6 NOT_RUN) + pytest 2p/1s; 全部显式 NOT_RUN 无假绿; 下一断点=A-5 |
| 5 | 2026-10-06 05:1x-05:2x | A-5 领卡→6探针帧定位(1 Subagent)→两段切镜表+稀疏帧→双验员目验→manifest冻结→校验器 | **PASS 20 checks EXIT=0**; UNSEEN_A[4960,4984]eligible+UNSEEN_B[7050,7074]degraded; 探针发现 4200=节间演播室/6400-6900=中场; 下一断点=A-6 |
| 6 | 2026-10-06 05:52-05:5x | A-6 领卡→build_num_cases.py(锚定已验证帧级事实)→validate_num_cases.py | **PASS 24 cases EXIT=0**(正8+错数字6/无源5/时序违规5); 下一断点=A-7 |

| 7 | 2026-10-06 06:0x-06:2x | A-7 领卡→评估→defer(理由+三重启条件入卡) | FINAL_ACCEPTANCE 全绿(6 done+1 deferred)【注: 本行与行8曾被并发写回覆盖, 第11轮复核补记】 |
| 8 | 2026-10-06 06:52 | 停机检查(人工三包未回填) | **标注线 FINAL_ACCEPTANCE 全绿，可删除本自动化** |
| 11 | 2026-10-06 08:22 | 第11轮复核: FINAL_ACCEPTANCE 区块完好(6 done+1 deferred), 人工三包仍未回填; 发现行7/8曾被并发覆盖→已补记 | 停机维持, 等待删除自动化 |
| 24 | 2026-10-06 14:3x | 用户「继续」授权→R4×R1 交叉核验: 三帧亲验坐实 R4 score_top cand5(3341.83)=死球回放包(时钟冻结5:22+三机位+冻结期比分8→10), cand4=与已冻结episode重复+转场帧 | 对照卡 `artifacts/gold/R4_crosscheck_card.md` 落盘(不动R4产物); 建议: 一词冻结 houdal_0201 而非 R4 二选一 |
| 25 | 2026-10-06 15:0x | 用户「继续」→①A2A补报: R4交叉核验行上 REPORT_BOARD(14:3x) ②tools/gold/finalize_gold.py 一键收尾(三包校验→SHA→台账草稿; A-5 增签名门) | 试跑 EXIT=0(A-2/A-3 正确报等回填, A-5 正确拦在等签名); 人工三包收尾成本降为一命令 |
