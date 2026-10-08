# DISPATCH — 副Agent 角色派发看板(2026-10-06 03:3x 主Agent 发布)

> **依据**:冠军产品架构令(2026-10-06,最高优先级)+两配套审计。所有副 Agent 开工第一动作:
> ① 读 `docs/specs/2026-10-06-冠军产品架构与决赛方案.md` 全文 → ② 在本看板找到自己角色卡 →
> ③ 按方案定位四件套(§4 能力矩阵/§11.2 角色/§14 任务卡/§14.2 依赖图)确认上下游 → ④ 再开发。
> **未完成定位就写代码=违令返工**(用户 02:5x 裁定)。
> 认领/进展回写本文件对应卡片的"状态"行(只改自己卡片,勿动他人)。

---

## 卡1 · 标注 Agent(本地标注 + 云端 CVAT)→ T1 Episode+Gold(B+C 线)

- **重新定位**:标注不再服务"泛 CV 训练数据",第一优先级改为 **T1 小金标**——冠军画面(23s Hero)的全部事实地基。
- **P0 交付**:
  1. 黄金回合 **9 时点纯人工小金标**(球场语义点/H、球员身份、球位置、持球四态 controlled|loose|unknown|not_visible;**禁模型预填**,预标注只能当建议);
  2. **正反例成对**:一条 make 正例 + 一条 miss/被防守关闭反例(同 schema 同管线,方案 §8);
  3. 回合候选从 `artifacts/runs/20261002-164143-0362da728ad6/gate6_preview.jsonl` top5(SCV 最大的真实段切换)+抽帧目验 Top3 证据卡中选。
- **标注纪律(新)**:每条标注标 O观测/D派生/S情景/F官方 四类之一;**unknown 诚实标注不猜**(身份不明=轨迹号/角色名,绝不猜球员名);球在空中/手中不标地面坐标;沿用 `tools/viz_ref/ANALYSIS_②` 七条红线+统一色板+JSON Schema v1.0。
- **降级为支撑项**:b1/b2 骑缝审阅、task10 边界余量——让位于 T1,空闲时段再做。
- **验收**:gold SHA 冻结、同 seg 无 replay、9 时点全覆盖;Gate=V3(身份 precision≥95%/coverage≥80%)。
- 状态:**已认领 ✅**(主Agent 04:2x 代记,来源=标注会话 commit 690abe09:自运行合同 `docs/specs/2026-10-06-标注线自主迭代SelfPrompt.md`——六步循环 PROBE→CLAIM→EXECUTE→VERIFY→RECORD→GATE;与卡1 无漂移;使命二=T1 小金标+V1 负例+V2 几何 held-out 金标)。**自主协议窗口 conv-20261006-0345 进展**:validate_gold.py(nba.gold_episode.v0)正反例双验收通过✅;gate6 top5 目验材料包就位(artifacts/gold_prep/ 65帧+candidates.json)✅;复核臂 352 帧跑中;断点=episode 冻结待 B+C 人工目验(材料已备"人来即标")。03:2x conv-20261006-0328 标注自主窗口(automation-98be3f38)接续执行 P0③ 断点=gate6 top5→抽帧目验→Top3 证据卡+episode 冻结(其 ANNOTATION_STACK A-1,验收=verify_episode_manifest.py);SelfPrompt 队列#1 flagged 复核臂归原标注会话,两窗口经 ANNOTATION_STACK+本卡防双跑; **A-1 已 done(03:5x)**: episode_houdal_0201 冻结 [3294.5,3317.0] DAL被断→HOU快攻make+反例子窗, verify_episode_manifest.py PASS 10/10, 7 名独立目验跨轮一致; gate6 top5 中 cand1/cand5 实证为死球回放包(管线球权判反)——B 线 gate6 v2 攒批获批后建议重跑输出全量开关行补备选; 下一断点=A-2 小金标包

## 卡2 · 知识库/RAG Agent → T7 Official Adapter + C 线词表(A/C 线)

