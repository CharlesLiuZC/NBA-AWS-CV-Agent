# conv-20261006-aoci-code-install

## 会话目标
安装附件 `D:\下载\aoci-code-main.zip`（AOCI-CODE）到当前项目；先读 README 分析用途与进度；思考与 NBA×AWS 项目的结合方案。

## Round 1

**用户输入原文：**
> 为当前项目安装附件中的aoci-code，先读取readme分析这个附件项目的用途和进度，思考如何与我们的项目进行结合？

**助手动作与输出摘要：**
1. 解压 zip → `vendor/aoci-code/aoci-code-main/`（Go 源码工程；vendor/ 已加 .gitignore）
2. 通读 `README.zh-CN.md` 全文 + `CHANGELOG.md`（rc18→rc1）
3. **用途结论**：AOCI-CODE = AI-Oriented Cognition Infrastructure。为代码仓库建立"持久化、可治理、随 Git 版本化"的认知索引（FRAS 四字段：职责/强关系/对外契约/非显然约束），纯文本 Volumes 布局（aoci.txt Root / aoci.meta.txt / aoci.code.txt），经 stdio MCP 暴露 9 工具（rules/overview/get_entries/search/maintain/update_entry/remove_entry/header/report）；Agent 行动前读索引获得全仓系统认知，跨会话/跨 Agent/换人认知不丢；首建后自动增量维护（漂移检测+事务化原子写入+恢复）
4. **进度结论**：v0.1.0-rc18（2026-10-05 构建,commit ffbdafac），RC 快速迭代期（rc1→rc18,2026-08 起接近日更）；Volumes v1 唯一路线,Legacy 弃用（v0.2.0 移除）；工程成熟度高（四套黑盒验证+升级轴+供应链审计）,已出现外部贡献 PR；FSL-1.1-MIT Fair Source
5. **安装路线**：本机无 Go 工具链 → 按 README 首选走官方签名 Release：下载 windows_amd64.zip（9,487,255B）+ SHA256SUMS 校验 **OK** → 装入稳定绝对路径 `D:\tools\aoci\aoci.exe`
6. **接入面**：`aoci init --locale zh-CN --agent codex`（写 .codex/config.toml 项目级 MCP+AGENTS.md 托管区块+`.aoci/`治理骨架+aoci*.txt 三卷骨架+`.gitattributes` LF）；手写 `.zcode/config.json`（ZCode workspace 级 MCP,`mcp.servers.aoci`,重启会话自动连接）；AGENTS.md.init 备份为 AGENTS.md.backup.*
7. **范围圈定（首扫冻结前）**：默认 Scope Proposal index 角色 27,294 对象/约 300 万 token → 13 条 exclude 规则（knowledge_base、conversations、docs、analysis、session-log、tools/{court_v2,video_indexes,ext,NBA-Data-Visualization-master,NBA-Data-Scraping-Visualization-main,fast_data,golden_data,_r3_stage,_b_labels_real,_cv2_upload_stage,_round2_stage,viz_ref}）→ dry-run 确认 **targets=333 / rounds=12**（压掉 98.9%）→ 正式 scan 建 Baseline
8. **验证**：verify=Volumes v1 结构有效（composite_identity 5254bb14…）；check=authoring_required 356 项（待创作条目,属预期空索引态）；doctor=全部检查通过；面板 `aoci ui --detach` → http://127.0.0.1:63772/
9. .gitignore 追加：vendor/、.zcode/config.json、AGENTS.md.backup.*（机器绑定件不入库）
10. Handoff+对话记录.md 追加 §38

**关键坑位记录：**
- scope rule id 只允许小写（`ex-tools-NBA-Data-Visualization-master` 报 managed_scope_rule_id_invalid,换小写 id 解决）
- 角色在首次 scan 冻结：收窄需 TTY 审批,扩易缩难——所以首扫前必须 dry-run 确认
- 本仓 19,586 tracked + 9,869 未忽略 untracked（四个 tools 分帧暂存区占 ~9.6k）,不圈定范围 AOCI 完全不可用

**待办（下一步会话）：**
- 重启 ZCode 会话（加载 .zcode/config.json 的 aoci MCP）→ 发："先确认 AOCI MCP 已接入，然后请为这个项目建立 AOCI 索引，建立完成后给出 AOCI 面板链接。"（约 12 批次,1-2h Agent 工时）
- 建成后日常：新会话 aoci_rules→aoci_overview 拿代码认知;收尾 aoci_maintain 维护变更条目

