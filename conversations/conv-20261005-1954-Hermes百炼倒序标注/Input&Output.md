# conv-20261005-1954-Hermes百炼倒序标注

> 任务：读取 sess_499f1005 会话日志恢复上下文 → 在 Hermes 服务器部署 qwen3-vl-plus(百炼) 倒序标注管线，帧源=AutoDL 4090 数据盘 nba_frames/2026-02-01_独行侠vs火箭，与正序 framefeat 管线(frame_001121↑步长35)会师。写 Handoff。

## Turn 1 (2026-10-05 19:54)

**用户输入原文**（API Key 已按软编码铁律脱敏）：
> 读取这个对话ID里面的全部日志：sess_499f1005-984c-47a1-bc94-c5be9020f2d7
> 日志路径：C:\Users\Charles\.zcode\cli\log\zcode-2026-10-05.jsonl
> 在Hermes服务器部署，调用Qwen3-vl-plus的APIKey，在AutoDL的4090显卡的数据盘中，对"火箭"VS"独行侠"的比赛进行标注。（倒序进行标注，记得写Handoff，方便会师，加速进度）
> 百炼API Key：[REDACTED 已核验=tools/bailian_env.local 现存key一致(match:True)]
> API Host：ws-yq40059nrzohnpwu.cn-beijing.maas.aliyuncs.com
> OpenAI兼容地址：https://ws-yq40059nrzohnpwu.cn-beijing.maas.aliyuncs.com/compatible-mode/v1
> DashScope：https://ws-yq40059nrzohnpwu.cn-beijing.maas.aliyuncs.com/api/v1

**关键动作与结论**：
- sess_499f1005 遥测解析：该会话=court_v2 关键点标注战役(R3 训练中, screen r3, 150ep)，时间跨 10-04T16:04Z→10-05T11:48Z，工具调用 135 Bash/14 Edit/9 Todo/5 Read/1 Write；日志中无百炼/Hermes/qwen 痕迹 → 本任务是**新战役**，会师对象另查明。
- ReadSessionContext 恢复：court_v2 R3 handoff capsule（H800 训练机 westb:35048；GOLD p50=54.2/p90=124.9 曲线）。
- **会师对象定位**：knowledge_base/HANDOFF_FRAMEFEAT.md "紧急续跑：02/01交锋 298帧密集标注"——正序管线 frame_001121 起步长 35（SubAgent Read 读图, kb.framefeat.v1 口径），已完成 frame_000001–001086 共 32 帧。
- 百炼 key 已在 tools/bailian_env.local(gitignored L123)，与新提供 key 比对 **match:True** 无需更新。
- Hermes=203.195.197.190(ubuntu, pem /d/密匙/Hermes.pem, 4Mbps 纪律)；AutoDL 4090=ssh -p 33115 root@connect.westc.seetacloud.com(双公钥免密, §22 昨晚已关机, 数据盘 200G 含 nba_frames)。
- 帧资产双备份确认线索：OSS nba-frames/2026-02-01_独行侠vs火箭/annotated/ 已下载本地 videos/houdal_0201_frames/，4090 数据盘 /root/autodl-tmp/nba_frames/2026-02-01_独行侠vs火箭/ 亦持有。

## Turn 2 (2026-10-05 20:10-20:40) — 倒序臂发车

**关键动作与结论**：
- **资产盘点**：4090 数据盘 `annotated/` = 298 帧(frame_000001→frame_010396 步长35)+1 个 LabelMe CV json(非 framefeat)；Handoff 中"012921"为笔误，倒序队列实为 **10396→1121 共 266 帧**。
- **正序臂实测**：knowledge_base/processed/frame_feats/houdal_0201/ 已 **176 帧(max 6336)且当时仍活跃写入**(20:11 写入 5391-5461)——正序从 1121↑ 向推进会师；本任务倒序从 10396↓。
- **hermes_reverse_annotate.py 落地**（tools/mm/，纯标准库）：tar-over-ssh 流式拉帧(60/批)、4 线程并发调百炼 qwen3-vl-plus、429/5xx 指数退避、JSON loose 解析、flock 单实例、results_reverse.jsonl 断点、每 10 帧 scp 回推 AutoDL `_reverse/`、strikes≥3 隔离坏帧。
- **部署**：脚本+env(stdin 管道注入, chmod 600)+forward_done 快照(176帧) → Hermes ~/nba-annot/；Hermes→AutoDL 免密已验证。
- **冒烟 2 帧**：frame_010396(Q1 8.7s/DAL 波什?非——球员 HOU_17/HOU_28/DAL_32 识别好，但 LED"13.7"误读"8.7"、回放帧 quarter 存疑)与 frame_010361(Flagg 数据图版 PTS34/FG13-25 读出，dead_ball_reset 判定准)。目检 10396 原帧：整体读数可用，VLM 小误差可接受(与正序"回放帧降置信"已知坑一致)。质量验收通过。
- **全量发车**：4 workers，实测折合 **5.5s/帧**，264 帧预计 ~24 分钟跑完(20:27 启动)。
- **看门狗**：Hermes crontab */10 * * * * watchdog.sh——进程死且 queue_remaining>0 则重启(断点续跑自动跳过已完成帧)。
- 本地 ssh 包装会话因 nohup 持 stdin 挂起，已 TaskStop(远端进程不受影响, nohup 保护)。