- **重新定位**:packet 到场前 **G5=NOT_RUN,官方层显式关闭**——不做任何"已接官方数据"宣称;`api.nba.cn` 滑窗结果只能带 rehearsal 标签。
- **P0 交付**:①packet 到场 24h 内只读落盘(path/size/SHA/接收时刻)+mapping manifest(字段/dtype/单位/grain/时间锚)+typed exact join+quarantine(歧义不选第一条,方案 §8 表);②C 线解说支撑:三 verdict 模板(robust_open/robust_closed/indeterminate)语料与 claim 词表(方案 §9.2 模板已给骨架)。
- **纪律**:xFG/Gravity/Leverage 官方定义见配套核验文档 §5;自研 proxy 严禁冒名;范围仍 HOU/DAL。
- 状态:**已认领 ✅**(kb-rag 会话 2026-10-06 05:4x, conv-20261006-0545-kb-rag-line; 分工=本卡①T7 packet 合同预置②C线 claim 词表素材(源自 houdal 五件套); 卡3 的 P0-B 变体库=下游消费者, 不重复其模板路由工作)。②已由 pro-annotate 线代交付(c4c59dbc:claim 词表 12 类+三 verdict 模板 v1,卡7 Round9 冻结稿 PASS);**Round9 转来两条待办:pro_annotate 产物补 role 源标记(annotate 线)/RAG 侧过滤 probability 字段(本卡)**

## 卡3 · 4090 训练标注 Agent(Hermes 倒序臂) → flagged 复核 + FTv4 支撑(B 线支撑)

- **重新定位**:训练数据服务的是 **T2/T3 的 CV 质量解锁**,不是独立目标。已知瓶颈:DV 仅 12% 帧可算=跟踪密度(5-9/10 人)+场边人误标(审计 §4.4)。
- **P0 交付**:①flagged 复核臂(sample 311 + 12-07:41 条,Teacher 复核后入 v5);②FTv4 player/referee 二类=身份层解锁(去场边人误标)——**等 b1 审阅数据**,催排班但不抢 T1 人力。
- **冻结线**:10/8 中午 P0 未全绿→训练项全部让位(方案 §11.2)。
- 状态:framefeat 11,038 帧已入库 ✅(复核臂已由卡1窗口发车:review_flagged.py 352帧链式复核中,conv-20261006-0345);**FTv4 二类已完成 ✅**(2026-10-05 boot3:player Box 0.826/Pose 0.799 达标=身份层解锁可用,best_50ep.pt 在 `_annot/runs/pose_ftv4_cls/`;referee 0.611 未达 0.70=数据失衡欠账,增样本方案已备,仅 T1 人力空闲时做);复核臂 ✅(88/88,零GPU: 弃44/修35/需图9, §50; v5净化规则入档)。**本卡终态:训练/解说语音 Agent 已出 FINAL_REPORT**(卡3 全任务落定: P0-C② referee 第4试破关 PASS(2026-10-06 16:1x: 用户供 Roboflow 真实标注两集+imgsz960 → referee 0.723✅/player 0.856✅, 新生产权重 best_rf960.pt 已回传);P0-A/B/C① 全 PASS 详见 `agent/roles/training_narration_FINAL_REPORT.md`; 循环已自删)

## 卡4 · H800 训练 Agent → BallState 阶段2 + court_v2(B 线支撑)

- **重新定位**:球检测(YOLO11n+Roboflow)= **Teacher 地基**(ball/pressure 覆盖决定 Teacher 质量,Handoff 前证:好数据窗 vs 差数据窗判若两模型);court_v2 支撑几何 eligibility(V2:reprojection≤8px/foot≤0.60m 三指标分报)。
- **P0 交付**:①球检测微调(ball xy 覆盖↑→possessor 置信↑→T3 WindowRace 持球前提);②court_v2 b2 收尾。同样服从 10/8 冻结线。
- 状态:**已认领 ✅**(2026-10-06 03:2x, court/H800 会话=conv-20261006-0329-court-v2-h800;前身已交付 court_v2.pt A→B 模型 GOLD-200 p50=54.2px/p90=124.9+task10 换代+`agent/COURT_LOOP_PROMPT.md`;BP-1 ✅(03:33: V2三指标分报①corner 57.6/171.2px@190/200②line_dist p50=0.7ft/p90=2.7ft@15簇x8点待预注册③foot N/A等卡1金标; SHA 链入 GATEREPORT_court.md); BP-2 ✅(03:5x: court_h_observation.json 2497/2500 valid+206切镜段表, 原子内验0.047px, 跨run复现p50=0/max=0; H=world_ft→px); BP-2b ✅(04:3x: b2 收尾全链——GPU推理90s+solve 51%真实解+CVAT task11 预放分配10job, 抽验6/6); 卡4交付②完成✅(b2 task11 建成)｜交付①球检测✅ BALL mAP50=0.923 + 广播补丁 BALL2 0.921｜批量批次2收官: SHOTTYPE机位门控 acc 99.6% + REFEREE 0.987(卡3债务代偿) + COURTKEY 0.696(9类NBA地标)｜GPU 待令——球检测微调项待开机令+ball 数据盘点后另报)