## Round 2（用户：确认 AOCI MCP 已接入，建立 AOCI 索引，给面板链接）

- MCP 9 工具确认已加载；aoci_rules 合同入上下文
- observe 复核：tests/test_world_model.py（world_model 单测,无正式认知需更新）→ acknowledge 通过
- 首次 aoci_overview 两次 30s 超时（快照构建 ~22s+ 超宿主工具时限）→ 留收尾再做
- **批次1（28条：根文件/AGENTS/CONTEXT/Handoff*/workflows/.qoder-credits/court_v2_table）**：一次 repair（HANDOFF-ZCODE S 51/50 超限,压缩后过）→ 提交遇 30s 超时,**实际服务端已入账**（entry_count=28）。教训：update 写入路径 >30s,超时≠失败,等待后 maintain 验收
- **批次2（28条：agent/ 全套——commentator 内核/四工具/voice/runtime/settings/eval/deploy）**：同样 30s 超时后确认入账,**entry_count=56**（5590 tokens）
- 新发现：**并行主 Agent cron 每 30min 活跃写仓**（03:3x 在写 DISPATCH/SELF_LOOP_COLD_START 等）→ observe 反复出现 pending（tests/test_t0_manifest.py 等新文件）,acknowledge 遇 managed_scope_replay_mismatch（快照被顶掉）→ 需等安静窗口重试
- guide 阻断时用 `aoci index agent guide --agent codex --json` 看精确 stop facts（本轮一次"blocked"为与超时写入竞争的暂态,自愈）

## Round 2 续：索引建成（02:00-05:55）

- **16 个正式批次全部入账，365/393 对象有 Entry（26 skipped=空文件/超大件，按设计免条目），index 26,195 tokens（预算 200k 的 13%）**
- 批次构成：根文件纪律层(AGENTS/CONTEXT/Handoff*)→agent 全家(commentator/hero/learning/supervisor/eval)→aws 三栈+api-lambdas+tool-lambdas→cv 全家(rtchain/events/spatial/identity/metrics/render)→schemas→skills×5→tools 杂项→world_model 唯一事实源全家
- **11 次 observe 复核+acknowledge**（并行会话实时产码：T0/T2/hero/metamorphic 等，全部正当测试/文档）
- 修复 6 次机器校验（S 超长×3/A 超 6 项×2/pro_common 重试纠偏语义更新）
- **关键坑位**：①aoci MCP 调用确定性阶段 ~22s+Apply 5-8s > ZCode 30s 工具超时→响应丢失但**服务端事务照常完成**，正确姿势=等 75s 后 maintain 验收，绝不盲目重提 ②热文件(Handoff/MAST-log/ANNOTATION_STACK)高频追加→write_conflict 拒写→maintain 重铸快照后立即提交，或等 cron 安静窗 ③acknowledge 失败 managed_scope_invalid 同解
- **终态**：maintain=applied/aligned（composite 0f146d88…）；verify=结构有效；check=27 findings 全部为 skipped-by-design（空/超大文件）+S 覆盖提示（C7+ 143/161）；**guide=authoring_required（并行会话收尾期间又产生新漂移——本仓 5+ 会话常开，漂移是常态，增量维护走每会话收尾 aoci_maintain 即是设计工作流）**
- **未竟事项**：aoci_overview 完整认知加载在 ZCode 30s 工具超时下不可行（26k token 索引>30s 交付），本会话未做 Challenge 吸收；后续可在 .aoci/config.json 调 overview_delivery.chunk_tokens 或用面板/CLI/aoci_search 局部消费
- **面板**：http://127.0.0.1:63772/ （reused pid 21420）

## Round 3（用户令：AOCI 七件套 commit+push → 快照重传 S3 → AgentCore 问答链 repo 认知路径 → 随仓库实时更新机制）

