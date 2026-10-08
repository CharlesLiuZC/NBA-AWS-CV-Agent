# 质量门提升计划（以 5d4e53a4 为新基线）

日期：2026-10-08（Asia/Shanghai）

## 当前结论

GitHub `origin/main` 已快进到 `5d4e53a4ec85b0b9f1b77c00b0cb4b3bd34c1f05`，本地 `HEAD...origin/main = 0/0`。本地未提交改动来自既有质量、3D/Blender 和审计工作，已保留。新执行证据为 `artifacts/quality/qa-post-refresh.json`，不能继续使用旧 SHA `949012c1` 的报告代表当前代码。

上一轮基线（`qa-post-refresh.json`）已被本轮统一运行替换；以下为稳定源码上的最新完整运行：`artifacts/quality/qa-rush-20261008.json`，SHA 仍为 `5d4e53a4ec85b0b9f1b77c00b0cb4b3bd34c1f05`。

当前统一质量门：

| 门 | 结果 | 证据 |
|---|---|---|
| Specifications/Gherkin | PASS | 13 scenarios / 43 bound steps |
| Dependencies | PASS | 358 files / 2261 imports / 0 violations / 0 cycles |
| Architecture viewer | PASS | 13 modules, 0 rule violations |
| Browser QA | PASS | 12/12 checks, no page/console errors |
| Mutation | PASS | current manifest: critical slice 10/10 killed across 2 targets; this is not whole-repository mutation |
| Tests | DEGRADED | 253 tests, 244 passed, 9 skipped, 0 failures/errors |
| Metrics | FAIL | 363 non-test Python files; 21.2256% statements, 20.1457% combined, 16.8263% branch coverage; 77 raw complexity violations |
| Release evidence | NOT_RUN | synthetic fixture provenance 3/3 PASS; AWS tactical Gateway invocation/CloudWatch receipt NOT_RUN |

100% 覆盖率目前没有达到，也不能通过减少分母、扩大排除、只测试导入、把 skipped 算成通过或伪造 golden 数据来达到。`percent_covered` 是 combined 统计；本报告单独记录 statements 与 branches。

## 根因拆分

### 1. 覆盖率

只读盘点显示最大的可执行代码缺口是：`knowledge_base` 0%、`skills` 0%、`tools` 16.56%、`aws` 7.75%、`basketjev` 27.33%、`world_model` 43.26%。`claims` 为 55.53% 行/51.28% 分支，`counterfactual` 为 65.51% 行/57.75% 分支。问题不是测试统计器漏算；`metrics.py` 用全量 inventory 的非测试 Python 文件作为 morfs，未导入文件仍进入分母。

优先顺序应按“业务风险 × 可测试收益”执行：

1. `world_model/state_builder.py`、`pipeline_entry.py`、`claims/claim_graph.py`、`counterfactual/window_race.py`：先补状态身份、时间边界、unknown/null、future isolation、撤回和联合情景的正负例及分支矩阵。
2. `publish/`、`schemas/`、`narration/` 和 `agent/commentator/`：用固定 RunBundle、StateRef、ClaimGate 输入做合同测试；外部网络和 TTS 使用可验证的离线端口，不能调用真实服务冒充单测。
3. `basketjev/`：先对纯数据 canonicalization、checkpoint 配置重建、split/future isolation、CPU 小张量 forward 做测试；GPU 训练只作为独立 NOT_RUN/实验报告，不阻塞核心合同门。
4. `aws/`：测试 schema、manifest、错误降级、幂等和 adapter 边界；AWS 调用使用 stub/contract test。真实 AWS 运行另设 proof 门。
5. `tools/`、`knowledge_base/`、`skills/`：先把 CLI 逻辑拆成可注入的 pure functions，再为解析、过滤、序列化和错误路径补测试。脚本若只是一次性入口，应保留薄 CLI，测试其公共深层模块。

