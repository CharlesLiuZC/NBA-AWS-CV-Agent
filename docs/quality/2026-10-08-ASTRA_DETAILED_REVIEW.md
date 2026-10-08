# 2026-10-08 Astra 逐模块质量审查与冻结修复合同

审查对象：`D:/NBA-AWS/NBA-AWS-CV-Agent`。HEAD：`5d4e53a4ec85b0b9f1b77c00b0cb4b3bd34c1f05`；存在大量未提交工作，HEAD 不是工作树内容的充分标识。本报告依据审查时源码与既有完整质量报告，保留发现时行号；并发修复后行号可能移动，按函数名定位。审查者仅新增本文件，没有修改业务源码、部署、调用真实 AWS、生成 gold 或运行全套质量门。

以下是可执行审查，不是“全仓已经达到 80 分”的证明。**本次检查发现了错误事实、发布绕过、生产接口断链和产品验收空白；优先修这些缺陷，比单纯增加测试数量重要。** 既有整体架构可保留：唯一 State writer → WindowRace → ClaimGraph → VisualSpec/CommentaryPlan → immutable RunBundle → 条件 current pointer。无需赛前引入新框架或迁移部署拓扑。

## 1. 证据与结论边界

主要证据为 `artifacts/quality/qa-final-rush-20261008.json`，生成时间 `2026-10-08T10:55:33.112208Z`。其 metrics 子报告工作树摘要为 `d3b6cadbeae649252deff8ea99f7e32be9a44287085707326b4e63426cff40f5`。并发修改后的统一验收由主 Agent 另行补充，不能把旧报告当作新源码报告。

| 维度 | 完整运行的基线事实 | 不能据此声称 |
|---|---|---|
| 全部测试 | 254 tests，245 passed，9 skipped，0 failures/errors；tests=DEGRADED | 254 全通过、真实素材闭环已通过 |
| 全仓 Python 覆盖 | 363 非测试文件；6266/29521 statements=21.2256%；1616/9604 branches=16.8263%；combined=20.1457% | combined 是行覆盖率、全仓质量 80 分 |
| 复杂度 | 77 条原始违规，policy 上限 20；quality 工具自身已无违规、最大 18 | 业务复杂度已经解决 |
| Mutation | 2 targets、10/10 killed，声明的小范围切片 | 全仓变异通过、所有高风险逻辑已被有效断言 |
| 规格 | 3 specifications、13 scenarios、43 bound steps | 比赛全部需求已绑定 |
| Browser | 12/12，但对象是 architecture.html 质量查看器 | 产品页面上传、播放、撤回、聊天已通过 |
| 发布证据 | synthetic fixture provenance 3/3；真实 AWS tactical Gateway=NOT_RUN | 人工 gold、CloudFront/AgentCore 运行证明 |
| 总结论 | status=FAIL，release_eligible=false | 可以冻结为质量 PASS |

9 个 skip 分别涉及：M2–M6 尚未绑定的 metamorphic cases；真实 ClaimGraph replay；真实 commentary replay；gold RunBundle assemble；冻结 WorldState v2/v1 对照；真实 WindowRace episode；gold WindowRace schema；WorldState 产物；Graph edges 产物。缺材料必须保留其含义，不能用合成 fixture 改称真实验证。

本报告标签：**已证实**表示直接源码逻辑或离线反例成立；**风险**表示触发条件或线上接线尚未验证；**未验收**表示无对应执行证据。P0 是错误事实/主链阻断/发布完整性问题，P1 是冻结前应处理的合同与回归风险，P2 为应延后的拓展与重构。

## 2. 已证实的紧急问题

### A01 — 缺失持球证据仍生成可见观察，P0

位置：`claims/claim_graph.py:189` `_possessor_claim()`、`:293` `claims_from_envelope()`，尤其 `:306` 无条件构建 possessor，`:200` 生成话术且 `:201` 设置 show。

已用纯离线反例证实：给出 `verdict=insufficient`、`missing_reasons=[possessor_missing]`、无 holder、无 evidence_refs，结果同时包含 **show: “None 在 T0=0 持球(观察)”** 与 hide 的缺失记录。缺失记录没有撤销错误观察。低置信持球也可能被同一路径升级，具体条件须锁定测试。