1. **commit 977f86d2 推送 GitHub**：aoci 三卷+.aoci 治理资产三件（6 文件 31,487 行）；AGENTS.md 区块/.gitattributes 已被并行会话随先前提交带入；密钥扫描 exit 0
2. **commit 25c771df 推送**：repo_cognition 问答链路径 8 文件——本地工具(读仓库根 aoci 三卷,多关键词打分检索)/AWS 同名同参 Lambda(站点桶 bus/default/aoci.*.txt)/agent_stack TOOL_SCHEMAS 第5工具/aws-ci.yml 三卷在位检查/MAST+PROMPT_MAIN_V2 索引随代码同 commit 纪律/tests 3/3(含读真卷 E2E)；validate_workflows PASS
3. **快照重传**：git archive HEAD 402MB(含 AOCI)→ s3://nba-hackathon-766815611718-team41/awsbatch/repo_snapshot/repo_main_25c771df.tar.gz（上传后台进行）
4. **aoci→站点桶同步顺延**：SSM /nbaws/site/bucket 不存在(前端栈未部署)；命令固化在 aws/tool-lambdas/repo_cognition.py 头部,部署日执行
5. **🔴 事故记录**：dogfood 索引更新（为 8 个新文件补 Entry）遭遇 aoci 服务端楔死——**根因=D盘 100% 满(仅剩 2.7GB)+5 个 aoci 进程并存**(本会话面板 21420 累计 5.5 CPU 时已 ui --stop;52996 持续烧 CPU)。MCP maintain 三连超时+CLI verify 4.5min 无果。处置：止损放弃本轮 dogfood(Baseline 已记录漂移,无损),下次 maintain 补；D 盘满待用户裁决(删除禁令)

## Round 4（用户令：磁盘已解除，修骨骼卡点）

- 定诊：REPORT_BOARD 20:25 实锤——state_builder L132 shoulder_mid 三元落进 xy= 参数；卡5 会话停滞 24h+双写禁令卡死 → 用户 L3 直令=合法接管
- 复现→修复（1debb299 已推）：k5 归零 pydantic 崩（track_17823@8060.45 实测复现）+ k6 单独归零 20 例伪中点（103 万 player-帧扫描）；对齐 hip_mid 双点门；回归 3/3+全套 95p/1s
- 外科提交：git show HEAD→打补丁→hash-object→update-index（只带 bugfix+测试，卡5 v2 WIP +73 行不裹挟）
- **ZCHHF 全场 worldstate 重建收官**：8 片 63 秒重建+拼接=172,865 帧/681MB worldstate_v1.jsonl（t_sorted✓/dup_t=0/崩溃行 visible=False✓）
- ⚠️新发现上报：velocity_available_ratio=0.0（0.12s 差分窗 vs 10Hz 感知失配，CCTV G1 同病）→ REPORT_BOARD+Handoff 已记，归卡5/主Agent

## Round 4 补记（AOCI 收尾第三次顺延）

- 磁盘虽释放(57G),但本会话 aoci MCP server(pid 52996, 02:53 起)仍陷死——70min 自旋 503 CPU 秒未完成 22s 级扫描,已 Stop-Process 处决(本会话 aoci 工具随之下线);杀后 CLI verify 仍 >4min 无果→TaskStop 止损
- 推测:19k tracked + 13 万 exclude 路径的全树扫描在本机(Windows/Defender/多进程)存在病态慢路径,与 rc18 inventory 优化点相关;非本次代码问题
- **索引漂移(本会话 8+2 文件)第三次顺延**:Baseline 已如实记录,无损;下一会话 aoci_maintain 即补(与 state_builder 修复一样,不阻塞任何下游)

## Round 5（2026-10-10 比赛日，用户令：AOCI 出 BUG，从 GitHub 拉取修复）

### 诊断链
1. git pull 已最新；**官方发了 rc19(10-08)/rc20(10-09)**（我们 rc18 是 10-05）
2. 楔死复现：rc18 verify 150s 跑不完，进程观测=CPU 满载自旋（非阻塞等待）→ 扫描病态膨胀
3. git 本身飞快（ignored 全量枚举 0.47s/31,919 行）→ 排除 git
4. 真凶两层：①rc18 扫描算法在大规模上病态 ②**index 角色爆炸 394→5,143**——比赛日 data/(4,455 文件官方数据知识库+队友包)、多平台采集_20261009/(Chrome profile 垃圾~110)、tools/rf_det_pk/venv_rfdetr(整个 venv)、tools/rag-frameworks(第三方框架) 被并行会话 commit 入库且无排除规则
5. baseline 核查：data 类文件 0 入册（纯增量，非覆盖收窄）