每个模块必须先定义输入、输出、错误和副作用，再写测试。每个新增测试至少包含一个能证明行为错误的负例；仅断言“函数被调用”不计入覆盖质量。

### 2. 31 个 skipped

旧证据盘点显示 30 个 skip 是缺失的 golden/generated fixture，1 个是 `M1_future_isolation` 代码 placeholder；没有证据表明这些 skip 是依赖安装失败。处理方式：

- 9 个 episode gold bundle：由人工复核后生成固定版本、带 source SHA 和 schema 的最小 golden；draft 不得直接升级为 gold。
- 15 个 `visual_spec/commentary_plan`：从已发布 RunBundle 生成脱敏 fixture，锁定 verdict、unknown/null、数字守门和撤回语义。
- RunBundle、WindowRace、`window_race.json`、两个 WorldState 产物：使用可重放的最小输入和 hash，不能使用随机时间或线上目录。
- `M1_future_isolation`：绑定真实 T3/T4 测试，验证 T0 之后事件不进入决策输入；不能把 placeholder 永久保留为绿灯。

所有材料进入版本化 `tests/fixtures/` 或 `quality/fixtures/`，每份包含 `schema_version`、`source_sha256`、`run_id`、`revision`、生成命令和 provenance。无法取得真实材料时继续显示 `NOT_RUN/DEGRADED`。

### 3. 复杂度

90 条原始记录按 `(path,line,name)` 去重后为 88 条。quality tooling 自身有 13 条，集中在 `specifications.py`、`mutation.py`、`check_dependencies.py`、`qa_runner.py`、`metrics.py`、`architecture_viewer.py`、`browser_qa.py`。先治理工具本身，否则质量报告难以维护；之后治理核心业务热点。

拆分原则：

- `qa_runner.py`：拆成 phase registry、process invocation、report parsing、status reduction 四个小接口。
- `check_dependencies.py`：拆 module index、import resolution、policy evaluation、report rendering；保留一个薄 CLI。
- `specifications.py`：拆 Markdown/JSON parsing、Gherkin compilation、step binding、execution summary。
- `claims/claim_graph.py`：将规则选择、证据索引和 verdict 聚合分开，保持 `ClaimGate` 的小接口。
- `world_model/state_builder.py`：将输入规范化、时间窗口、实体投影和 StateRef 写入分开；唯一 writer 不变。
- `counterfactual/window_race.py`：把 scenario validation、margin calculation、verdict reduction 分层，保留 `compute_envelope()` 的稳定接口。
- `agent/commentator/rendering/svg.py`：把数据校验、几何投影、SVG emission 分开，渲染器不能计算事实。

每次拆分前先锁定现有行为测试和 mutation baseline；拆分后要求：旧合同测试全过、关键 mutation 无新增 survivor、依赖图无新边、复杂度下降且 public interface 不泄漏内部结构。

### 4. 质量门自身的长期可信度

- 全仓 coverage：必须记录 source inventory hash、policy hash、git SHA、测试 JUnit 和 skipped 原因。
- Mutation：继续区分 KILLED、SURVIVED、NOT_COVERED、INVALID、TIMEOUT、ERROR；`qa-post-refresh.json` 当前为 10/10，只覆盖声明的两个 critical targets。此前 55/55 属其他运行，不能拼接到当前报告，更不得表述为全仓变异通过。
- Dependencies：保持 AST 规则和真实 cycle 失败；动态 import、外部 subprocess 只能列为限制，不能声称绝对证明。
- Browser：保留本地浏览器证据，并把 AWS Browser/AgentCore proof 单独记录。
- AWS：AgentCore Runtime/Gateway 只承担托管 Agent/工具边界；战术图领域算法仍是一方 deterministic module。没有 Gateway ARN、CloudWatch、实际 invocation 证据时，状态必须是 `PROPOSED/NOT_WIRED`。

## 执行计划

### 10 月 8 日立即执行（原 24 小时目标，压缩到本轮验收）