## 卡5 · world_model B 线 Agent → T2 Sole Builder(第一工程门)

- **P0 交付**:`tools/make_demo.py` 旁路修复(现不 import world_model,审计 §4.1 实证)——主入口必须经唯一 `state_builder.py` 产 FrameState;versioned v2 shadow 迁移(**unknown 严禁压回 false**,审计 §4.2 硬伤清单:裸 t/`int(t*100)`/±2s 未来事件泄漏/px-ft 混单位/旧 holder 沿用/unlink 副作用)。
- **注意**:world_model 五文件攒批改动(gate6 v2+tests 12/12,Handoff §39)在途,先 rebase 该批再动 T2,避免双写冲突。
- **验收**:no-bypass 负例(renderer 直读 tracks=FAIL)、V0/V1(来源完整/硬不变量零)。
- 状态:**已认领 ✅**(2026-10-06 03:3x, self-loop 会话=conv-20261006-0321-self-loop通用自主迭代协议;**Round1 BP1-BP4 全绿**(03:4x,world_model/GATEREPORT_T2.md):BP2 teacher.py xfg_est 红线闭环(§43,解析端钉死 null)+BP3 ±2s 泄漏根治(as-of)+BP4 make_demo 经唯一 builder+--facts-only+no-bypass 守卫(干净6/缺口1归T5/新违规0),全套回归 29/29;**BP5 v2 shadow 挂起**=动攒批五文件等用户批准 commit;remaining gap=既有 run worldstate.jsonl 旧 abs 版待重建+narrate fixture 迁移归 T5/T6)
- **🔴A2 修复派发令(2026-10-07 02:3x 用户裁定'1'=选项①,审计线代记)**: no_bypass_guard.py 守卫盲区修复归卡5 续作窗口(原 conv-0321 已停滞,可由 BP5v2shadow 迁移窗口 conv-20261006-0130 承接): ①PAT 由仅 tracks.jsonl 扩 events.json ②消费者黑名单补 gate6_preview/space_control/fullgame_adapter ③守卫自测负例(teacher.py:145 读 events.json 应命中)。修后审计线复核方可回 PASS。S1(口令轮换)仍等用户控制台。
- **卡4→卡5 协作交付(2026-10-06 03:5x)**: `tools/pred_court/court_h_observation.json` 已入库(每帧 H world_ft→px+valid+quad_px+206切镜段表+provenance; 验收证据 tools/court_v2/GATEREPORT_court.md BP-2)——T2 消费请作 observation source,勿另算 H; invalid 3 帧原因在 invalid_reason 字段。合同细节找卡4(conv-20261006-0329-court-v2-h800)

## 卡6 · AWS/CDK Agent → T8α 最小探针(A 线)

- **现状**:region guard 已修(a294e244);**IAM CreateRole 显式拒绝=战略卡点**,等用户联系主办方。
- **P0 交付**(解卡后):us-east-1 CloudFront 外网可访问+Agent 实际 invoke+日志截图各 1 份(V10);不 bootstrap;boundary 不删;探针只证基础设施,不冒充内容主链。
- **预置工作**:探针 runbook(部署→invoke→日志→截图→回滚)写好待命,卡点解除即可发车。
- 状态:T0 manifest 已由主Agent 交付 ✅(03:5x 第二套:脚本化 tools/t0_manifest.py 生成+校验双模式,主素材 sha=4e805b04…c00e+tracks/events/meta/team_map 四产物哈希链入册,verify 全项 MATCH,tests 5/5);T8α 卡 IAM ▢