后果：unknown 变成确定事实，下游视觉和解说即使遵守 display_policy 仍会显示错误内容。最小修法：持球观察必须有对应身份与有效的持球证据；缺失/低置信仅生成隐藏 unknown 或明确不可用，不生成可显示持球观察。不修改 WorldState writer 权属，不让 renderer 自己猜测。验收：缺 holder、低置信、无 frame、unsupported action、合法观察五类，断言显示/字幕/音频全部一致撤回；同输入 deterministic。

### A02 — 帧身份混合与关键点越界，P0

位置：`world_model/state_builder.py:34` `hip_mid()`、`:111` 读帧、`:128` 速度；`pipeline_entry.py:31`。

已证实：`len(k)>=12` 后读取 `k[12]`，恰好 12 个关键点且前置条件成立必 IndexError。帧聚合只以 t 为键，跨 seg 同 t 的 players 被合并，metadata 仅保留第一条；即使输出 v2，也可能给混合实体贴上一个 StateRef。速度查找还只按 `round(t-0.12,2)`，没有显式 segment 隔离。

最小修法：关键点读取集中到有长度、形状、有限数检查的小函数；以 segment 与源帧身份隔离，或对有冲突的旧输入 fail closed；不得默默生成第二种 WorldState。v1 兼容不能成为跨 segment 融合的理由。验收：0/11/12/13/17 点、同 t 不同 seg、重复同实体、不同帧间隔、segment 边界、坐标 x=0 且 y 非零、无 run_id；需明确哪些返回 unknown，哪些拒绝输入。

### A03 — WindowRace 丢失已存在的 StateRef，P0

位置：`counterfactual/window_race.py:339` `build_request()`，`:368`–`:375` 手工重建 as_of。

已证实：将 frame_id 当 source_frame_index，run_id 使用调用参数，seg_id/pts/builder_version 一律 null，未优先沿用 v2 帧已有 state_ref。后果：证据可算对数值却绑定错身份，跨 run/seg 查询和回放不能获得完整保证。

最小修法：v2 原样复制并验证 StateRef；调用参数和源 run 冲突立即拒绝。legacy 输入保留明确 legacy/unknown，不能把人为 `int(t*100)` 冒充真实 frame index。验收：v2全字段透传、跨run拒绝、跨seg隔离、legacy缺失降级、输入不被修改。

### A04 — 发布校验与条件写并非同一个保护，P0

位置：`publish/pointer.py:63` `put_pointer()`、`:138` `_resolve_fields()`；`publish/assemble.py:60` `claim_gate()`、`:161` `put_immutable()`。

已证实：pointer公开写原语允许两个条件都不提供，形成裸 put；CLI读 release 时只提字段，不要求 claim_gate PASS 或核对对象实际摘要。assemble 的 gate 比较声明的 sha 与传入 tuple 的 sha，未在该函数内重新证明 bytes↔sha；只检查部分跨产物引用，未检查 commentary 自身 validate_result、所有 line/layer 的显示授权。`force=True` 可绕过 immutable条件。

最小修法：唯一发布边界强制恰好一个合法CAS条件；一个小的 release验证函数检查schema、身份、prefix、必需对象、bytes摘要、跨产物引用与gate，再允许切pointer。保留已有S3原子条件写，不引入新存储。正常重试同bytes视为幂等成功、不同bytes冲突；生产不可通过force覆盖已有revision。验收：裸写/双条件、错误sha、缺对象、跨run、FAIL commentary、withdrawn/hide泄漏、412/409/403、重复同bytes/异bytes、首建/竞争更新。此前空对象/空claims的空集通过也必须有明确合同。

### A05 — Agent API验证身份后丢弃上下文，P0

位置：`aws/api-lambdas/chat.py:86` handler，`:140` payload；`agent/commentator/runtime/http_server.py:52` `_invocation_context()`。

已证实：API读取并检查run/revision/manifest，却调用runtime时只发送 `{prompt}`。runtime已实现的证据上下文收不到，响应外层标注run不证明模型按该run回答。另 `chat.py:103` 只有manifest存在且pointer不可读才阻断，run/revision-only且pointer不可读可继续（`:168`返回无mismatch）。父Agent离线证据：`artifacts/quality/aws-chain-baseline-20261008.json`。

