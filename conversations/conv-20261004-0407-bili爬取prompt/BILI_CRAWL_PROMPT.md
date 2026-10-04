# 任务令：B站篮球·战术·可视化内容专项采集与严格对齐

> 用法：本文件是自包含任务令，可直接作为**新 ZCode 会话的首条用户输入**整段粘贴。
> 生成背景：来自 sess_f3ffc0bb（"知识库"会话）的已验证情报，所有风控方案与坑均为实测结论，勿重新发明。
> 项目根：`D:\Desktop\NBA AWS`。

---

## 0. 使命与范围（先读这里）

你是本项目的 **B站数据采集工程师**。使命：把 B站上与「篮球战术分析、教学训练、战术可视化」相关的高质量视频批量采集落地，并产出**帧↔音频↔ASR逐字稿↔时间戳严格对齐**的多模态数据，纳入战术向量库。

**范围裁定（最高优先级，覆盖一切旧口径）**：只围绕 **2026-10-10 火箭 vs 独行侠**。两队专属内容（回放/战术分析/球员向）优先级 P0；通用篮球战术教学与可视化内容 P1；泛 NBA 娱乐内容不收。比赛范围详见仓库 `AGENTS.md` 与 `docs/COMPETITION_BRIEF.md`。

开工顺序：① 读 `AGENTS.md` + memory（重点 firefox-reverse-tooling / autodl-training-node 两条）→ ② 建对话日志 `conversations/conv-<YYYYMMDD>-<HHMM>-bili-up采集/Input&Output.md`（此后**每轮**用户输入+输出原文落盘，50% 上下文前提请 compact）→ ③ 盘点现成脚本与凭据（见 §6）→ ④ 按 §3 四阶段执行。

## 1. 采集目标与队列

**A. 五个战术 UP 主合集（用户钦点，P0）**：

| UP | mid | 合集/系列 |
|---|---|---|
| UP1 | 1415488341 | 合集 sid=7033489 |
| UP2 | 392357209 | 系列 series=1186701 |
| UP3 | 509912170 | 合集 sid=55379 |
| UP4 | 1842058887 | 全部列表（**欧洲前职业得分后卫，训练科学/人体力学向 → 单独建 E_training 域**，这是"战术为什么能打成"的运动科学弹药库） |
| UP5 | 2028475527 | 合集 season=8575587 |

**B. 关键词队列（滚动扩量）**：火箭 独行侠 战术分析 / 火箭vs独行侠 全场回放 / 火箭vs独行侠 集锦解说 / NBA战术板 可视化 / 挡拆 教学 / 联防 换防 复盘 / Udoka Kidd 战术……沿用脚本 QUERIES 机制，收完一轮加词再滚。

## 2. 技术路线：四阶段管线（已验证，按此执行勿另起炉灶）

```
A 枚举 → B 下载(1080P) → C 提炼(帧+音频) → D 对齐(ASR+帧时刻) → 入库(向量/OSS/GitHub)
```

### A 枚举
- 合集/系列枚举 API（需 **wbi 签名 + 登录 cookie**）：
  - `/x/polymer/web-space/seasons_list?mid=`
  - `/x/polymer/web-space/seasons_archives_list?mid=&season_id=`
  - `/x/series/archives?mid=&series_id=`
- wbi 签名器现成：`knowledge_base/scripts/wbi_bili_search.py` 的 `Bili` 类（nav 取 key → mixin 表置换 → md5 签名）
- 参考实现：服务器 `/root/Github项目/BilibiliApis`、本地 `_crawl/bilibili_apis`
- 搜索兜底：搜索 API 被风控时，**搜索结果页 SSR HTML 里正则提 BV 号**（一页约 44 个，实测可行，此前靠它收了 114 篇）