## Turn 3 (2026-10-05 20:40-21:00) — 会师完成，298/298 全覆盖

**关键动作与结论**：
- **坑修复**：发现队列构造 bug——forward_done 快照文件名不匹配（部署为 `_forward_done.json`，脚本读 `forward_done.json`），倒序队列未排除正序已完成 150 帧。刷新快照重启时踩 `pkill -f` 自杀坑（模式匹配到 ssh 远端 bash 自身，exit 255，runner 亦被杀）；再踩 pgrep 自匹配两连。均用 `[.]` 破自匹配+分步验证解决。
- **重启后队列仅剩 3 帧**（done=104+fwd_skip=194）：双向夹击已覆盖几乎全部，watchdog 也在 20:40 自愈拉起过一次（flock 保证单实例）。3 帧（6441/6476/6511=正序当时未写完的缺口）20:38 全部完成，**倒序臂终态 107/107，0 失败，queue_remaining=0**。
- **合并入库**：results_reverse.jsonl(107) → 拆逐帧 JSON：**新增 101**、重叠 6（会师区双标，正序优先，倒序版存 `_reverse_dups/`）、坏行 0；`_meta` 剥离（溯源留 Hermes/AutoDL 归档）。**全覆盖验证：帧目录 298 = 本地 JSON 298，缺口 0**。
- **质量验收**：frame_010291（全场末帧）精确读出 Q4 13.7 + **HOU 111-107 DAL 终场比分与官方吻合**，回放横幅正确区分；7491(9球员/isolation)、9416(死球 honest unknown)均合格。全库健康：298 总 / 倒序臂 101 / players<3 共 19（死球特写属实）/ conf<0.6 共 40（回放帧如实降置信）。
- build_corpus.py 不消费 frame_feats（文本语料专用），无重建依赖。
- Hermes 看门狗保留（queue_remaining=0 时 no-op 自守）。

## Turn 4 (2026-10-05 21:00) — 用户令：盘点全景 + 同窗口开新线（sample 高密度帧）

**用户输入原文**：
> 识别整体标注任务情况，这个对话窗口同时开展一条新线的标注，也是火箭VS独行侠的比赛

**全景盘点**（详见主 Handoff §36）：
① framefeat 场景帧线(annotated/ 298帧)=✅298/298 本会话会师收官；② framefeat 高密度线(sample/ 10420 帧 1s 间隔, 3.1G)=**本回合发车的新线**（HANDOFF_FRAMEFEAT 预留的"高密度轮次备用"）；③ b1 快标批(主视频 3300-3600s)=云标注器在线,人工审阅 pending(审计 P0-2 瓶颈)；④ CVAT 云 19 job=人工驱动；⑤ court_v2=R2FULL 已换代;⑥ ASR 4665/4665 ✅;⑦ teacher 25 事件批产中(百炼, 另一会话);⑧ WAVE3_QUEUE 19 个 UP 主目录待标(非本场素材);⑨ full/ 69887 张 30fps=只供 CV 管线不进 VLM 线。

**新线发车**：
- `tools/mm/autodl_sample_annotate.py`：4090 本机跑（帧就地零传输），倒序 10420→1（先 Q4 关键时刻），6 workers，kb.framefeat.v1 同口径（annotator=`autodl-qwen3-vl-plus`），断点续跑+flock+strikes，队列空写 DONE 供 keepalive 停机。
- 部署坑：4090 非交互 ssh PATH 无 miniconda 且无 /usr/bin/python3 → 全路径 `/root/miniconda3/bin/python3`。
- 冒烟 2/2 → tmux `annot_s1`（不动另一 agent 的 boot3/guard）keepalive 循环发车，折合 ~4-5s/帧，**ETA ~10-12h 明晨完**；量级 10418 帧 ≈45M tokens（百炼）。
- 质量目检：末帧 010420=场边特写，unknown 纪律正确，实读出号码表外球员 HOU_2 FINNEY-SMITH（号码表缺口已记 Handoff，勿改 out_N）。
- 保险：Hermes crontab */15 `pull_sample.sh` 镜像拉产物（4090 意外关机最多丢 15 分钟）；**关 4090 前必看 DONE 标记**。