最小修法：构建一次经过验证的versioned context并传入runtime，session也绑定；API/runtime明确是否允许仅run级聊天与frame级战术查询，不能直接转发一半字段然后让runtime拒绝。工具读取该run/revision，响应保留证据来源；任一声明身份不能核验时NOT_AVAILABLE/4xx，不能绕回全局bus。测试：捕获实际invoke payload，验证run/revision/time/frame/session；pointer缺失/不符、JSON非object、Agent超时、runtime错误、有上下文/无上下文都测。真实AWS另验收。

### A06 — finalize写浮点到DynamoDB可使成片任务失败，P0

位置：`aws/api-lambdas/finalize.py:228` JSON解析与`:242`写events。

已证实：json.loads得到float，随后直接放进DynamoDB resource update_item的events；本地调用真实boto3 `TypeSerializer().serialize([{'t':1.25}])` 返回 `TypeError: Float types are not supported. Use Decimal types instead.` 不需要云账号即可证明编码边界错误。媒体copy已完成后才到此步骤，失败可能造成S3已转正、job FAILED的分裂状态。

最小修法：事件留S3，DDB只存小摘要/索引；若兼容现有events镜像则集中递归转Decimal，并处理status API JSON序列化回路。测试包含小数时间、嵌套小数、空events、非法数、部分写入后重试。不要仅mock update_item“被调用”，应走TypeSerializer。额外风险：DDB item 400KB限制，整段events进表应有明确上限。

### A07 — worker事件合同与字幕转义不稳，P0

位置：`aws/pipeline-worker/worker.py:55` events_from_doc、`:147`字幕循环、`:153`drawtext、`:69`resolve_run_events_key。

已证实源码条件：`float(ev.get('t',0))` 不支持已有源数据的 `[start,end]` 时间；label直接嵌入FFmpeg filter字符串，正常文本中的引号、冒号、反斜线可破坏filter语法。这里不是shell执行注入（使用argv），是FFmpeg过滤器语言的转义问题。`MODE=full`只有文字声明，当前main没有相应分支，不能称完整本地结果搬运路径已实现。

最小修法：在worker边界统一验证event shape/time/duration；优先UTF-8字幕文件或经过测试的FFmpeg转义函数。事件只来自声明revision和manifest中的具体key，不能靠文件名含events猜出正确产物。验收：标量/区间t、引号/冒号/百分号/中文、NaN、负duration、缺events、FFmpeg非零退出、callback失败。保持Fargate CPU-only，不把CV塞回worker。

### A08 — 产品浏览器门此前未覆盖真正产品，P0

位置：`aws/web/index.html:175` loadRunBundle、`:217`隐藏claim抽屉、`:208`包络表、`:244`timeline、`:258`上传；基线 `:156` api。

父Agent已用真实Playwright及明确标识的synthetic route复现：release缺对象hash/schema仍显示已发布；展开details后hide/withdrawn原话术裸显示；无claim绑定的envelope显示；HTTP500被当success；t数组导致TypeError。证据：`artifacts/quality/product-page-baseline-20261008.json`、`product-page-drawer-baseline-20261008.json`。第一份hide=false是抽屉未展开，后一份已纠正为true，不能选择性引用。

此外源码多处innerHTML直接拼接artifact/API字符串，存在注入风险；上传PUT未检查HTTP状态即宣布已上传；无新events时旧timeline残留的状态隔离也必须测试。最小修法：页面渲染只接受已验证release中的实际对象bytes/hash；active/display可见claim与envelope绑定；禁显抽屉仅显示审计ID与原因，不能泄露禁显话术；不可信文本用textContent；统一HTTP错误、明确清空旧job数据。

验收不是修改静态快照：真实浏览器执行上传403、API500、损坏JSON/hash、跨run/revision、withdrawn/hide、无claim envelope、时间数组、同页切run、移动端与Agent不可达；所有网络route均明确synthetic，不能转记云proof。主Agent最新交接称产品已修、17/17 passed；本审查未重跑，最终统一QA由主Agent补证。

## 3. 15个模块逐环节审查矩阵

下表覆盖主链与周边，未深读的领域明确列为验收风险，不凭目录宣称发现算法bug。每项最小修法均保持当前架构。