### 修复动作
- **rc20 热替换**：SHA256SUMS 校验 OK → D:\tools\aoci\aoci.exe（rc18 备份为 aoci-rc18-backup.exe）；**verify 59.5s 完成**（rc18 永不完成）——用户报告的 BUG 本体治愈
- 5 条排除规则尝试（data/videos_gameday/多平台采集/venv_rfdetr/rag-frameworks）→ **rc20 缺陷实锤**：scope activate 报 observed_evidence_review_required 而 scope acknowledge 报 not_pending——两个视角死锁；三种候选集（3835 enters/62 变更/0）全部同样失败 → **回滚全部 5 条规则**，policy_identity_aligned=True 恢复常态
- observe 188 待办 ack 持续 replay_mismatch：定性为**比赛日 churn 竞速**（5 会话实时跑测试，observe 证据持续变化，事务 preimage 必被顶掉）——与 10-06 深夜同病症，安静窗口即可清

### 终态
- ✅ rc20 就位（5 个在跑的 rc18 MCP server 需会话重启才换新字节）
- ✅ 政策对齐、verify/check/搜索全部可用（60s 级）
- ⏸ 赛后待办：①安静窗 `verify && scope acknowledge` 清 188 ②TTY 路线激活 5 条排除规则（或向上游报 rc20 activate↔acknowledge 观察复核视角断裂缺陷）③~280 条真实代码漂移 authoring（basketjev/quality/viz_pack/claims/narration/publish/visual_spec/tools/aws/agent）④31 孤儿处置 ⑤建议 git rm --cached 垃圾（多平台采集 profile/venv_rfdetr/rag-frameworks——占索引噪音大头）

## Round 6（2026-10-10 比赛日，用户令：对误入库垃圾目录 git rm --cached）

### 重要修正
清点发现 Round 5 诊断有误：多平台采集/venv_rfdetr/rag-frameworks **从未入库**（0-1 个 tracked 文件）——它们是磁盘垃圾污染 AOCI observe，不是 git 负担。全量扫描找到真正误入库的：
- tools/ext/ 三个 tgz 源码包（136.8MB：xany/AI_BasketBall_Analysis/Basketball-Scoring-Analysis）
- conversations/conv-20261008-shared-overlay-reference/.deps/ 整个 vendored Python 环境（255 文件：PIL 全源码+cairosvg+cffi+2 个 Windows exe）

### 执行
- git rm --cached 258 件（磁盘不动）+ .gitignore 补 `*.tgz` 和 `conversations/**/.deps/` 防复发
- **AOCI 零漂移**（tgz 在 ex-tools-ext 规则内、.deps 在 ex-conversations 规则内）
- 提交 155e668a2；rebase 遇 .gitignore 冲突（并行会话同时加了 `_incoming/`）——**第一版解决脚本没命中（resolved:False 被忽视）导致冲突标记随提交推送**，fb9702a9e 补正清除（双方条目全保留）
- autostash pop 在 REPORT_BOARD 冲突→手工联合合并（上游 CI 行+stash 内 T5/T6/资产索引/IAM 记录双保留）；一次 commit 误吞并行会话已暂存的 3 文件→软回退拆分只提交自己的 2 文件，并行文件还回暂存区
- 终态：fb9702a9e 已推 main；工作树并行改动完整恢复（81 新+11 改+暂存区文件归各会话）

### 教训（当场吃两记）
- ①冲突解决后必须验证标记清零再 rebase --continue（resolved:False 不该被无视）
- ②共享工作树 commit 前必查 `git status` 暂存区是否混有并行会话的 add（用 pathspec 限定提交）

### 未动的候选（留给用户裁定）
- conversations 内 10.1MB 字体/24.9MB staged.patch、tools/ext 两个 demo.gif、data/ 两个 zip（其中一个 8.1MB csv）、aws_kb 两个大 PDF（76+30MB，知识库源件）、两个 16MB demo mp4（产品网站资产，可能有意入库）、data/ 整目录 4,455 文件（官方数据知识库=有意入库的判断待用户确认）

## Round 6 补（用户令：教训写入 md）

- 新建 `docs/PITFALLS_GIT_SHARED_WORKTREE.md`：共享工作树 git 四坑手册（冲突标记清零铁律/pathspec 提交铁律/中文路径清点/autostash 处置 + git 卫生规约），全部当日实证
- `agent/MAST.md` §6 排障知识库追加一行索引（增量维护惯例）
- commit afdab87e0 pathspec 限定提交+推送成功（坑2铁律的第一次实践）
