# conv-20261010-1748-github分支盘点

## Round 1

**用户输入:**
> 读取Github仓库的情况，看看main和branch的情况，每个分支的一些差异化

**关键工具动作:**
- `git remote -v` / `git branch -a` / `git fetch --prune` / `git ls-remote --heads origin`: 盘点远端与本地全部分支
- `git rev-list --left-right --count main...<branch>`: 逐分支量化 ahead/behind
- `git worktree list` + reflog: 发现并发会话 17:39 正在往 main 提交 c9f79a93b
- gh CLI 未认证，无法读 GitHub PR 面板

**助手输出结论(摘要):**
- 远端仅 3 分支: main / codex/broadcast-graphics-release-61 / train-data-changes
- 本地 main 领先 origin/main 2 个未推送提交(659a13338 narrate 四项收官 + c9f79a93b webgl 3D对位页)
- 全部 codex/* 与 train-data-changes 分支 0 领先 = 内容已全量吸收进 main
- push-tmp = narrate 提交 rebase 前备份，等价内容已在 main
- 5 个 worktree(含 2 个 detached)
- 建议(待用户确认后执行): 推送 main、清理已吸收分支

## Round 2

**用户输入:**
> 执行

**执行记录:**
1. ✅ 推送 main: `bd9c28c73..c9f79a93b`(narrate 四项收官 + webgl 3D对位页),main 与 origin/main 归零同步
2. ✅ 删本地分支: push-tmp(narrate rebase 前备份)/ codex/broadcast-graphics-release-61 / codex/p0-a2-acceptance
3. ✅ 删远端分支: codex/broadcast-graphics-release-61 + train-data-changes
4. ✅ 移除 3 个 worktree: dac6 / p0-a2-acceptance / Temp下ci_repro_wt
5. ⚠️ **搬迁保护后再删**: dac6 与 p0 worktree 内有 14 个主树没有的会话日志目录(10-06/07/08)+ 5 份独有 spec 文档,已全部复制回主树(conversations/ 与 docs/specs/)后再移除;dac6 修改过的 Handoff 快照存至本会话目录 dac6_handoff_snapshot.md
6. 🛑 **保留**: broadcast-graphics-release-61 worktree + codex/aoci-aligned-publish-1010 分支 —— 有活跃会话正在其中工作(17:39 conv-runtime-acceptance-sol 日志 + 未提交的 team_assign.py/game_day_compile.py)

**终态**: 本地分支仅 main + codex/aoci-aligned-publish-1010(活跃);远端仅 main;worktree 仅主目录 + broadcast 活跃工位;main 与远端 0/0 同步。

## Round 3

**用户输入:**
> 1.dac6 / p0 worktree 并非空壳，先抢救

**执行记录(抢救做完整):**
1. 血缘核验: detached 提交 1febbb3e0 / 85305a963 均为 main 祖先,0 独有提交,跟踪内容无缺失
2. 完整性校验: 14 目录 376 文件;conv-20261006-fresh-workmap 仅 module-map.md(30KB 工作产物)非日志,正常
3. gitignore 拦截核查: 20 个被拦文件全为 pytest-basetemp 里的 src.mp4 测试夹具(mp4 铁律不入库,磁盘保留)
4. ✅ 提交 d79875036: 363 文件入库(14 会话目录+5 spec+dac6 Handoff 快照+本会话日志),推送成功 c9f79a93b..d79875036,main 与远端 0/0 同步

**终态**: 抢救闭环 —— 磁盘副本 + git 历史双保险;worktree 已删但全部独有内容已固化进 main。