| 模块/环节 | 证据与问题 | 后果与优先级 | 最小修法与必要测试 | 责任/接口 |
|---|---|---|---|---|
| 1 输入manifest/submit | `aws/api-lambdas/contracts.py:77`允许hash缺失；submit将expected和权威input摘要区分是正确设计，但worker `:176`仅搬运INPUT_SHA256，未实算下载bytes摘要 | 风险：metadata关联不等于输入内容验证；P0集成验收、P1补边界 | producer处校验实际bytes，配置canonical hash；测试错input_sha、重复事件、先submit后upload、事件乱序、空body及非object | AWS owner；RunManifest固定run/input/config/code身份 |
| 2 CV/感知输入 | `state_builder.py:104`消费events；`no_bypass_guard.py:40`仍登记overlay/teacher旁路；真实WorldState/Graph tests skipped | 未验收：换比赛、镜头切换、误跟踪、持球/OCR准确率；P0真实彩排 | 不用synthetic替代人工gold；锁定小而真实的跨镜头片段，记录unknown、误报与时间偏差；模型训练不在赛前重构 | 感知owner输出版本化观测；不得由renderer造事实 |
| 3 WorldState唯一writer | A02；`state_builder.py:23`sys.path与顶层schema导入，`pipeline_entry.py:25`宽ImportError fallback可能掩盖内部依赖问题 | 已证实越界/融合；import双身份为风险；P0/P1 | 小函数normalize_points/group_frames/build_players/select_events，writer和公共build签名不变；negative asof/非有限时间显式拒绝 | 核心Sol独占writer与测试 |
| 4 StateRef/schema | A03；`pipeline_entry.py:33`仍默认v1，显式路径run缺省unknown | 风险：生产消费预期v2但调用者默认v1；P0接线验收 | 生产入口显式选v2并带run；legacy保持声明；整链追踪run/seg/frame/time/builder，拒绝跨身份混用 | schema和producer共同定义；消费者不能重建身份 |
| 5 空间场/graph/player | 质量报告`graph_builder.main`复杂度21、`event_detector.main`22；相关真实产物sanity skipped | 风险：已计算不代表物理单位、有限性、球员ID正确；P1 | Gaussian/pressure函数用已标单位输入；空队、重复ID、极端速度、边界位置、镜像/旋转不变性；不新增重模型 | 空间owner读FrameState，输出derived证据不写observed |
| 6 WindowRace反事实 | A03；`:193`frame_at_or_before容忍1e-9未来，而prefix严格<=；`:643`env digest不含run/seg；只有pixel spec `:83` | 已证实时间合同不一致、身份hash作用域不足；P1。m几何扩展是P2风险，当前unit mismatch会提前拒绝，不能误称现有m混算线上bug | strict as-of一致；校验grid_n/corridor_points/有限值/guard；明确content ID vs occurrence ID；阈值±epsilon、joint scenario、无defender、未来隔离、重复run测试 | 核心Sol；保留compute_envelope(request,config) |
| 7 ClaimGraph生成/撤回 | A01；`:193/:208`观察ID仅frame，`:223`unknown同frame同category可重复；`:397`graph固定state PASS；`:703`_checks_for复杂度120 | 已证实缺输入也生成PASS图、ID没有全局身份；静默字典覆盖风险；P0/P1 | 生成后validate_graph：唯一ID、依赖存在/闭包、证据类型、合法status；撤回按依赖闭包传播并保持幂等；多candidate同frame、跨seg同frame、重复reason测试 | 核心Sol；下游只读claim_id/status/display/evidence |
| 8 VisualSpec/战术板适配 | `tools/tactical_board/worldstate_adapter.py:784`复杂度41；`agent/commentator/rendering/svg.py:939`38；tactical tool `_valid_identity`已有run/revision/frame/seg校验 | 已有边界应保留；风险：复杂转换中geometry缺失、禁显claim漏出、渲染数值崩溃；P1 | 分离validate scene、geometry projection、SVG emission；不把推理放renderer；恶意文本escape、NaN、越界、隐藏图层、跨frame、空数据测试 | 视觉owner读已审scene；返回SVG字符串 |
| 9 Narration计划 | `commentary_plan.py:247`build复杂度39、`:413`validate53；`:310`固定DUTIES与occurrence求交可能产生start>=end，已有validate检测；`:475`scenario仅检查qualification非空 | 风险：任意非空限定可混过语义，build返回FAIL plan仍可能被publish消费；P0在发布处阻断、P1精简validator | 源hash/重复claim-ID先验；validate返回结构化problems，发布必须检查；时间无交集drop并记原因；限定需引用assumption；改text/数字/限定/occurrence/撤回负例 | narration owner；CommentaryPlan不得增加新事实 |
| 10 Agent与检索 | A05；`agent.py:35`仅解析JSON数组，`:71`直接返模型输出无逐事件schema/time校验；runtime `:46-49`直接返回模型文本；`tools/_bus.py:15`全局settings路径、`:9`仅按path缓存 | 已证实缺确定性输出门；风险：跨run旧bus/原始模型结论穿过prompt约束；P0用于比赛事实时阻断，P1修复 | 工具绑定不可变run/revision，禁用生产全局bus fallback；模型输出验证claim引用/时间/数字，失败NOT_AVAILABLE；prompt不能替代validator。测试乱序t、增删条目、假数字、跨session/run | AWS/Agent owner；runtime transport和工具domain分层 |
| 11 音频/字幕 | `agent/commentator/voice/bridge.py:27/:30`VoiceBridge为NotImplementedError，MockBridge仅打印；optional Polly `service_adapter.py:58`截text[:3000] | 已证实Nova桥不是完成产品；风险：音频截断仍沿用完整字幕时长；P1既有音轨验证，P2 Nova接线 | 只用已批准计划生成字幕/音频；失败回字幕；测音频dur、起止同步、无音轨、撤回后无遗留音频。不得把MockBridge计入AWS证明 | 音频owner；失败不得阻塞基线 |
| 12 immutable发布 | A04；assemble `:32-43`硬编码旧episode来源与prefix，修改run参数不自动切输入 | 已证实工具仍带演示默认；风险：新run标签包装旧episode；P0 | 显式source bundle路径/身份核验，禁止默认旧素材进入生产；同bytes幂等重试、部分上传、冲突、对象缺失测试 | 发布Sol独占publish；只接已验证RunBundle |
| 13 AWS编排/worker/finalize | A06/A07；finalize `:151`接受release中的run/prefix覆盖请求，`:185-191`状态写失败仅日志；worker/list revisions字典序且未分页 | 已证实浮点错误与可变状态；风险：跨run release、DONE但pointer未切且status写失败、取错revision；P0/P1 | 显式revision和manifest、同run校验；DDB只镜像，区分rendered/published；错误可观察并可重试；生产真实SFN→ECS→finalize→S3→CF一次完整一次降级 | AWS owner；不重写CDK三栈，不增加服务 |
| 14 产品web | A08，基线产品场景8红1绿，修复交接17/17 | 已证实用户流故障而质量viewer仍绿；P0 | 产品测试独立命名并接入runner；hash核实后显示；清理切run的UI状态；真实CF端点另彩排 | 主Agent暂持有aws/web/index.html；勿并发编辑 |
| 15 quality/KB/basketjev/脚本 | 质量工具已有改善；`metrics.py:34`inventory只取py/js/ts等，不含HTML；`:116`JS只node --check，不检查inline脚本/TS类型；`no_bypass_guard.py:26`固定名单+regex，缺文件算ok；build_kg复杂度102、sportvu.parse_game_json47、blender.validate_scene149 | 已证实静态门范围限制；KB/训练/Blender更多行为未审，不等于已发现算法错误。P1门补范围、P2大重构 | HTML提取/浏览器门、独立schema/无网CPU测试；动态import/subprocess列限制；first-party分母不缩减；训练split泄漏/数据canonicalization、KB来源与时间、Blender可重放单独报告 | Luna盘点、Sol单模块，主Agent统一验收 |

