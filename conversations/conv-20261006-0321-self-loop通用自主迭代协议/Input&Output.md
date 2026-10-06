# conv-20261006-0321-self-loop通用自主迭代协议

主题：写通用提示词/skill，让每个 ZCode 对话窗口自主 Agent 化（自我定位+自主迭代+无人值守推进）

## 轮1 · 2026-10-06 03:21

### 用户输入（原文）

> 你需要写一段提示词，或者通过工程的手段，让1Z扣里面每一个对话的窗口，让它像Agent一样可以自主地去运行和迭代，那Agent本质上就是LLM+tool+harness+memory+ReAct+Loop……，想办法让每一个对话不像A一样，基于当前的一个任务分工，他们过往的对话的记记录，然后来判定自己在整个技术架构、整个技术实现的体系中是一个怎样的位置。最主要的是要实现自行迭代，就不需要通过我主动去跟他对话，他能够自行地去根据目前项目的进度进行自动的对话验收测试，跑通了之后推进到下一轮，全都是智能的过程，我希望你能够给我一个通用的提示词或者是什么，让他们能够快速地去理解这个概念，然后或者是写一个skill出来，让每个Agent天自己分工，快速地去干活

### 助手动作摘要

1. 侦查既有资产：`agent/DISPATCH.md`（六角色看板+认领回写格式）、`knowledge_base/AGENT_SELF_PROMPT_V2.md`（319行线内自主迭代完整指令）、`agent/COURT_LOOP_PROMPT.md`（58行线内循环体范本）、`agent/PROMPT_MAIN_V2.md`（主Agent 30min心跳短指针模式）。
2. 结论：项目已有"每线一份定制 SelfPrompt"模式；共性可抽为通用引擎——协议只定义"怎么跑"（定位→领卡→六步循环→回写→止损→终止），"跑什么"从权威链动态读取，换线零改动。
3. 交付三件：
   - `skills/self-loop/SKILL.md`（仓库内，版本化）——通用自主迭代协议 v1：Agent公式落地表 / 冷启动S1-S6（读权威链→身份判定三路径→宣告→领卡回写→防冲突→装心跳）/ 六步主循环（领任务→定验收→最小执行→真实验收→回写→推进）/ Memory三层写入纪律 / 止损降级挂起（连败3次换策略、五类必问用户、API让路）/ 终止条件（无卡不发明任务）/ 与L2主Agent关系边界。
   - `C:\Users\Charles\.agents\skills\self-loop\SKILL.md`（用户级安装 ✅）——任意 ZCode 窗口可 `/self-loop` 触发。
   - `agent/SELF_LOOP_COLD_START.md`——即贴即用冷启动提示词（5步短版，复制到任何新窗口第一条消息即完成 Agent 化）。
4. 驱动机制说明（回复用户）：三层——窗口内长跑（冷启动一次→循环到挂起/交卷）/ 窗口心跳（CronCreate 定时唤醒或 /loop 30m，已有主Agent 30min automation 勿重复装）/ 外部心跳（Hermes supervisor 10min 已有）。

### 关键决策

- skill 双栖维护（仓库+用户级），改一处须同步另一处（SKILL.md 末尾已注明）。
- 身份判定三路径：用户指定线 / conv日志恢复（compact后第一动作=重读自己日志）/ DISPATCH 领最高优先级未认领卡。
- 防双跑写锁：领卡回写 DISPATCH（只改自己卡）+ 目标文件近10分钟他人活跃改动只观察。
- 无人值守安全边界：删除/花钱/密钥/范围变更/架构冲突五类必须挂起问用户（对齐删除禁令与用户裁定纪律）。

## 轮2 · 2026-10-06 03:2x

### 用户输入（原文）

> 给出启动的指令

### 助手输出摘要

给出可复制的启动指令全文（与 `agent/SELF_LOOP_COLD_START.md` 分隔线内一致）：①通用版（不指定线，自动从 DISPATCH 领最高优先级未认领卡）；②指定线版（在通用版第 1 步前加一行"我指定你=X 线 Owner，认领 DISPATCH 卡 N"）；③懒人版（已装用户级 skill 的窗口直接发 `/self-loop`）。建议首测目标：DISPATCH 卡1（标注线）或卡5（world_model），两卡当前均待认领。

## 轮3 · 2026-10-06 03:3x（协议实测启动——本窗口 Agent 化）

### 用户输入（原文）

> （冷启动提示词全文，即 SELF_LOOP_COLD_START.md 分隔线内版本，此处从略——原文见轮2输出）

### 执行记录