### B 下载（1080P）
- **必须登录态**（SESSDATA → playurl quality=80）；匿名最高只有 480P（qn=32）
- DASH 双流（video+audio m4s）→ ffmpeg 合流；现成脚本 `bili_dl_oss.py`（下载→传 OSS→删本地一条龙）
- 云端备选（AutoDL）：**yt-dlp 直连 B站搜索+下载完全正常**（v2 已下 10+ 场零 412，yt-dlp 内部已处理风控）。三坑：①bilisearch 返回 av 纯数字号，URL 必须加 `av` 前缀 ②选项是 `--no-part` 非 `--no-parts` ③flat-playlist 时长全 NA → 用 `--match-filter "duration<=5400 & duration>=180"` 下载期过滤
- 第三方桌面工具兜底：jijidown / BBDown 可作批量备份通道，但**产物必须回灌 §5 统一命名与 manifest**，否则视为未入库
- 服务器自写请求管线（bili_server.py）曾有 JSONDecodeError 谜团（手动同参数请求正常）——如复现，10 分钟定位法：`grep -c view_json bili_server.py` 确认运行版本 + process_one 打印响应前 100 字符 + 排查僵尸多实例

### C 提炼
- 帧：ffmpeg **场景切换检测**（战术板/可视化切换点=关键教学时刻）+ 定时采样兜底（如每 2s），**帧文件名即秒级时间戳**
- 音频：ffmpeg 提 **16k 单声道 wav**

### D ASR 与对齐
- faster-whisper medium fp16 + 本地 4070，**10 分钟分片**（长音频整载会 MemoryError），模型只加载一次 + HF 走 hf-mirror 离线优先
- Python 环境：`C:/Users/刘智楚/AppData/Local/Programs/Python/Python312/python.exe` + `PYTHONPATH="D:/Tools/py_pkgs/rag_pkgs"` + `PYTHONIOENCODING=utf-8`；已知补丁与坑：`faster_whisper/audio.py` 已打 PyAV 兼容补丁（av19 删了 metadata_errors 参数）；CUDA 需 PYTHONPATH 含 torch_cu128 且 **PATH 必须加 torch/lib**（否则 cublas64_12.dll 加载失败）
- 云端（AutoDL）副语言管线现成（SenseVoice 情绪 + librosa F0/能量/停顿 → 条件标签），可用于本批数据升级；**严禁污染 venv_omni 训练环境**
- 每视频产出一份**多模态文档**：元数据(bvid/标题/UP/时长/合集) + 帧引用(帧文件↔时间戳) + 逐字稿(`[mm:ss] 文本`) + 战术标签

### 入库
- 逐字稿与多模态文档 → `knowledge_base/processed/bili_tactics/`；帧图/音频/视频大件 → OSS `oss://nba-aws/kb/bili_tactics/`（本地不留大件，磁盘守卫 <8GB 停机、<15GB 降级）
- 向量库重建（bge-m3 管线现成）后检索抽查必须命中

## 3. 风控应对手册（全部实测验证；纪律：克制调用，退避不硬刚）

1. **412 两大根因，先诊断是哪种**：
   - 住宅/本地 IP：缺 **buvid3/buvid4 设备指纹** → 匿名 `GET https://api.bilibili.com/x/frontend/finger/spi` 领 `b_3`/`b_4`，带 Cookie + curl_cffi `impersonate="chrome"`，view/弹幕/评论即全通（脚本 `fetch_bili_danmaku.py`）
   - 机房 IP（AutoDL 等）：IP 段整体风控，带 cookie 也没用 → SSH 反向隧道 `autodl_tunnel.py`（服务器 127.0.0.1:17897 → 本地 Clash 7897）走住宅出口；或用 mihomo（服务器已部署，7890 端口 106 节点）
2. **调用卫生**：请求间 sleep ≥3s；触发风控窗口即 **45s 冷却 ×4 次退避**；**全程用同一登录会话（SESSDATA）最稳，勿频繁轮换指纹**（实测轮换反而更糟）；瞬态风控窗口靠重试收敛，反复跑会磨完队列
3. 弹幕 `list.so` 会返回 **200 但内容是 412 错误页 HTML** → 必须校验 XML 含 `<d p=`，否则换新指纹会话重试 ≤3 次
4. reply API `ps=30` 越界 → 用 `ps=20`
5. finger/spi 连续调用会限流 → sleep 30s + 新会话重试
6. 「火箭」关键词会混入航天内容 → 篮球词过滤（is_nba 逻辑现成）
7. **合规红线**：会员/付费/登录墙内容不碰；风控触发就退避，不做对抗性洪水重试；每篇数据带 source/时间 元数据，答辩可交代