## 4. 复杂度怎样降低而不扩大架构

复杂度目标仍为函数≤20，不降低policy，不把第一方移到排除目录。先修缺陷并写能击中反例的合同测试，再拆函数，避免先重构再追行为变化。

| 热点 | 基线复杂度 | 最小拆分边界 | 防止“拆散但更难懂”的约束 |
|---|---:|---|---|
| state_builder.build | 53 | 输入规范化、帧分组、players、as-of events、序列化 | 一个writer；传结构化frame，不传十几个并行参数；IO留外层 |
| WindowRace.build_request | 40 | 定位帧/StateRef、持球、几何、目标、防守、缺失归约 | 一个request合同；各阶段返回明确missing reason，不捕获所有异常后假成功 |
| WindowRace.compute_envelope | 36 | validated scenario输入、joint采样、单scenario margins、verdict reduction | 保留joint correlation；不得改成彼此独立min/max拼假包络 |
| ClaimGraph._checks_for | 120 | 六类ablation专属检查函数+共享report builder | 注册表只分发；未知ablation失败；检查逻辑不能复用被测计算代替oracle |
| commentary.build_plan / validate_plan | 39 / 53 | duty selection、line build；identity/wording/numbers/time/display validators | validator独立复核；build不能自报PASS绕过验证 |
| SVG.render_svg | 38 | scene validation、projection、escaped emission | renderer只表现输入，不新增篮球结论 |
| AWS chat.handler | 22 | parse request、verify bundle identity、runtime payload、decode response | 每一步错误分类明确，不把不可用包装成已验证回答 |
| Blender validate_scene | 149 | 按场景对象/材质/摄像机/尺寸规则分组 | 非比赛主链先延后；保留现有行为证据，不能为了数字赛前重写 |