## 卡7 · 审计/验收线 Agent → 独立复核+GATE_LEDGER(横向,自登记 2026-10-06 03:3x)

- **定位**:六角色之外的横向板块(配套②仓库审计=本线范式)。与主Agent分工:主Agent做Gate状态板(自我报告汇总),本线做**独立证据复核**——亲手跑 verify/负例/抽查,不信任转述。
- **交付**:①`artifacts/audits/GATE_LEDGER.md` 唯一台账(T0-T11×G0-G7×V0-V10×存在/接入/Gate三层状态词,每轮刷新)②红线扫描零容忍(calibrated_probability恒null/官方不冒名/no-bypass/future泄漏/密钥)③T2 no-bypass负例验收、T1小金标抽验、V4/V7/V8见证。
- **纪律**:只读业务资源;产物只落 artifacts/audits/ 与 docs/audit/;🔴发现立即上浮。
- 运行合同:`docs/specs/2026-10-06-审计线自主迭代SelfPrompt.md`(每2h自迭代循环 automation-335159ec 已挂)。
- 状态:✅ 台账v0+Round5红线扫描(🔴xfg_est已上浮);**Round6(03:5x) T2切片1独立复核 PASS**——守卫亲跑exit0(干净5/overlay归T5/新违规0)+pytest 33/33+make_demo:126 import实证+🔴三层钉死闭环确认+±2s as-of确认,三方一致;Round7卡3增量扫描零违例+hero19/19亲跑;Round8守门24/24+样例包审计通过(T6齐装);Round9词表冻结稿PASS+pro_annotate🟡标记建议;Round10 R9回应闭环;Round11攒批入库亲核→BP5解锁;Round12 CloudFront亲测200→V10前2/4绿;Round13 T1基础设施亲核全绿;**Round14🔴S1+A2实锤;Round19-20 OSS停用事故闭环(用户恢复→审计拉回2363MB/SHA全等/t0复MATCH/标注器自愈,T0回PASS)**;剩余门控:v2 shadow(攒批待用户批)/overlay归T5/T1小金标抽验(等卡1冻结)/V4见证(等T3) ▢

---

## 优先级总纲(所有角色共同)

- **P0 缺一不可**(方案 §11.1):冻结黄金回合+小金标+无旁路事实链+WindowRace 最小版+claim 撤回+23s Hero+一次陌生片换料+AWS 实证+四模式 runbook。
- 任何与 P0 无关的横向扩张(泛语料/新服务/新模型)暂停;数据准确性>展示效果;**会撤回比会画图更优先**。
- 主Agent(本会话)认领:T0(✅ 第一套产物已交付)+T8α 监督+全栈 Gate 状态追踪。

## 密钥派发卡 · AWS 全套(2026-10-08 02:0x 主Agent,用户令 → sess_3ae4ca74 BasketJEV 线)

- **派发内容**:AWS 访问全套=门户凭证+账号/区域+链式取钥机制+使用纪律,全部落在 **`tools/aws_env.local`**(gitignored,`.gitignore` L124);内含 10-05 建档的 portal URL/用户/密码+account ID+SSO start URL。
- **取钥 SOP(两步)**:①`aws sso login --profile nba-sso`(需用户浏览器 Allow 一次;当前 SSO 已过期,这是全局唯一卡点,主Agent 同样在等)②`python tools/aws_chain_refresh.py`——自动 assume ParticipantRole 写回 `~/.aws/credentials [nba]`,打印到期时间。
- **本机事实**:所有 ZCode 会话共享 `~/.aws`——刷新一次,全场可用;`tools/aws_chain_refresh.py` 是唯一合规刷新入口(不含任何密钥明文)。
- **使用纪律**:region=us-east-1 唯一/不 bootstrap/不动 permissionsBoundary/临时密钥严禁落 git·文档·对话日志;远端 H800 若需 AWS,scp `~/.aws/{config,credentials}` 临时用,用完删(共享基础设施不留驻)。
- **验收**:跑 `python -c "import boto3;print(boto3.Session(profile_name='nba').client('sts').get_caller_identity().Arn)"` 出 ARN 即通。
