# CI 半批闭环任务书（交给 GPT6Astra 工作树 · 另一台电脑执行）

> 使命：把 cae7fddfa（"quality: sync latest and strengthen governance"）的**半批同步补成整批**——你树上的新契约测试+源码已入主仓，但配套的再生 gold artifacts 与部分文件留在你本地，导致主仓 CI 连挂 19h+。**契约以新为准**（用户已裁定），由你一次闭环补齐并 push。
> 主 Agent 已做止血（见 §1），你补批后 CI 即全绿终态。
> 本文档自包含：按顺序执行即可，无需其他上下文。

---

## 0. 你的工作树与前置对齐（必做第一步）

你的树：`D:\NBA-AWS\NBA-AWS-CV-Agent`（或 `_sync-main-20261009`）。

```powershell
cd <你的树>
git fetch origin
git log --oneline -3 origin/main        # 应看到 f9a44c717 或更新（主 Agent 的 CI 止血批）
git rebase origin/main                  # 或 merge——把你的未推内容叠到最新 main 上
```

**禁止**：reset/clean/删除工作树任何文件；不得覆盖主 Agent 已推送的修复（aws-ci.yml 的 pytest_bdd、4 个 xfail 标注——你补批成功后按 §4 移除 xfail，而不是 revert 止血提交）。

## 1. 背景：CI 连挂三层根因与主 Agent 止血现状

| 层 | 根因 | 主 Agent 止血（f9a44c717，已在 main） |
|---|---|---|
| ① | 你推的 `tests/quality/test_domain_bdd.py` import pytest_bdd，CI 依赖集没装 | `aws-ci.yml` 依赖行补 `pytest_bdd`（bdd 4/4 实跑过） |
| ② | `tests/broadcast_graphics/` 整目录 untracked 留在共享树（主 Agent 本地复现被污染，CI 上无此目录） | 无需处理（见 §3-B 由你处置） |
| ③ | 4 个断言测试期望新契约，主仓 tracked 数据/产物是旧版 | 打了 xfail（reason 注明"cae7fddfa 半批待源会话补批后移除"） |

4 个 xfail（你补批后要移除的精确位置）：
- `tests/test_claim_graph.py::test_frozen_graph_weaves_all_envelopes`（期望 claim_count=11，主树旧版=7）
- `tests/test_claim_graph.py::test_cli_episode_and_gold_artifacts`
- `tests/quality/test_behavior_contracts.py::test_run_executes_bound_nodes_and_keeps_evidence`（manifest status 期望 PASS 实际 FAIL）
- `tests/quality/test_quality_tooling.py::test_commentary_agent_sources_do_not_import_repository_tools`

## 2. 任务 A（核心）：gold artifacts 入库闭环

**问题**：测试读取 `artifacts/gold/episode_houdal_0201/window_race.json` 等产物，但 `.gitignore` 的 `artifacts/*` 把它们全部忽略——**你上次推不上去正是这个结构性原因**。

**修复方案（推荐=白名单显式化）**——在 `.gitignore` 的 artifacts 段追加：

```gitignore
# 冻结金标产物(测试合同依赖,cae7fddfa 契约闭环 2026-10-09)
!artifacts/gold
!artifacts/gold/episode_houdal_0201
```

然后：

```powershell
# 1) 从你的树上把再生产物对齐过来（你树上的 episode_houdal_0201 应为 claim_count=11 的新版）
#    若产物生成脚本可复跑，优先 re-run 生成（可复现>拷贝）：
#    <你的再生命令/脚本>  → artifacts/gold/episode_houdal_0201/{window_race.json, withdrawal_report.json, ...}
# 2) 确认与测试期望一致
python -m pytest tests/test_claim_graph.py -q        # 应 11 claims 通过（此时 xfail 仍在=先 xpass 不算错）
# 3) 入库
git add .gitignore artifacts/gold/episode_houdal_0201/
git status --short                                    # 确认只有预期 json/md 小件（~4.1M 量级），无帧图大件
```

**边界**：gold 目录下若有帧图/大二进制（gold_frames/ 等），**不入库**（白名单只精确到 episode_houdal_0201 目录内的小件 json/md；若该目录含 >5M 单文件先报告再处理）。

## 3. 任务 B：untracked 目录处置 + 契约一致性

**B1 · `tests/broadcast_graphics/`（整目录 untracked）**：二选一，不许继续裸放共享树：
- 提交入库（若这批测试属于新契约且能绿——**先本地按 §5 收集面跑**，绿则 `git add tests/broadcast_graphics/`）；
- 或删除前先报告（它们测试的 tactical_board/broadcast_graphics 源码已 via cae7fddfa 入库，测试应当一起入）。

**B2 · 契约一致性自查**（新契约为准）：
```powershell
powershell -File aws/sync-code.ps1          # 正常同步（源→runtime）
powershell -File aws/sync-code.ps1 -Check   # 必须绿（CI 第 4 步）
python -m pytest tests/quality/test_behavior_contracts.py tests/quality/test_quality_tooling.py -q
```
behavior_contracts 的 manifest FAIL：确认你树上的 gherkin/manifest 再生产物是否也需入库（同 §2 白名单思路，路径以测试实际读取为准——**测试读什么路径就白名单什么路径**）。

## 4. 任务 C：移除 4 个 xfail（补批成功的收口）

在以上全绿后，删除 4 处 `@pytest.mark.xfail(reason="cae7fddfa 半批同步...")` 装饰行（精确文件见 §1 表），然后全量复跑 §5。**只有全量 0 failed 才允许 push**。

## 5. CI 对齐纪律：本地必须模拟真实 CI 收集面

**教训**（本次事故根源之一）：你的树存在 untracked 文件时，本地全量 pytest 与 CI 收集面不一致——本地绿≠CI 绿。push 前必跑：

```powershell
python -m compileall -q aws agent/commentator agent/personality
python -m pytest tests cv/tests --disable-warnings -p no:cacheprovider -q   # CI 同款收集面
(cd agent && python -m tests.test_offline)
python -m unittest discover -s aws/tests -p 'test_*.py'
powershell -File aws/sync-code.ps1 -Check
python aws/cdk/app.py 2>$null   # synth（NBAWS_CDK_OUTDIR 指到临时目录）
python aws/scripts/validate_templates.py <outdir>
python aws/scripts/validate_workflows.py
git status --short               # push 前必须无 untracked 测试噪声残留（§3-B 已处置）
```

## 6. 验收硬标准（缺一不可）

1. push 后 CI run（新 commit 触发）**全绿**；
2. 主仓 `pytest tests cv/tests`：**0 failed**（xfail 已移除，非 xpass）；
3. `sync-code.ps1 -Check` 绿；`validate_templates` 0 errors；
4. gold 产物入库且体积受控（episode_houdal_0201 ≤10M，无帧图）；
5. 共享/你的工作树**无 untracked 测试文件残留**；
6. 在 `agent/REPORT_BOARD.md` 追加一行：`[时间] CI半批闭环|GPT6Astra|<补批内容摘要>|状态=完成`（主 Agent 会核验后归档）。

## 7. 边界与禁止事项

- 产品链冻结域零触碰：`cv/ world_model/ agent/ aws/` 源码除 cae7fddfa 已入库部分外**不新增改动**；
- 不 revert 主 Agent 的 f9a44c717（止血批）；x​​fail 按装饰行删除而非 revert 文件；
- 不 reset/clean 任何工作树；删除任何文件前先报告（删除确认禁令）；
- 密钥扫描：sync-code.ps1 自带 credential 检测会 throw——不要绕过它。