拆分的验收同时包括：公共签名不漂移；原负例仍失败；新定向测试通过；没有循环依赖；业务hash仅在有意合同升级时变化并记录版本；关键mutation没有新增survivor。函数变短本身不证明质量提升。

## 5. 当前质量门的重大盲区与修正

1. **Python覆盖不是全语言产品覆盖。** inline HTML脚本不在metrics inventory中，architecture browser门也未打开产品页。加入独立产品QA阶段，原门继续保留；不能重命名旧12项让它看似覆盖新范围。
2. **九个skip仍阻断真实链路结论。** synthetic fixture只证明合同行为；要有带source SHA和版本的真实小片段及人工角色标记。无法取得时NOT_RUN。
3. **两target的mutation不能证明全链。** 增补持球unknown、StateRef、撤回闭包、pointer前置条件、hash错误、HTTP失败等最小切片；无效变异/timeout/import failure不是KILLED。
4. **coverage可达80与无致命错误不等价。** 一个漏测失败分支即可导致发布错误事实。关键模块行/分支≥80只是本轮定向目标，必须同时覆盖上述反例。
5. **no-bypass不是绝对证明。** 固定消费者名单漏新文件、字符串拼接和动态IO；known gaps只warn。新增consumer合同必须进自动inventory/依赖测试，真实调用链仍需验证。
6. **云回执范围有限。** release evidence目前NOT_RUN；即使未来CloudWatch receipt PASS，也没有部署code_sha的核验，不能证明本地改动已部署。需镜像digest/code SHA、同run ARN/log/output SHA的真实对应。
7. **本地声明不证明内容正确。** release与pointer相同自报hash字符串不证明对象bytes；synthetic来源声明不等于人工gold；CloudWatch日志相关性不代替业务输出检查。
8. **源码并发变化使报告迅速过期。** 在所有owner交付后锁定工作树inventory hash再跑统一QA；旧指标只做baseline，不拼接多个版本的通过结果。
9. **可靠性门未覆盖长任务资源边界。** 超时、重试幂等、400KB DDB限制、S3 list分页、FFmpeg进程、长视频内存和Agent超时属于专项合同/彩排，静态PASS覆盖不到。

## 6. “80分”的可量化定义建议

目前仓库没有经确认的统一80分rubric。不能私自把覆盖率、测试通过率、复杂度和AWS服务数量相加给出80；也不能把某四个文件覆盖≥80%叫“全仓80分”。建议先使用可审计看板，**暂不加总评分**：

| 维度 | 可客观统计的指标 | 本轮目标/验收含义 |
|---|---|---|
| 事实正确性 | unknown/撤回/时间/单位/身份的负例覆盖与失败数 | 已识别P0全部修复，实际反例不再复现；不宣称数学意义零bug |
| 关键代码保障 | 每个指定文件statement、branch，不只聚合 | 核心生产文件争取各≥80%；policy全仓100目标保持，未达仍FAIL |
| 全仓测试广度 | inventory分母、未覆盖文件、真实集成skip | 363源文件完整统计，不靠移除第一方增分 |
| 可维护性 | >20的函数数与最大值、核心热点差分 | 工具违规已0，业务77继续诚实展示；分阶段降低 |
| 断言效力 | 声明target/operator的mutation killed/survived等 | 核心变异切片全杀且覆盖反例，明确范围 |
| 产品完成度 | 真实浏览器具体场景的通过率 | 本地合成网络合同与真实CloudFront两层分开 |
| 发布可靠性 | hash/CAS/幂等/并发/部分失败测试 | 所有必需发布合同通过，错误release不得可见 |
| 比赛运行证据 | 完整与降级彩排、耗时、ARN/log/SHA链 | 至少两次真实彩排；缺任何必需证据保留NOT_RUN |