1. 补齐 31 个 skip 的 provenance 清单，先完成可生成的最小 fixtures；目标 skipped 从 31 降至不超过 10。
2. 给 `M1_future_isolation` 绑定 T3/T4 真实测试。
3. 为 `world_model`、`claims`、`counterfactual` 增加边界和撤回测试；分别报告三个核心文件的 line 和 branch，逐模块检查 ≥30%，不以聚合值代替单模块结果。
4. 对 quality tooling 的 13 个复杂度违规逐函数拆分；目标违规减少至少 10 条。拆分三个旧违规函数并不等于减少十条违规，必须重跑统计。
5. 每个变更后运行 `qa_runner --phase specifications,tests,metrics,mutation,architecture`，保留独立 evidence 目录。

### 10 月 9 日冻结前优先验收（原三天目标提前）

10 月 8 日起等待三天会到 10 月 11 日，已晚于比赛。以下为目标和风险清单，不能当作已完成承诺；冻结日优先修复 crash、错误事实和发布阻断，未达到的指标继续 FAIL。

1. 完成发布链和 Agent commentary 的 RunBundle/ClaimGate 合同测试；目标 skipped ≤3。
2. 完成 `basketjev` CPU 可重放数据/模型合同；真实 GPU 训练单独记录。
3. 完成 `aws`、`tools` 的 schema/错误路径测试；目标全仓 **line ≥45%、branch ≥35%**，另报 combined。冻结日不引入大规模结构重写。
4. quality tooling 复杂度全部 ≤20，关键业务热点至少下降 30%。
5. 关键函数扩展 mutation 保持 100% killed，并新增每个新核心模块的最小 mutation slice。

### 冻结前

1. 所有可执行 fixture 均有 schema、来源、hash 和人工/自动角色标记；剩余外部材料明确 `NOT_RUN`。
2. 全仓 line/branch coverage 达到 policy 的 100% 才能把 metrics 标为 PASS；若达不到，继续 FAIL 并报告确切缺口。
3. 全部第一方代码复杂度违规清零；不通过将第一方一次性脚本改列排除项来获得 PASS。
4. AWS tactical Gateway 仅在 schema、权限、AgentCore runtime invocation、CloudWatch 和回放证据齐全后从 `PROPOSED` 转为 `WIRED/VERIFIED`。

## Agent 分工

- GPT-6 Astra：架构取舍、质量门顺序、验收和最终复核；不把统计结果改写成通过。
- GPT-5.6 Sol：拆分深层模块、补合同测试、修复复杂度和变异 survivor。
- GPT-5.6 Luna：inventory、fixture hash、skip 分类、日志/JUnit 统计和常规验证。
- 规格 Agent：维护需求 ID、Gherkin 和 QA 操作；拒绝无来源规则。
- 强化运行器：只运行声明的 mutation manifest，保留所有失败类别。
- QA Agent：将书面 QA 转成固定脚本；本地浏览器、AWS Browser 和真实云 proof 分开。
- 拷问 Agent：逐模块质询唯一职责、数据 provenance、依赖边界、unknown/null 和失败降级。

## 阻塞和验收

本轮复核发现原 runner 只有代码质量七个阶段，AWS tactical Gateway 与 fixture provenance 只写在说明里；需加入独立证据门并参与全门状态归约。缺失真实 AWS proof 必须阻止总门 PASS，本地合同 fixture 的 hash 校验不能替代人工 gold 或云运行证明。

真实比赛视频、人工 gold、GPU、AWS 凭证和云资源是外部阻塞，不能由代码测试伪造。每个阶段的验收同时检查功能行为、证据 provenance、coverage/branch、complexity、mutation、依赖和 replay hash。只有全部必要门通过，才允许发布为质量通过。

本计划由本地 GPT-6 Astra 任务根据最新 SHA 重新核对后形成；AOCI 工具在当前会话不可用，因此未声称完成 AOCI 索引维护。