- **S1 定位**：读方案 §8/§9/§11/§14（定位四件套）+ MAST-log 尾 5 轮 + Handoff 末节 + fresh 复核 DISPATCH。
- **S5 fresh 复核抓到漂移**：03:21 首读与 03:3x fresh 读之间，卡2 已被 kb-rag 会话（05:4x）认领、卡4 已被 court 会话认领、新增卡7 审计线自登记——首读版本已过时。教训实证：领卡前必须 fresh 复核（AGENTS.md 纪律六.6）。
- **S2 领卡判定**：卡1/2/3/4/6/7 均已认领或外部阻塞，唯一实质待认领=**卡5（world_model B 线，T2 Sole Builder 第一工程门）**。冲突分析：攒批五文件（gate6_preview/value/player_agent/schema+tests，等用户批准 commit）不碰；T2 对象 make_demo.py/state_builder.py/teacher.py 均不在攒批且工作树干净，可零冲突推进。
- **S3 身份宣告**：
  - 我 = DISPATCH 卡5 Owner（world_model B 线，T2 Sole Builder），self-loop 协议首次实战
  - 上游 = T1 小金标（标注线已认领）+ court observation（卡4）；下游 = T3 WindowRace（未认领）、T4 claims（未认领）
  - 第一个断点 = BP-1 现状取证
- **S4 回写**：DISPATCH 卡5 状态行已回写认领+断点栈 BP1-BP5（BP5 v2 shadow 动攒批文件=挂起等用户批准）。首次 Edit 误吞卡6 标题行，两步内修复——经验：Edit 状态行时 old_string 别带相邻标题。
- **BP-1 开始**：取证 make_demo 旁路/state_builder ±2s 泄漏/teacher.py xfg_est/审计 §4 硬伤清单。

### 循环执行记录（BP1-BP4 全绿，03:4x）

- **BP-1 取证结论**：make_demo.py 零 import world_model（旁路实锤）；旁路消费者=cv/render/overlay.py:90 直读 tracks（ball_possession/team_assign 为输入侧生产者合法）；teacher.py:84 SCHEMA_DESC 邀请 `xfg_est: 0.0-1.0或null`；state_builder.py:82-85 `abs(±2s)` 未来泄漏；审计 line 194 修复口径=as-of。
- **BP-2 teacher.py xfg_est 红线闭环**（Handoff §43 红项判归本线）：docstring 标注恒 null→SCHEMA_DESC 除名 0-1 邀请→SYSTEM 规则②补"xfg_est 一律 null"→**解析端 sanitize() 钉死**（LLM 填 0.7 也落 null）。测试 tests/test_teacher_xfg.py 5/5（首跑 1 failed=断言误伤合法的 confidence 0.0-1.0，修正为只查 xfg_est 行后全绿——负例要打准）。
- **BP-3 ±2s 泄漏根治**：`abs(e_t-t)<=2.0` → `0 <= t - e_t <= 2.0`（as-of）。负例 tests/test_state_builder_asof.py 3/3（t=9.0 不得预知 9.5 的 make / 当刻闭区间挂 / >2s 出窗）。回归 17/17。
- **BP-4 事实链接入**：①make_demo.py 在 events 后插入唯一 state_builder 调用（存在即跳过）②新增 `--facts-only`（止于事实层,T3/T4 消费者入口;发现的验收缺口:既有 run worldstate 是旧 abs 版,故补 subprocess E2E 测试证 make_demo→builder→as-of 全链）③`world_model/no_bypass_guard.py` 守卫:消费者直读 tracks=FAIL/known_gaps 登记制（overlay 归 T5;干净6/缺口1/新违规0/exit 0）④实弹:make_demo --run-dir --t0 3348 --t1 3360 渲染 323 帧→demo mp4 9359KB/66s。
- **全套回归 29/29**（world_model 12+teacher_xfg 5+asof 3+no_bypass 4+t0_manifest 5,AppData Python312）。
- **BP-5 v2 shadow 挂起**：裸 t/int(t*100)/StateRef/px-ft 混单位——需动 schema.py/player_agent.py（攒批 M态文件），**唤醒条件=用户批准攒批 commit**。
- **收尾回写**：world_model/GATEREPORT_T2.md（追加制,含 remaining gap 4 条）+ DISPATCH 卡5 状态行两次更新（遇并行会话写冲突×2,改用 python 原子替换;首次 Edit 曾误吞卡6 标题已修复）+ Handoff §44 上浮 + 本日志。
- **改动七文件均不在攒批五文件内**，并入攒批等用户批准统一 commit：teacher.py/state_builder.py/make_demo.py/no_bypass_guard.py(新)+tests 三新文件。
- **remaining gap**：①BP5 挂起②overlay 旁路归 T5③既有 run worldstate.jsonl 旧 abs 版待重建（命令已备未执行——避免动并行会话产物）④narrate fixture 未迁 FrameState 归 T5/T6。