若之后确需加权百分制，须先由用户或项目规格确认权重、硬阻断条件、未运行如何计分和原始证据映射；不能在看到结果后倒推刚好80。当前21.2256% statements、16.8263% branches、77复杂度违规、真实gold与AWS缺证，均不足以保证全仓80分或冻结PASS。

## 7. 并行执行责任、依赖和冻结顺序

| 工作包 | 独占写范围 | 稳定接口 | 依赖/验收 |
|---|---|---|---|
| Core Sol | world_model/state_builder.py、pipeline_entry.py、counterfactual/window_race.py、claims/claim_graph.py及对应测试 | FrameState/StateRef → request/envelope → claim graph | 先A01–A03，复核ID变更；不改发布文件 |
| Publish Sol | publish/及对应tests；主Agent同意后接finalize | validate release → immutable objects → conditional pointer | 等core合同稳定；A04与finalize身份校验共享合同，禁止重复实现漂移 |
| AWS Sol | chat.py、worker.py、runtime/http_server.py及对应测试；finalize若已由Publish持有则只提供接口建议 | verified context→invoke；run events→staging；status镜像 | A05–A07，无网络contract tests；不部署、不触碰web |
| 产品主Agent | aws/web/index.html、tests/quality/test_product_web.py | raw bytes/hash验证后只读呈现 | A08；现交接17/17，仍须统一QA及真实CF彩排 |
| Luna | 只读inventory、skip分类、产物hash、日志摘要 | baseline与final分离 | 不重跑多个并发全门、不编辑业务文件 |
| Astra主Agent | 汇总文档、唯一全门运行、冲突裁决 | 工作树摘要→统一结果 | 需求覆盖、关键diff、异常处理、测试、未完成项六项复核 |

先完成事实与发布P0，再完成AWS数据通路和产品合同，之后统一质量门，最后在用户授权的部署范围内补真实完整/降级彩排。任何当前未授权的发布、部署、push不属于本报告执行范围。

冻结前应延后：meter反事实spec、新增AWS服务/EKS/Aurora/OpenSearch、Nova双向语音、全仓框架迁移、CDK六栈大改、KB大规模重建、训练策略/数据集重切、Blender149复杂度函数的大手术。保留NOT_AVAILABLE与明确限制，优先保住真实可重放的基线。

## 8. 修复状态与最终验收待填

报告截点，主Agent交接：产品已修，17/17定向测试通过；Publish Sol定向34passed/1skip，assemble line96%/branch91%，pointer line96%/branch86%，正在接finalize；Core Sol正在处理已定位合同问题。这些是**交接结果**，本审查未独立重跑，不能替代全套final报告。

Core Sol随后的交接：StateBuilder已修12点越界、(0,y)可见、跨seg分帧/速度隔离；WindowRace已修strict future cutoff、完整StateRef、run/seg歧义、单位/NaN/clock/config校验；ClaimGraph已修缺持球/证据的强claim与重复ID。定向扩展集合136passed/8skipped；line/branch分别为StateBuilder89.58/88.46%、ClaimGraph80.60/80.49%、WindowRace88.05/87.37%。复杂度build仍35、_checks_for降至7、build_request降至7；M3仍NOT_RUN，fixture无diff。以上仍为执行者交接，统一final门与独立复核待主Agent完成，不能据此删除原始发现或宣称业务复杂度全达标。

主Agent最终需补：最终工作树hash与code SHA、完整QA路径、每模块line/branch、复杂度实际剩余、mutation实际scope、产品浏览器报告、每个A01–A08的修复/未完成状态、真实gold/AWS/彩排证据。未补前，本报告保留“基线FAIL，P0修复中”，不宣布80分、冻结PASS或已部署。
