# 共享工作树 git 操作坑手册（2026-10-10 垃圾清理战役沉淀）

> 适用场景：本仓 **5+ 并行会话共享同一工作树 + 同一 main**，commit/push/rebase/pull 高频交错。
> 本手册当日全部实证（commit 155e668a2 / fb9702a9e 事故链），各会话 git 操作前过一遍。
> 增量维护：新坑当场追加，格式=症状/根因/修法/预防。

## 坑 1：rebase 冲突解决后未验证标记清零 → 冲突标记随提交推送

- **症状**：`.gitignore` 冲突手工解决后 `rebase --continue` 成功、push 成功——但 `<<<<<<< HEAD / ======= / >>>>>>>` 三行标记进了远端（HEAD 中 grep 到 1 处）。
- **根因**：解决脚本（字符串 replace）**没有命中目标文本**（conflict 块与手抄版本有细微出入），返回 `resolved: False` 却被无视，带标记的文件被 `git add` 并提交。
- **修法**：下一个 commit 清除标记、双方条目全保留（union 合并）；已推送的坏提交不 force-push 修史，用新提交补正。
- **预防（铁律）**：
  1. 冲突解决后**必须** `grep -c "^<<<<<<<\|^>>>>>>>\|^=======" <file>` 验证 **0** 才准 `git add`；
  2. 不用手抄文本做 replace——用行级处理（按 `<<<<<<< `/`======= `/`>>>>>>> ` 前缀过滤）；
  3. 脚本返回校验结果为 False/失败时**停下来查**，绝不带病 continue。

## 坑 2：共享工作树 `git commit` 不加 pathspec → 吞掉并行会话已暂存的文件

- **症状**：`git commit -m "..."` 输出里出现 **陌生 create mode**（`agent/H800_MULTIWEIGHT_TASK.md`、`world_model/multi_weight.py` 等 3 个并行会话的暂存件），+701 行不是自己的。
- **根因**：autostash/并行会话在**共享 index** 里留了 staged 文件；无 pathspec 的 commit 提交**全部暂存区**。
- **修法**：`git reset --soft HEAD~1`（未推送时安全）→ `git commit -m "..." -- <自己的路径>` 重新提交 → 并行文件留在暂存区归还会话。
- **预防（铁律）**：
  1. commit 前**必查** `git status --porcelain`，暂存区有非本会话文件就必须用 pathspec；
  2. 共享工作树一律 `git commit -- <paths>` 限定范围，养成肌肉记忆；
  3. commit 输出里出现不认识的文件名 = 立即停手核查。

## 坑 3：中文路径做 pathspec 的编码坑 → 清点误判"从未入库"

- **症状**：`git ls-files "多平台采集_20261009"` 返回 0（结论"没入库"），`git -c core.quotepath=false ls-files | grep "多平台采集"` 却有 1 个文件。
- **根因**：Git Bash 传中文 pathspec 的编码与仓库不匹配（GBK 控制台 vs UTF-8 路径）。
- **预防**：中文/特殊字符路径**一律走全量管道** `git -c core.quotepath=false ls-files | grep <名>`，不信任 pathspec 参数过滤；诊断"是否入库"必须全量清点后再下结论（本日据此修正了"误入库"→"误上盘"的误诊）。

## 坑 4：pull --rebase 在共享树的两连坑

- **坑 4a**：工作树有未提交改动时 `pull --rebase` 直接拒绝 → 用 `--autostash`（自动 stash→rebase→pop）。
- **坑 4b**：autostash pop 可能冲突（`needs merge`，stash 条目**保留不丢**）→ 手工联合合并（双段全保留）后按坑 1 铁律验证标记清零；stash@{0} 留作保险副本，确认工作树完整后再考虑清理。
- **衍生**：push 撞并行新提交（non-fast-forward）→ `pull --rebase --autostash` 重推；DNS 抖动（`Could not resolve host: github.com`，Clash TUN 前科）→ 退避重试 2-3 次。

## 附：当日保留的 git 卫生规约

- 大二进制入库前过 `.gitignore` 类型清单（`*.zip` 有了、`*.tgz` 漏过一次——已补）；
- 会话本地依赖环境（`.deps/`、venv）不入库，目录级 ignore；
- `git rm --cached` 只动索引：磁盘不动、历史不重写、共享仓永不 force-push；
- 诊断口径分清"误入库"（tracked，git rm --cached 可治）与"误上盘"（untracked/ignored 磁盘垃圾，治法是 ignore 规则/磁盘清理）。