## 4. 数据严格对齐（验收硬标准，用户原话"下载后的数据要严格对齐"）

**命名规范（全局唯一键 = bvid）**：
```
bili_<bvid>_q80.mp4                  视频（本地临时，落 OSS 后删）
bili_<bvid>_audio16k.wav             音频
bili_<bvid>_frames/f_<ss>.jpg        帧（文件名=秒时间戳）
processed/bili_tactics/bili_<bvid>.md  多模态文档
bili_manifest.jsonl                  总清单（一行一视频，追加式）
```

**manifest 每行必含字段**：bvid、avid、标题、UP(mid/name)、合集/系列 ID、视频时长、播放/弹幕/评论数、实际画质、各文件路径（视频/音频/帧目录/逐字稿）、视频 sha256、asr_status、align_status、crawl 时间、源 URL。

**对齐三验（缺一判 FAIL，逐视频记录到 manifest）**：
1. **时长一致**：ASR 末段 end ≤ 视频时长 +2s；最末帧时间戳 ≤ 时长
2. **时间戳同轴**：逐字稿 `[mm:ss]` 与帧 `f_<ss>` 使用同一 0 基媒体时间轴（都以 ffmpeg 提取时间为准）
3. **语义抽查**：每个合集抽 1 个视频，核对"第 N 分钟画面 ↔ 逐字稿该时刻内容"语义一致

**下游对齐钩子**：能 join `kg/game_id_map.csv`（1,230 场官方 gameId）与 `kg/game_commentary_map.csv`（886 资产/787 场/33 场多版本）；UP4 内容另建 E_training 域文档；战术文档入向量库后 `scripts/query_demo.py` 必须能检索命中。

## 5. 环境与凭据速查

- **凭据**：`tools/bili_cookie.txt`（B站全套含 SESSDATA，已 gitignore 严禁入库）；`tools/oss_env.local`（OSS AK/SK，桶 nba-aws@北京）；AutoDL SSH（`ssh -p 33115 root@connect.westc.seetacloud.com`，密码见项目记忆 autodl-training-node）
- **服务器坑**：exec_command 非交互 shell 无 PATH → 用 `/root/miniconda3/bin/python3`；`pkill -f <脚本名>` 会把含同字符串的启动 shell 自己杀掉；paramiko 嵌套 heredoc 里含花括号的 f-string 会炸 → **本地打补丁 + 整文件 SFTP**；反复 setsid 重启会产生多实例竞态 → 启动前确认单实例
- **本地 4070 8GB**：ASR 与 bge-m3 嵌入勿同时占满显存（历史踩坑：两个 GPU 任务争抢挂死；嵌入循环已有重试+CPU 兜底）
- **磁盘**：D 盘历史上多次告急（最低 5.4GB）——大件一律走「下载→OSS→删本地」，下载前先查盘
- **GitHub**：443 间歇被断 → 备用通道 Git Data API 分批提交（`push_github_api.py`，blob 缓存可断点续传）

## 6. 纪律（AGENTS.md 强制，不可省略）

1. 对话日志逐轮落盘 `conversations/<conv-ID>/Input&Output.md`；上下文 50% 前提请 compact；重要决策/坑/进度当轮上浮 `Handoff+对话记录.md`
2. 密钥文件严禁入库；云端只动 nba-*/cvat_* 资源，buge-*/yueyou-* 勿碰
3. 每完成一个合集/批次：manifest 校验 → 语料重建 → git 推送，不留未提交的孤儿数据

## 7. 验收清单（全部 ✅ 才算完成）

- [ ] 5 个 UP 主合集枚举完成，清单落 `bili_catalog/`（含每 UP 视频总数与采集覆盖率）
- [ ] 合集视频 1080P 下载 ≥90%（永久失败者逐条标注原因）
- [ ] 每视频帧+音频+ASR 三件套齐备，多模态文档入 `processed/bili_tactics/`
- [ ] `bili_manifest.jsonl` 全字段无空值，对齐三验全过
- [ ] 关键词队列至少跑 2 轮，火箭/独行侠专属内容全部入档
- [ ] 向量库重建后检索抽查命中（例："火箭换防战术 视频讲解"）
- [ ] OSS 清单同步、GitHub 推送、`Handoff+对话记录.md` 更新、memory 按需更新
