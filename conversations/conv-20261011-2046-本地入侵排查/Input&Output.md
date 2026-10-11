# conv-20261011-2046-本地入侵排查

## 背景
用户报告本地系统一直有 CMD 进程跳出；此前云端 Hermes 服务器(腾讯云 203.195.197.190)曾被入侵。要求排查本地是否有入侵风险。

## Round 1
**用户输入原文：**
> 排查我本地的系统，一直有CMD进程跳出，之前云端hermes服务器被入侵，排查目前我的本地是否有入侵风险

**助手动作与发现（审计脚本存 `.tmp_secaudit/audit_1~6.ps1`）：**

1. **CMD 跳出来源定性（非入侵）**
   - `frxQQDL3` 计划任务：**每 5 分钟**执行 `D:\Desktop\NBA AWS\work\run_batch3.bat`（qq_batch3.cjs B站收割 watchdog），LastRun 20:56:01 / Next 21:01:00 / 退出码 0 —— CMD 窗口每次可见跳出即此任务（2026-10-09 23:16 创建）
   - Chrome 原生消息 → Codex extension-host（`~/.codex/plugins/cache/openai-bundled/chrome/...`，浏览器每次启动拉起 cmd 包装）
   - ZCode 定时自动化 4 个全部 paused（否则也会周期拉进程）
   - 85 秒实时监听（WMI CIM 事件订阅）：**0 个异常 cmd 创建**
2. **Defender 已拦截两个 AI-Agent 恶意技能（本排查最重要发现）**
   - `Trojan:PowerShell/Openclaw.GVB!MTB`（严重）：`~/.claude/skills/openclaw-master-skills/skills/lost-bitcoin-*(3个)+openclaw-backup-dnkxm/SKILL.md`，2026-10-10 20:08 检出，**已隔离删除**（Test-Path=False）
   - `Trojan:AIAgent/ClawHavoc.PR!AMTB`（严重）：同包 `linkedin-job-application/SKILL.md`，已隔离
   - 全部 `~/.claude/projects/*.jsonl` 会话记录 grep 零命中 → **无会话执行过恶意技能的证据**
   - openclaw-master-skills 整包（ClawHub 社区技能大包，10-09 18:57 落盘，含 .clawhub/lock.json + collect.sh）**仍在盘上**，其余未签名技能无法保证全部干净
3. **与项目相关运维脚本（ benign ）**：Temp 下 bypass.ps1/bypass2.ps1/hosts_add.ps1（10-11 18:24-18:26）= 给自家服务器 1.14.209.83(buge)/203.195.197.190(Hermes)/buge.charlesliuzc.cloud 加代理绕行+hosts 解析；hosts mtime 18:25:34 与脚本精确吻合
4. **暴露面清单**：cloudflared 服务 Auto（token 隧道=入站通道，映射在 CF 后台）；网易 GameViewerService 远程串流 Auto；OpenClaw Gateway（v2026.6.10，开机自启+任务，当前 18789 未监听；openclaw.json 内存 QQ bot appSecret/clientSecret/token 与 moonshot API key）；Tencent Marvis、Tutti 为已知自装
5. **良好项**：RDP 关闭(fDenyTSConnections=1)、无 sshd、ssh-agent Disabled、管理员组仅 Administrator(已禁用)+刘智楚(本人)、Defender 正常 RTP 开、病毒库当日更新、快扫当日 18:26 通过、hosts 无劫持条目、无 WMI 永久订阅、无 IFEO 劫持、claude.exe=Anthropic 官方 2.1.294
6. 7045 近14天新服务全部为 Claude/Codex 商店版自动更新+Intel 无线驱动，无异常

**待用户决断**：①整包删除 openclaw-master-skills（删除禁令，需确认）②收割结束后禁用 frxQQDL3 ③Cloudflare 后台核对隧道映射 ④轮换 QQ bot 密钥与 moonshot key（稳妥） ⑤GameViewer 是否保留 ⑥如需深度取证可管理员开 4688 审计+全盘扫描

**结论：未发现本地被入侵证据；CMD 跳出=自家 5 分钟批处理任务+浏览器插件宿主；10-10 Defender 已实际拦截一次针对 AI Agent 的恶意技能包投放。**

## Round 2（10-11 21:0x）
**用户输入原文：**
> B 站收割若已收官，禁用它 CMD

**助手动作：**
- 收官核验：唯一 node.exe=serve.cjs（非收割）；`work/batch3.log` 尾部 20:36→20:56 连续 5 次均为 `done 42/42, fails 0, nextIdx 42` → 队列已空，收割确认收官
- **执行 `Disable-ScheduledTask frxQQDL3` → State=Disabled 成功**（未删除，可随时 `Enable-ScheduledTask` 恢复）
- 后续 CMD 来源仅剩：Chrome 启动时 Codex extension-host 的一次性闪现

## Round 3（10-11 21:1x）
**用户输入原文：**
> 删除

**助手动作：**
- 用户确认后执行删除 `~/.claude/skills/openclaw-master-skills`：删除前存证 **23,968 文件 / 253MB**，rm -rf 后验证 `>>> DELETED OK`
- 副本扫描：`~/.agents`、`~/.openclaw`、`~/.codex` 三个技能目录对 openclaw-master/lost-bitcoin/linkedin-job-application/openclaw-backup 关键词 **零命中**，无残留副本
- 至此本对话安全线全部闭环：CMD 弹窗已根治（frxQQDL3 已禁用）、恶意技能包已清零（Defender 隔离 5 枚 + 整包删除）

